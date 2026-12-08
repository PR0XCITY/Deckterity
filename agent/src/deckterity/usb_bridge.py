import asyncio
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

from deckterity.log import get_logger

ADB_ENV = "DECKTERITY_ADB"
POLL_S = 5.0
ADB_TIMEOUT_S = 5.0
SERIAL_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
DEVICE_FIELDS = 2
REVERSE_FIELDS = 3
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

log = get_logger(__name__)

AdbRunner = Callable[[list[str]], str]


def sdk_adb_paths(ev: Mapping[str, str]) -> list[Path]:
    nm = "adb.exe" if sys.platform == "win32" else "adb"
    out: list[Path] = []
    for k in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if ev.get(k):
            out.append(Path(ev[k]) / "platform-tools" / nm)
    if ev.get("LOCALAPPDATA"):
        out.append(Path(ev["LOCALAPPDATA"]) / "Android" / "Sdk" / "platform-tools" / nm)
    return out


def find_adb(ev: Mapping[str, str] | None = None) -> Path | None:
    e = os.environ if ev is None else ev
    if e.get(ADB_ENV):
        p = Path(e[ADB_ENV])
        return p if p.is_file() else None
    for p in sdk_adb_paths(e):
        if p.is_file():
            return p
    w = shutil.which("adb")
    return Path(w) if w else None


def parse_devices(tx: str) -> list[str]:
    out: list[str] = []
    for ln in tx.splitlines():
        ps = ln.split()
        if len(ps) >= DEVICE_FIELDS and ps[1] == "device" and SERIAL_RE.match(ps[0]):
            out.append(ps[0])
    return out


def parse_reverses(tx: str) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for ln in tx.splitlines():
        ps = ln.split()
        if len(ps) == REVERSE_FIELDS:
            out.add((ps[1], ps[2]))
    return out


class AdbCommand:
    def __init__(self, adb: Path) -> None:
        self._adb = adb

    def __call__(self, ar: list[str]) -> str:
        r = subprocess.run(  # noqa: S603
            [str(self._adb), *ar],
            capture_output=True,
            text=True,
            timeout=ADB_TIMEOUT_S,
            check=False,
            creationflags=NO_WINDOW,
        )
        return r.stdout


class UsbBridge:
    def __init__(self, rn: AdbRunner, ps: list[int]) -> None:
        self._run = rn
        self._ports = ps
        self._ready: set[str] = set()

    @property
    def phones(self) -> int:
        return len(self._ready)

    def sync(self) -> None:
        ds = parse_devices(self._run(["devices"]))
        for d in ds:
            hv = parse_reverses(self._run(["-s", d, "reverse", "--list"]))
            for p in self._ports:
                tc = f"tcp:{p}"
                if (tc, tc) not in hv:
                    self._run(["-s", d, "reverse", tc, tc])
        nw = set(ds)
        if nw != self._ready:
            log.info("usb_bridge_phones", count=len(nw))
        self._ready = nw

    async def keep(self, ev: float = POLL_S) -> None:
        while True:
            try:
                await asyncio.to_thread(self.sync)
            except (OSError, subprocess.SubprocessError) as e:
                log.warning("usb_bridge_failed", error_type=type(e).__name__)
            await asyncio.sleep(ev)
