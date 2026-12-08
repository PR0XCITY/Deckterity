import argparse
import asyncio
import functools
import io
import socket
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from deckterity.actions.backend import Backend
from deckterity.actions.obs import ObsController
from deckterity.config import DECK_FILE, ConfigError, DeckWatcher, ensure_deck_file, load_deck
from deckterity.discovery import Advertiser, local_ipv4, ordered_addresses
from deckterity.editor.catalog import InstalledApps
from deckterity.log import configure_logging, get_logger
from deckterity.pairing import Approver, PairingService, PairInvite, b64url
from deckterity.pki import default_vault, load_or_create_pki, server_tls_context
from deckterity.qr import close_window, render_ascii, render_png, show_window
from deckterity.scripts import ensure_scripts_dir
from deckterity.server import SessionServer
from deckterity.settings import Settings, load_settings
from deckterity.state.hub import StateHub, StateProvider, SystemProvider
from deckterity.state.obs import ObsProvider
from deckterity.store import Device, DeviceStore
from deckterity.usb_bridge import AdbCommand, UsbBridge, find_adb

DB_FILE = "deckterity.db"
PROBE_ADDR = ("192.0.2.1", 9)
LOOPBACK = "127.0.0.1"
WILDCARDS = frozenset({"0.0.0.0", "::", ""})  # noqa: S104
PC_NAME_MAX = 40

log = get_logger(__name__)


def pc_name() -> str:
    return socket.gethostname()[:PC_NAME_MAX] or "PC"


def lan_host(bd: str) -> str:
    if bd not in WILDCARDS:
        return bd
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(PROBE_ADDR)
            h: str = s.getsockname()[0]
        except OSError:
            return LOOPBACK
    return h


def set_if_pending(fu: "asyncio.Future[str]", v: str) -> None:
    if not fu.done():
        fu.set_result(v)


def read_stdin_line() -> str:
    return sys.stdin.readline() if sys.stdin is not None else ""


class TerminalPrompt:
    def __init__(self, ou: TextIO, rd: Callable[[], str] = read_stdin_line) -> None:
        self._out = ou
        self._read = rd

    async def __call__(self, nm: str, sas: str) -> bool:
        self._out.write(f"Approve {nm} with code {sas}? [y/N] ")
        self._out.flush()
        lp = asyncio.get_running_loop()
        fu: asyncio.Future[str] = lp.create_future()

        def read_line() -> None:
            ln = self._read()
            lp.call_soon_threadsafe(set_if_pending, fu, ln)

        threading.Thread(target=read_line, daemon=True).start()
        return (await fu).strip().lower() == "y"


@dataclass(frozen=True)
class OpenPairing:
    service: PairingService
    store: DeviceStore
    uri: str
    pc: str

    async def close(self) -> None:
        await self.service.close()
        self.store.close()


async def open_pairing(se: Settings, ap: Approver) -> OpenPairing:
    pc = pc_name()
    pk = load_or_create_pki(se.home, pc, default_vault())
    st = DeviceStore(se.home / DB_FILE)
    sv = PairingService(pk, st, ap)
    try:
        pt = await sv.start(se.bind, se.pair_port, server_tls_context(pk, se.home / "pki"))
    except BaseException:
        st.close()
        raise
    hs = tuple(advertised_addresses(se.bind)) or (lan_host(se.bind),)
    iv = PairInvite(hs, pt, se.port, pk.server_spki_sha256, sv.token, pc)
    return OpenPairing(sv, st, iv.uri(), pc)


async def run_pair(se: Settings, ou: TextIO, ap: Approver, wn: bool = True) -> int:
    op = await open_pairing(se, ap)
    ev = threading.Event()
    th: threading.Thread | None = None
    try:
        ou.write("Scan this code with the Deckterity app:\n")
        render_ascii(op.uri, ou)
        ou.write(f"\n{op.uri}\n")
        ou.flush()
        if wn:
            th = show_window(render_png(op.uri), f"Deckterity pairing - {op.pc}", ev)
        r = await op.service.wait()
    finally:
        await asyncio.to_thread(close_window, th, ev)
        await op.close()

    if r is None:
        ou.write("Pairing did not complete.\n")
        return 1
    ou.write(f"Paired {r.name} as {r.device_id}\n")
    return 0


@dataclass(frozen=True)
class Runtime:
    backend: Backend
    providers: Sequence[StateProvider]
    advertise: bool = True


def platform_runtime(se: Settings) -> Runtime:
    ob = ObsController(se.obs_ws_url, se.obs_ws_password.get_secret_value())
    ps: list[StateProvider] = [SystemProvider(), ObsProvider(ob)]
    if sys.platform == "win32":
        from deckterity.actions.windows import WindowsBackend  # noqa: PLC0415
        from deckterity.state.windows import (  # noqa: PLC0415
            AudioProvider,
            MediaProvider,
            RadioProvider,
        )

        sd = ensure_scripts_dir(se.home)
        pv: list[StateProvider] = [AudioProvider(), MediaProvider(), RadioProvider(), *ps]
        return Runtime(WindowsBackend(ob, sd), pv)
    raise SystemExit("deckterity run needs Windows")


