import ctypes
import importlib
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def test_windows_modules_import() -> None:
    aw = importlib.import_module("deckterity.actions.windows")
    importlib.import_module("deckterity.state.windows")
    assert ctypes.sizeof(aw.Input) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


def test_input_builders_do_not_send() -> None:
    aw = importlib.import_module("deckterity.actions.windows")
    k = aw.key_input(0x41, 0, aw.KEYEVENTF_KEYUP)
    assert (k.type, k.u.ki.wVk, k.u.ki.dwFlags) == (aw.INPUT_KEYBOARD, 0x41, aw.KEYEVENTF_KEYUP)
    m = aw.mouse_input(3, -4, 0, aw.MOUSEEVENTF_MOVE)
    assert (m.type, m.u.mi.dx, m.u.mi.dy) == (aw.INPUT_MOUSE, 3, -4)
    assert aw.vk_flags(0x25) == aw.KEYEVENTF_EXTENDEDKEY
    assert aw.vk_flags(0x41) == 0
