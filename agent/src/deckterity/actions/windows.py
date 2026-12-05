import sys

assert sys.platform == "win32"  # noqa: S101

import asyncio
import ctypes
import os
import subprocess
import threading
import webbrowser
from collections.abc import Sequence
from contextlib import suppress
from ctypes import wintypes
from pathlib import Path

import comtypes
from pycaw.pycaw import AudioUtilities

from deckterity.actions.backend import MouseButton, RadioKind
from deckterity.actions.obs import ObsController
from deckterity.power import sleep_soon
from deckterity.power_commands import cancel_shutdown_command, shutdown_command
from deckterity.radios import toggle_radio_async
from deckterity.scripts import SCRIPT_SUFFIXES, script_command
from deckterity.store_apps import store_app_command

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800
WHEEL_DELTA = 120
VK_RETURN = 0x0D
EXTENDED_KEYS = frozenset({*range(0x21, 0x29), 0x2C, 0x2D, 0x2E, 0x5B, *range(0xAD, 0xB4)})
CLICKS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
}

ULONG_PTR = ctypes.c_size_t
ERROR_NO_SHUTDOWN_IN_PROGRESS = 1116
CANCEL_OK = frozenset({0, ERROR_NO_SHUTDOWN_IN_PROGRESS})


class MouseInput(ctypes.Structure):
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class KeyboardInput(ctypes.Structure):
    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class HardwareInput(ctypes.Structure):
    _fields_ = (
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    )


class InputUnion(ctypes.Union):
    _fields_ = (("mi", MouseInput), ("ki", KeyboardInput), ("hi", HardwareInput))


class Input(ctypes.Structure):
    _fields_ = (("type", wintypes.DWORD), ("u", InputUnion))


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.LockWorkStation.restype = wintypes.BOOL

com_state = threading.local()


def ensure_com() -> None:
    if getattr(com_state, "ready", False):
        return
    with suppress(OSError):
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    com_state.ready = True


def key_input(vk: int, sc: int, fl: int) -> Input:
    return Input(type=INPUT_KEYBOARD, u=InputUnion(ki=KeyboardInput(vk, sc, fl, 0, 0)))


def mouse_input(dx: int, dy: int, dt: int, fl: int) -> Input:
    return Input(type=INPUT_MOUSE, u=InputUnion(mi=MouseInput(dx, dy, dt, fl, 0, 0)))


def vk_flags(vk: int) -> int:
    return KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_KEYS else 0


def send_inputs(xs: Sequence[Input]) -> None:
    ar = (Input * len(xs))(*xs)
    n = user32.SendInput(len(xs), ar, ctypes.sizeof(Input))
    if n != len(xs):
        raise ctypes.WinError(ctypes.get_last_error())


class WindowsBackend:
    def __init__(self, ob: ObsController, sd: Path) -> None:
        self._obs = ob
        self._scripts = sd

    def send_keys(self, vk: Sequence[int]) -> None:
        dn = [key_input(k, 0, vk_flags(k)) for k in vk]
        up = [key_input(k, 0, vk_flags(k) | KEYEVENTF_KEYUP) for k in reversed(vk)]
        send_inputs([*dn, *up])

    def set_master_volume(self, v: int) -> None:
        ensure_com()
        AudioUtilities.GetSpeakers().EndpointVolume.SetMasterVolumeLevelScalar(v / 100, None)

    def toggle_mic_mute(self) -> None:
        ensure_com()
        ev = AudioUtilities.CreateDevice(AudioUtilities.GetMicrophone()).EndpointVolume
        ev.SetMute(not ev.GetMute(), None)

    def toggle_app_mute(self, pr: str) -> None:
        ensure_com()
        ss = [
            s
            for s in AudioUtilities.GetAllSessions()
            if s.Process is not None and s.Process.name().lower() == pr.lower()
        ]
        if not ss:
            raise LookupError("no audio session for process")
        m = not ss[0].SimpleAudioVolume.GetMute()
        for s in ss:
            s.SimpleAudioVolume.SetMute(m, None)

    def launch(self, pt: str) -> None:
        p = Path(pt)
        if not p.is_file():
            raise FileNotFoundError(p.name)
        subprocess.Popen([str(p)], cwd=p.parent, close_fds=True)  # noqa: S603

    def launch_store_app(self, aid: str) -> None:
        subprocess.Popen(store_app_command(aid), close_fds=True)  # noqa: S603

    def open_url(self, u: str) -> None:
        if not webbrowser.open(u, new=2):
            raise OSError("no browser available")

    def lock(self) -> None:
        if not user32.LockWorkStation():
            raise ctypes.WinError(ctypes.get_last_error())

    def sleep(self) -> None:
        sleep_soon()

    def shutdown(self) -> None:
        run_fixed(shutdown_command(os.environ))

    def cancel_shutdown(self) -> None:
        run_fixed(cancel_shutdown_command(os.environ), CANCEL_OK)

    def obs_scene(self, nm: str) -> None:
        self._obs.set_scene(nm)

    def obs_toggle_record(self) -> None:
        self._obs.toggle_record()

    def obs_toggle_stream(self) -> None:
        self._obs.toggle_stream()

    def toggle_radio(self, kd: RadioKind) -> None:
        asyncio.run(toggle_radio_async(kd))

    def run_script(self, nm: str) -> None:
        p = self._scripts / nm
        if p.name != nm or p.suffix.lower() not in SCRIPT_SUFFIXES or not p.is_file():
            raise FileNotFoundError(nm)
        subprocess.Popen(  # noqa: S603
            script_command(nm),
            cwd=self._scripts,
            close_fds=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def pointer(self, dx: int, dy: int) -> None:
        send_inputs([mouse_input(dx, dy, 0, MOUSEEVENTF_MOVE)])

    def click(self, b: MouseButton) -> None:
        dn, up = CLICKS[b]
        send_inputs([mouse_input(0, 0, 0, dn), mouse_input(0, 0, 0, up)])

    def scroll(self, dy: int) -> None:
        send_inputs([mouse_input(0, 0, (dy * WHEEL_DELTA) & 0xFFFFFFFF, MOUSEEVENTF_WHEEL)])

    def text(self, s: str) -> None:
        xs: list[Input] = []
        for ch in s:
            if ch == "\n":
                xs += [key_input(VK_RETURN, 0, 0), key_input(VK_RETURN, 0, KEYEVENTF_KEYUP)]
                continue
            bs = ch.encode("utf-16-le")
            for i in range(0, len(bs), 2):
                cu = int.from_bytes(bs[i : i + 2], "little")
                xs += [
                    key_input(0, cu, KEYEVENTF_UNICODE),
                    key_input(0, cu, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP),
                ]
        send_inputs(xs)


def run_fixed(cm: list[str], ok: frozenset[int] = frozenset({0})) -> None:
    r = subprocess.run(  # noqa: S603
        cm, capture_output=True, timeout=10, check=False, creationflags=subprocess.CREATE_NO_WINDOW
    )
    if r.returncode not in ok:
        raise OSError(f"{Path(cm[0]).name} exited with {r.returncode}")
