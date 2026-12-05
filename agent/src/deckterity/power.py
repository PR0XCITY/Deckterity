import sys

assert sys.platform == "win32"  # noqa: S101

import ctypes
import threading
from ctypes import wintypes

CAPS_SIZE = 256
CAPS_S3 = 5
CAPS_AOAC = 20
HWND_BROADCAST = 0xFFFF
WM_SYSCOMMAND = 0x0112
SC_MONITORPOWER = 0xF170
MONITOR_OFF = 2
SMTO_ABORTIFHUNG = 0x0002
SEND_TIMEOUT_MS = 2000
SLEEP_DELAY_S = 1.0

powrprof = ctypes.WinDLL("powrprof", use_last_error=True)
powrprof.GetPwrCapabilities.argtypes = (ctypes.c_void_p,)
powrprof.GetPwrCapabilities.restype = wintypes.BOOLEAN
powrprof.SetSuspendState.argtypes = (wintypes.BOOLEAN, wintypes.BOOLEAN, wintypes.BOOLEAN)
powrprof.SetSuspendState.restype = wintypes.BOOLEAN
user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SendMessageTimeoutW.argtypes = (
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.POINTER(ctypes.c_size_t),
)
user32.SendMessageTimeoutW.restype = ctypes.c_size_t


def classic_sleep_available() -> bool:
    bf = ctypes.create_string_buffer(CAPS_SIZE)
    if not powrprof.GetPwrCapabilities(bf):
        raise ctypes.WinError(ctypes.get_last_error())
    return bool(bf.raw[CAPS_S3]) and not bf.raw[CAPS_AOAC]


def enter_sleep() -> None:
    if classic_sleep_available():
        powrprof.SetSuspendState(False, False, False)
        return
    rs = ctypes.c_size_t()
    user32.SendMessageTimeoutW(
        HWND_BROADCAST,
        WM_SYSCOMMAND,
        SC_MONITORPOWER,
        MONITOR_OFF,
        SMTO_ABORTIFHUNG,
        SEND_TIMEOUT_MS,
        ctypes.byref(rs),
    )


def sleep_soon() -> None:
    classic_sleep_available()
    tm = threading.Timer(SLEEP_DELAY_S, enter_sleep)
    tm.daemon = True
    tm.start()
