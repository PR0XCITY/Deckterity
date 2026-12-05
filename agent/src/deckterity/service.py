import asyncio
import concurrent.futures
import io
import threading
from collections.abc import Callable
from typing import Protocol

from deckterity.cli import OpenPairing, Runtime, open_pairing, run_server
from deckterity.log import get_logger
from deckterity.pairing import PairResult
from deckterity.settings import Settings

START_TIMEOUT_S = 10.0
STOP_TIMEOUT_S = 10.0
INVALID_DECK = 2

log = get_logger(__name__)


class PairUi(Protocol):
    def show(self, uri: str, pc: str, cancel: Callable[[], None]) -> None: ...

    async def approve(self, nm: str, sas: str) -> bool: ...

    def finish(self, r: PairResult | None) -> None: ...


class AgentService:
    def __init__(self, se: Settings, rt: Callable[[Settings], Runtime] | None = None) -> None:
        self._settings = se
        self._runtime = rt
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop: asyncio.Event | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._pairing: OpenPairing | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self.running = False
        self.error: str | None = None

    @property
    def pairing(self) -> bool:
        return self._pairing is not None

    @property
    def status(self) -> str:
        if self.error is not None:
            return f"Agent stopped: {self.error}"
        if not self.running:
            return "Agent stopped"
        return "Pairing a phone" if self.pairing else "Agent running"

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="deckterity-agent", daemon=True)
        self._thread.start()
        self._ready.wait(START_TIMEOUT_S)

    def stop(self) -> None:
        lp, sp = self._loop, self._stop
        if lp is not None and sp is not None and not lp.is_closed():
            lp.call_soon_threadsafe(sp.set)
        if self._thread is not None:
            self._thread.join(STOP_TIMEOUT_S)

    def pair(self, ui: PairUi) -> "concurrent.futures.Future[PairResult | None] | None":
        lp = self._loop
        if not self.running or lp is None or self.pairing:
            return None
        return asyncio.run_coroutine_threadsafe(self._pair(ui), lp)

    def _run(self) -> None:
        try:
            if asyncio.run(self._main()) == INVALID_DECK:
                self.error = "deck.toml is invalid"
        except Exception as e:
            self.error = type(e).__name__
            log.error("agent_failed", error_type=type(e).__name__)
        finally:
            self.running = False
            self._ready.set()

    async def _main(self) -> int:
        self._loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        rt = self._runtime(self._settings) if self._runtime is not None else None
        self.running = True
        self._ready.set()
        return await run_server(self._settings, io.StringIO(), rt, self._stop)

    async def _pair(self, ui: PairUi) -> PairResult | None:
        op = await open_pairing(self._settings, ui.approve)
        self._pairing = op
        lp = asyncio.get_running_loop()

        def cancel() -> None:
            lp.call_soon_threadsafe(self._cancel_pairing)

        try:
            ui.show(op.uri, op.pc, cancel)
            r = await op.service.wait()
        finally:
            self._pairing = None
            await op.close()
        ui.finish(r)
        return r

    def _cancel_pairing(self) -> None:
        op = self._pairing
        if op is None:
            return
        t = asyncio.create_task(op.service.close())
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