def write_errors(es: list[str], ou: TextIO) -> None:
    for e in es:
        ou.write(f"  - {e}\n")


async def run_server(
    se: Settings, ou: TextIO, rt: Runtime | None = None, sp: asyncio.Event | None = None
) -> int:
    dp = ensure_deck_file(se.home)
    try:
        dk = load_deck(dp)
    except ConfigError as e:
        ou.write(f"{dp} is invalid:\n")
        write_errors(e.errors, ou)
        return 2

    r = rt or platform_runtime(se)
    pc = pc_name()
    pk = load_or_create_pki(se.home, pc, default_vault())
    st = DeviceStore(se.home / DB_FILE)
    sv = SessionServer(st, dk, r.backend, StateHub(r.providers))
    wt = DeckWatcher(dp, sv.set_deck)
    ad: Advertiser | None = None
    rf: asyncio.Task[None] | None = None
    ub: asyncio.Task[None] | None = None
    try:
        pt = await sv.start(se.bind, se.port, server_tls_context(pk, se.home / "pki", mtls=True))
        wt.start()
        if r.advertise:
            ad = await advertise(pc, se.bind, pt, b64url(pk.server_spki_sha256))
            rf = asyncio.create_task(ad.keep_fresh())
            ub = start_usb_bridge(se)
        ou.write(f"Deckterity listening on {se.bind}:{pt}\n")
        ou.flush()
        await (sp.wait() if sp is not None else sv.wait_closed())
    finally:
        wt.stop()
        for t in (rf, ub):
            if t is not None:
                t.cancel()
        if ad is not None:
            await ad.stop()
        await sv.close()
        st.close()
    return 0


def start_usb_bridge(se: Settings) -> "asyncio.Task[None] | None":
    adb = find_adb()
    if adb is None:
        log.info("usb_bridge_unavailable")
        return None
    return asyncio.create_task(UsbBridge(AdbCommand(adb), [se.port, se.pair_port]).keep())


def advertised_addresses(bd: str) -> list[str]:
    if bd not in WILDCARDS:
        return ordered_addresses(bd, [])
    return ordered_addresses(lan_host(bd), local_ipv4())


async def advertise(pc: str, bd: str, pt: int, fp: str) -> Advertiser:
    ad = Advertiser(pc, pt, fp, functools.partial(advertised_addresses, bd))
    try:
        await ad.start()
    except OSError as e:
        log.warning("discovery_failed", error_type=type(e).__name__)
    return ad


def cmd_check_config(p: Path, ou: TextIO) -> int:
    try:
        dk = load_deck(p)
    except ConfigError as e:
        ou.write(f"{p} is invalid:\n")
        write_errors(e.errors, ou)
        return 1
    ni = sum(len(pg.item) for pg in dk.config.page)
    ou.write(f"{p} is valid: {len(dk.config.page)} pages, {ni} items\n")
    return 0


def fmt_ts(ts: int | None) -> str:
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d %H:%M")


def fmt_device(d: Device) -> str:
    sa = "revoked" if d.revoked else "active"
    ri = "on" if d.remote_input else "off"
    return f"{d.id}  {d.name:<40}  {fmt_ts(d.created_at)}  {fmt_ts(d.last_seen)}  {sa:<7}  {ri}"


def cmd_devices(st: DeviceStore, ou: TextIO) -> int:
    ds = st.all()
    if not ds:
        ou.write("No paired devices.\n")
        return 0
    ou.write(f"{'id':<36}  {'name':<40}  {'created':<16}  {'last seen':<16}  status   remote\n")
    for d in ds:
        ou.write(fmt_device(d) + "\n")
    return 0


def cmd_revoke(st: DeviceStore, di: str, ou: TextIO) -> int:
    if not st.revoke(di):
        ou.write(f"No device {di}\n")
        return 1
    log.info("revoked", device_id=di)
    ou.write(f"Revoked {di}\n")
    return 0


