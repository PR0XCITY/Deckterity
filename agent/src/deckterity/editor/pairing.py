import asyncio
import queue
import threading
from collections.abc import Callable
from typing import Protocol

from deckterity.cli import open_pairing
from deckterity.log import get_logger
from deckterity.pair_window import PairWindow
from deckterity.pairing import PairResult
from deckterity.settings import Settings

log = get_logger(__name__)


class PairUi(Protocol):
    def show(self, uri: str, pc: str, cancel: Callable[[], None]) -> None: ...

    async def approve(self, nm: str, sas: str) -> bool: ...

    def finish(self, r: PairResult | None) -> None: ...


async def pair_with_ui(se: Settings, ui: PairUi) -> PairResult | None:
    op = await open_pairing(se, ui.approve)
    lp = asyncio.get_running_loop()
    ts: set[asyncio.Task[None]] = set()

    def close_soon() -> None:
        t = lp.create_task(op.service.close())
        ts.add(t)
        t.add_done_callback(ts.discard)

    def cancel() -> None:
        if not lp.is_closed():
            lp.call_soon_threadsafe(close_soon)

    try:
        ui.show(op.uri, op.pc, cancel)
        r = await op.service.wait()
    finally:
        await op.close()
    ui.finish(r)
    return r


class EditorPairing:
    def __init__(self, se: Settings) -> None:
        self._settings = se
        self._windows: queue.Queue[PairWindow] = queue.Queue()
        self._errors: queue.Queue[str] = queue.Queue()
        self._results: queue.Queue[PairResult] = queue.Queue()
        self._thread: threading.Thread | None = None

    @property
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        if self.busy:
            return False
        pw = PairWindow(self._windows.put)
        self._thread = threading.Thread(target=self._run, args=(pw,), name="pairing", daemon=True)
        self._thread.start()
        return True

    def join(self, tm: float) -> None:
        if self._thread is not None:
            self._thread.join(tm)

    def next_window(self) -> PairWindow | None:
        try:
            return self._windows.get_nowait()
        except queue.Empty:
            return None

    def next_error(self) -> str | None:
        try:
            return self._errors.get_nowait()
        except queue.Empty:
            return None

    def next_result(self) -> PairResult | None:
        try:
            return self._results.get_nowait()
        except queue.Empty:
            return None

    def _run(self, pw: PairWindow) -> None:
        try:
            r = asyncio.run(pair_with_ui(self._settings, pw))
        except Exception as e:
            log.error("pairing_failed", error_type=type(e).__name__)
            self._errors.put(type(e).__name__)
            return
        if r is not None:
            self._results.put(r)
