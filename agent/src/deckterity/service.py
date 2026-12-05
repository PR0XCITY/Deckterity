import asyncio
import io
import threading
from collections.abc import Callable

from deckterity.cli import Runtime, run_server
from deckterity.log import get_logger
from deckterity.settings import Settings

START_TIMEOUT_S = 10.0
STOP_TIMEOUT_S = 10.0
INVALID_DECK = 2

log = get_logger(__name__)


class AgentService:
    def __init__(self, se: Settings, rt: Callable[[Settings], Runtime] | None = None) -> None:
        self._settings = se
        self._runtime = rt
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop: asyncio.Event | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self.running = False
        self.error: str | None = None

    @property
    def status(self) -> str:
        if self.error is not None:
            return f"Agent stopped: {self.error}"
        return "Agent running" if self.running else "Agent stopped"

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
