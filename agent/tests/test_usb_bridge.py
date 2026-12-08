import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

from deckterity import usb_bridge
from deckterity.usb_bridge import (
    AdbCommand,
    UsbBridge,
    find_adb,
    parse_devices,
    parse_reverses,
    sdk_adb_paths,
)

DEVICES = (
    "List of devices attached\n"
    "ZD222GXS27\tdevice\n"
    "emulator-5554\toffline\n"
    "R58M\tunauthorized\n"
    "192.168.1.5:5555\tdevice\n"
    "bad;serial\tdevice\n"
    "\n"
)


class FakeAdb:
    def __init__(self, dv: str, rv: str = "") -> None:
        self.devices = dv
        self.reverses = rv
        self.calls: list[list[str]] = []

    def __call__(self, ar: list[str]) -> str:
        self.calls.append(ar)
        if ar == ["devices"]:
            return self.devices
        if ar[-1] == "--list":
            return self.reverses
        return ""


def test_parse_devices_keeps_ready_phones_with_safe_serials() -> None:
    assert parse_devices(DEVICES) == ["ZD222GXS27", "192.168.1.5:5555"]
    assert parse_devices("") == []


def test_parse_reverses() -> None:
    tx = "UsbFfs tcp:47821 tcp:47821\nhost-19 tcp:47822 tcp:47822\nnoise\n"
    assert parse_reverses(tx) == {("tcp:47821", "tcp:47821"), ("tcp:47822", "tcp:47822")}


def test_sync_adds_missing_tunnels_only() -> None:
    fk = FakeAdb("List of devices attached\nZD222GXS27\tdevice\n", "UsbFfs tcp:47821 tcp:47821\n")
    ub = UsbBridge(fk, [47821, 47822])
    ub.sync()
    assert fk.calls == [
        ["devices"],
        ["-s", "ZD222GXS27", "reverse", "--list"],
        ["-s", "ZD222GXS27", "reverse", "tcp:47822", "tcp:47822"],
    ]
    assert ub.phones == 1


def test_sync_without_phones() -> None:
    fk = FakeAdb("List of devices attached\n\n")
    ub = UsbBridge(fk, [47821])
    ub.sync()
    assert fk.calls == [["devices"]]
    assert ub.phones == 0


async def test_keep_survives_adb_errors() -> None:
    class Broken:
        calls = 0

        def __call__(self, ar: list[str]) -> str:
            Broken.calls += 1
            raise subprocess.TimeoutExpired("adb", 5)

    t = asyncio.create_task(UsbBridge(Broken(), [47821]).keep(0.01))
    await asyncio.sleep(0.1)
    t.cancel()
    assert Broken.calls >= 2


def test_find_adb_prefers_the_override(tmp_path: Path) -> None:
    ad = tmp_path / "adb.exe"
    ad.write_bytes(b"")
    assert find_adb({"DECKTERITY_ADB": str(ad)}) == ad
    assert find_adb({"DECKTERITY_ADB": str(tmp_path / "missing")}) is None


def test_find_adb_looks_in_the_sdk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(usb_bridge.shutil, "which", none_found)
    nm = "adb.exe" if sys.platform == "win32" else "adb"
    pt = tmp_path / "Android" / "Sdk" / "platform-tools"
    pt.mkdir(parents=True)
    assert find_adb({"LOCALAPPDATA": str(tmp_path)}) is None
    (pt / nm).write_bytes(b"")
    assert find_adb({"LOCALAPPDATA": str(tmp_path)}) == pt / nm
    monkeypatch.setattr(usb_bridge.shutil, "which", path_adb)
    assert find_adb({"LOCALAPPDATA": str(tmp_path)}) == pt / nm
    assert find_adb({}) == Path("/usr/bin/adb")
    assert sdk_adb_paths({"ANDROID_HOME": "/sdk"})[0] == Path("/sdk") / "platform-tools" / nm


def test_adb_command_runs_the_binary() -> None:
    out = AdbCommand(Path(sys.executable))(["-c", "print('ok')"])
    assert out.strip() == "ok"


def none_found(nm: str) -> None:
    return None


def path_adb(nm: str) -> str:
    return "/usr/bin/adb"