def cmd_grant(st: DeviceStore, di: str, on: bool, ou: TextIO) -> int:
    if not st.set_remote_input(di, on):
        ou.write(f"No active device {di}\n")
        return 1
    log.info("remote_input_changed", device_id=di, enabled=on)
    ou.write(f"remote-input {'on' if on else 'off'} for {di}\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="deckterity")
    sp = p.add_subparsers(dest="command")
    pr = sp.add_parser("pair", help="pair a new phone")
    pr.add_argument("--no-window", action="store_true", help="only show the QR in the terminal")
    sp.add_parser("run", help="run the agent server")
    sp.add_parser("editor", help="open the editor and start Deckterity in the background (default)")
    sp.add_parser("tray", help="run only the background agent with its tray icon")
    sp.add_parser("shortcut", help="add Deckterity to the Start Menu and Desktop")
    cc = sp.add_parser("check-config", help="validate a deck config file")
    cc.add_argument("path", nargs="?", type=Path, help="defaults to deck.toml in the agent home")
    sp.add_parser("devices", help="list paired devices")
    rv = sp.add_parser("revoke", help="revoke a paired device")
    rv.add_argument("device_id")
    gr = sp.add_parser("grant", help="change a device capability")
    gr.add_argument("device_id")
    gr.add_argument("capability", choices=["remote-input"])
    gr.add_argument("state", choices=["on", "off"])
    return p


def utf8_stdout() -> TextIO:
    if sys.stdout is None:
        return io.StringIO()
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    return sys.stdout


def installed_apps() -> InstalledApps:
    if sys.platform != "win32":
        return InstalledApps({}, {})
    from deckterity.editor.apps import installed_apps as start_menu_apps  # noqa: PLC0415

    return start_menu_apps()


def cmd_editor(se: Settings, ou: TextIO) -> int:
    dp = ensure_deck_file(se.home)
    try:
        load_deck(dp)
    except ConfigError as e:
        ou.write(f"{dp} is invalid, fix it before editing:\n")
        write_errors(e.errors, ou)
        return 2
    if sys.platform == "win32" and start_in_background():
        ou.write("Opening the Deckterity editor. Deckterity keeps running in the taskbar tray.\n")
        return 0
    from deckterity.editor.pairing import EditorPairing  # noqa: PLC0415
    from deckterity.editor.window import run_editor  # noqa: PLC0415

    run_editor(dp, ensure_scripts_dir(se.home), installed_apps(), EditorPairing(se))
    return 0


def start_in_background() -> bool:
    from deckterity.background import ensure_agent, has_console, spawn_detached  # noqa: PLC0415

    if has_console():
        spawn_detached(launch_args("editor"))
        return True
    ensure_agent(launch_args("tray"))
    return False


def shortcut_target(fz: bool, ex: Path, cm: str = "editor") -> tuple[Path, str]:
    if fz:
        return ex, cm
    pw = ex.with_name("pythonw.exe")
    return (pw if pw.is_file() else ex), f"-m deckterity {cm}"


def launch_args(cm: str) -> list[str]:
    tg, ar = shortcut_target(getattr(sys, "frozen", False), Path(sys.executable), cm)
    return [str(tg), *ar.split()]


def cmd_shortcut(ou: TextIO) -> int:
    if sys.platform != "win32":
        ou.write("Shortcuts are only available on Windows.\n")
        return 1
    from deckterity.shortcuts import Launch, create_shortcuts  # noqa: PLC0415

    tg, ar = shortcut_target(getattr(sys, "frozen", False), Path(sys.executable))
    for p in create_shortcuts(Launch(tg, ar, "Open Deckterity"), Path.home()):
        ou.write(f"Created {p}\n")
    return 0


def cmd_tray(se: Settings, ou: TextIO) -> int:
    if sys.platform != "win32":
        ou.write("The tray icon is only available on Windows. Use 'deckterity run'.\n")
        return 1
    from deckterity.tray import run_tray  # noqa: PLC0415

    return run_tray(se, ou)


def run_agent(se: Settings, ou: TextIO) -> int:
    try:
        return asyncio.run(run_server(se, ou))
    except KeyboardInterrupt:
        return 0


def manage_devices(se: Settings, ar: argparse.Namespace, ou: TextIO) -> int:
    st = DeviceStore(se.home / DB_FILE)
    try:
        if ar.command == "devices":
            return cmd_devices(st, ou)
        if ar.command == "revoke":
            return cmd_revoke(st, ar.device_id, ou)
        return cmd_grant(st, ar.device_id, ar.state == "on", ou)
    finally:
        st.close()


APP_COMMANDS: dict[str | None, Callable[[Settings, TextIO], int]] = {
    None: cmd_editor,
    "tray": cmd_tray,
    "run": run_agent,
    "editor": cmd_editor,
}


def main(av: list[str] | None = None, ev: Mapping[str, str] | None = None) -> int:
    ar = build_parser().parse_args(av)
    se = load_settings(ev)
    configure_logging(se.home, se.log_level)
    ou = utf8_stdout()

    if ar.command == "pair":
        return asyncio.run(run_pair(se, ou, TerminalPrompt(ou), wn=not ar.no_window))
    if ar.command == "check-config":
        return cmd_check_config(ar.path or se.home / DECK_FILE, ou)
    if ar.command in APP_COMMANDS:
        return APP_COMMANDS[ar.command](se, ou)
    if ar.command == "shortcut":
        return cmd_shortcut(ou)
    return manage_devices(se, ar, ou)
