import asyncio
import concurrent.futures
import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass

from deckterity.pairing import PairResult


@dataclass(frozen=True)
class AskEvent:
    name: str
    sas: str


@dataclass(frozen=True)
class DoneEvent:
    result: PairResult | None


PairEvent = AskEvent | DoneEvent


def ignore_cancel() -> None:
    return None


class PairWindow:
    def __init__(self, vw: Callable[["PairWindow"], None]) -> None:
        self._view = vw
        self._events: queue.Queue[PairEvent] = queue.Queue()
        self._lock = threading.Lock()
        self._pending: concurrent.futures.Future[bool] | None = None
        self._cancel: Callable[[], None] = ignore_cancel
        self._closed = False
        self._finished = False
        self.uri = ""
        self.pc = ""

    def show(self, uri: str, pc: str, cancel: Callable[[], None]) -> None:
        self.uri, self.pc, self._cancel = uri, pc, cancel
        threading.Thread(target=self._view, args=(self,), name="pair-window", daemon=True).start()

    async def approve(self, nm: str, sas: str) -> bool:
        fu: concurrent.futures.Future[bool] = concurrent.futures.Future()
        with self._lock:
            if self._closed:
                return False
            self._pending = fu
        self._events.put(AskEvent(nm, sas))
        return await asyncio.wrap_future(fu)

    def finish(self, r: PairResult | None) -> None:
        with self._lock:
            self._finished = True
        self._events.put(DoneEvent(r))

    def answer(self, ok: bool) -> None:
        with self._lock:
            fu, self._pending = self._pending, None
        if fu is not None and not fu.done():
            fu.set_result(ok)

    def closed(self) -> None:
        with self._lock:
            self._closed = True
            fn = not self._finished
        self.answer(False)
        if fn:
            self._cancel()

    def next_event(self) -> PairEvent | None:
        try:
            return self._events.get_nowait()
        except queue.Empty:
            return None
