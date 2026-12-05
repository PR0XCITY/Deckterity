import argparse
import asyncio
import io
import socket
import sys
import threading
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import TextIO

from deckterity.actions.fake import FakeBackend
from deckterity.config import builtin_deck
from deckterity.log import configure_logging, get_logger
from deckterity.pairing import Approver, PairingService, PairInvite
from deckterity.pki import default_vault, load_or_create_pki, server_tls_context
from deckterity.qr import render_ascii, render_png, show_window
from deckterity.server import SessionServer
from deckterity.settings import Settings, load_settings
from deckterity.store import Device, DeviceStore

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


class TerminalPrompt:
    def __init__(self, ou: TextIO, rd: Callable[[], str] = sys.stdin.readline) -> None:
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


async def run_pair(se: Settings, ou: TextIO, ap: Approver, wn: bool = True) -> int:
    pc = pc_name()
    pk = load_or_create_pki(se.home, pc, default_vault())
    st = DeviceStore(se.home / DB_FILE)
    sv = PairingService(pk, st, ap)
    ev = threading.Event()
    try:
        pt = await sv.start(se.bind, se.pair_port, server_tls_context(pk, se.home / "pki"))
        iv = PairInvite(lan_host(se.bind), pt, se.port, pk.server_spki_sha256, sv.token, pc)
        uri = iv.uri()
        ou.write("Scan this code with the Deckterity app:\n")
        render_ascii(uri, ou)
        ou.write(f"\n{uri}\n")
        ou.flush()
        if wn:
            show_window(render_png(uri), f"Deckterity pairing - {pc}", ev)
        r = await sv.wait()
    finally:
        ev.set()
        await sv.close()
        st.close()

    if r is None:
        ou.write("Pairing did not complete.\n")
        return 1
    ou.write(f"Paired {r.name} as {r.device_id}\n")
    return 0


async def run_server(se: Settings, ou: TextIO) -> int:
    pk = load_or_create_pki(se.home, pc_name(), default_vault())
    st = DeviceStore(se.home / DB_FILE)
    sv = SessionServer(st, builtin_deck(), FakeBackend())
    try:
        pt = await sv.start(se.bind, se.port, server_tls_context(pk, se.home / "pki", mtls=True))
        log.warning("simulated_backend", detail="actions are recorded, not executed")
        ou.write(f"Deckterity listening on {se.bind}:{pt}\n")
        ou.flush()
        await sv.wait_closed()
    finally:
        await sv.close()
        st.close()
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
    sp = p.add_subparsers(dest="command", required=True)
    pr = sp.add_parser("pair", help="pair a new phone")
    pr.add_argument("--no-window", action="store_true", help="only show the QR in the terminal")
    sp.add_parser("run", help="run the agent server")
    sp.add_parser("devices", help="list paired devices")
    rv = sp.add_parser("revoke", help="revoke a paired device")
    rv.add_argument("device_id")
    gr = sp.add_parser("grant", help="change a device capability")
    gr.add_argument("device_id")
    gr.add_argument("capability", choices=["remote-input"])
    gr.add_argument("state", choices=["on", "off"])
    return p


def utf8_stdout() -> TextIO:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    return sys.stdout


def main(av: list[str] | None = None, ev: Mapping[str, str] | None = None) -> int:
    ar = build_parser().parse_args(av)
    se = load_settings(ev)
    configure_logging(se.home, se.log_level)
    ou = utf8_stdout()

    if ar.command == "pair":
        return asyncio.run(run_pair(se, ou, TerminalPrompt(ou), wn=not ar.no_window))
    if ar.command == "run":
        try:
            return asyncio.run(run_server(se, ou))
        except KeyboardInterrupt:
            return 0

    st = DeviceStore(se.home / DB_FILE)
    try:
        if ar.command == "devices":
            return cmd_devices(st, ou)
        if ar.command == "revoke":
            return cmd_revoke(st, ar.device_id, ou)
        return cmd_grant(st, ar.device_id, ar.state == "on", ou)
    finally:
        st.close()
