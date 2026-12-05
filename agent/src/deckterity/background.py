import sys

assert sys.platform == "win32"  # noqa: S101

import ctypes
import subprocess
from typing import Any

import pywintypes
import win32api
import win32event
import winerror

MUTEX_NAME = "Local\\DeckterityAgent"
SYNCHRONIZE = 0x00100000
DETACHED = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP


def has_console() -> bool:
    return bool(ctypes.windll.kernel32.GetConsoleWindow())


def claim_instance() -> Any:
    h = win32event.CreateMutex(None, False, MUTEX_NAME)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        win32api.CloseHandle(h)
        return None
    return h


def agent_running() -> bool:
    try:
        h = win32event.OpenMutex(SYNCHRONIZE, False, MUTEX_NAME)
    except pywintypes.error:
        return False
    win32api.CloseHandle(h)
    return True


def spawn_detached(ar: list[str]) -> None:
    subprocess.Popen(  # noqa: S603
        ar,
        creationflags=DETACHED,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )


def ensure_agent(ar: list[str]) -> bool:
    if agent_running():
        return False
    spawn_detached(ar)
    return True
