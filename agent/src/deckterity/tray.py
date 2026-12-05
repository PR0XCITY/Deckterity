import sys

assert sys.platform == "win32"  # noqa: S101

import concurrent.futures
import ctypes
import subprocess
import threading
from pathlib import Path
from typing import Any, TextIO

import pystray
import win32api
import win32event
import winerror
from PIL import Image, ImageDraw

from deckterity.cli import launch_args, shortcut_target
from deckterity.log import get_logger
from deckterity.pair_view import run_pair_view
from deckterity.pair_window import PairWindow
from deckterity.pairing import PairResult
from deckterity.service import AgentService
from deckterity.settings import Settings
from deckterity.shortcuts import Launch, set_startup, startup_link

MUTEX_NAME = "Local\\DeckterityAgent"
TITLE = "Deckterity"
ICON_PX = 64
ACCENT = (124, 156, 255, 255)
TILE = (16, 20, 34, 255)
STATUS_POLL_S = 2.0
MB_ICONINFORMATION = 0x40
DETACHED = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

log = get_logger(__name__)


def draw_icon() -> Image.Image:
    im = Image.new("RGBA", (ICON_PX, ICON_PX), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.rounded_rectangle((2, 2, 61, 61), radius=14, fill=ACCENT)
    for r in range(2):
        for c in range(3):
            x, y = 13 + c * 14, 20 + r * 14
            dr.rounded_rectangle((x, y, x + 10, y + 10), radius=3, fill=TILE)
    return im


def has_console() -> bool:
    return bool(ctypes.windll.kernel32.GetConsoleWindow())


def message_box(tx: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, tx, TITLE, MB_ICONINFORMATION)


def claim_instance() -> Any:
    h = win32event.CreateMutex(None, False, MUTEX_NAME)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return None
    return h


def spawn_detached(ar: list[str]) -> None:
    subprocess.Popen(  # noqa: S603
        ar,
        creationflags=DETACHED,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )


def tray_launch() -> Launch:
    tg, ar = shortcut_target(getattr(sys, "frozen", False), Path(sys.executable), "tray")
    return Launch(tg, ar, "Run Deckterity in the background")


class TrayApp:
    def __init__(self, sv: AgentService) -> None:
        self._service = sv
        self._quit = threading.Event()
        self._icon = pystray.Icon(
            "deckterity",
            draw_icon(),
            TITLE,
            pystray.Menu(
                pystray.MenuItem(self.status_text, None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Pair a phone", self.pair, default=True, enabled=self.can_pair),
                pystray.MenuItem("Open editor", self.open_editor),
                pystray.MenuItem(
                    "Start with Windows", self.toggle_startup, checked=self.starts_with_windows
                ),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit", self.quit),
            ),
        )

    def run(self) -> None:
        self._service.start()
        self._icon.run(setup=self.setup)

    def setup(self, ic: Any) -> None:
        ic.visible = True
        if self._service.error is not None:
            ic.notify(self._service.status, TITLE)
        else:
            ic.notify("Running in the background. Right-click the tray icon for options.", TITLE)
        st = self._service.status
        while not self._quit.wait(STATUS_POLL_S):
            if self._service.status != st:
                st = self._service.status
                ic.update_menu()

    def status_text(self, it: Any) -> str:
        return self._service.status

    def can_pair(self, it: Any) -> bool:
        return self._service.running and not self._service.pairing

    def starts_with_windows(self, it: Any) -> bool:
        return startup_link().is_file()

    def pair(self, ic: Any, it: Any) -> None:
        fu = self._service.pair(PairWindow(run_pair_view))
        if fu is None:
            ic.notify(self._service.status, TITLE)
            return
        fu.add_done_callback(self.paired)

    def paired(self, fu: "concurrent.futures.Future[PairResult | None]") -> None:
        if fu.cancelled():
            return
        ex = fu.exception()
        if ex is not None:
            log.error("pairing_failed", error_type=type(ex).__name__)
            self._icon.notify("Could not start pairing.", TITLE)
            return
        r = fu.result()
        if r is not None:
            self._icon.notify(f"Paired {r.name}.", TITLE)

    def open_editor(self, ic: Any, it: Any) -> None:
        subprocess.Popen(launch_args("editor"), close_fds=True)  # noqa: S603

    def toggle_startup(self, ic: Any, it: Any) -> None:
        set_startup(not startup_link().is_file(), tray_launch(), Path.home())
        ic.update_menu()

    def quit(self, ic: Any, it: Any) -> None:
        self._quit.set()
        self._service.stop()
        ic.stop()


def run_tray(se: Settings, ou: TextIO) -> int:
    if has_console():
        spawn_detached(launch_args("tray"))
        ou.write("Deckterity is running in the background. Find it in the taskbar tray.\n")
        return 0
    mx = claim_instance()
    if mx is None:
        message_box("Deckterity is already running. Find it in the taskbar tray.")
        return 0
    TrayApp(AgentService(se)).run()
    win32api.CloseHandle(mx)
    return 0
