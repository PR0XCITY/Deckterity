import asyncio
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal, Protocol

from deckterity.log import get_logger

StateType = Literal["percent", "bool", "media", "text"]
StateValue = int | bool | str | dict[str, str] | None

STATE_TYPES: Mapping[str, StateType] = MappingProxyType(
    {
        "audio.master": "percent",
        "audio.mic_muted": "bool",
        "media.now": "media",
        "sys.cpu": "percent",
        "sys.ram": "percent",
        "obs.scene": "text",
        "obs.recording": "bool",
        "obs.streaming": "bool",
        "radio.bluetooth": "bool",
        "radio.wifi": "bool",
    }
)

log = get_logger(__name__)


class StateProvider(Protocol):
    name: str

    async def poll(self) -> dict[str, StateValue]: ...


Listener = Callable[[dict[str, StateValue]], None]


@dataclass(frozen=True)
class HubConfig:
    interval_s: float = 1.0
    retry_s: float = 30.0
    poll_timeout_s: float = 2.0
    clock: Callable[[], float] = field(default=time.monotonic)


@dataclass
class ProviderSlot:
    provider: StateProvider
    keys: set[str] = field(default_factory=set)
    disabled_until: float = 0.0
    failing: bool = False


class StateHub:
    def __init__(self, ps: Sequence[StateProvider], cf: HubConfig | None = None) -> None:
        self._cfg = cf or HubConfig()
        self._slots = [ProviderSlot(p) for p in ps]
        self._values: dict[str, StateValue] = {}
        self._listeners: list[Listener] = []

    @property
    def snapshot(self) -> dict[str, StateValue]:
        return dict(self._values)

    def subscribe(self, fn: Listener) -> None:
        self._listeners.append(fn)

    async def run(self) -> None:
        while True:
            await self.tick()
            await asyncio.sleep(self._cfg.interval_s)

    async def tick(self) -> dict[str, StateValue]:
        ch: dict[str, StateValue] = {}
        for sl in self._slots:
            ch.update(await self._poll_slot(sl))
        if ch:
            for fn in self._listeners:
                fn(ch)
        return ch

    async def _poll_slot(self, sl: ProviderSlot) -> dict[str, StateValue]:
        t = self._cfg.clock()
        if t < sl.disabled_until:
            return {}
        try:
            vs = await asyncio.wait_for(sl.provider.poll(), self._cfg.poll_timeout_s)
        except Exception as e:
            return self._disable(sl, t, e)

        vs = {k: v for k, v in vs.items() if k in STATE_TYPES}
        if sl.failing:
            log.info("state_provider_recovered", provider=sl.provider.name)
            sl.failing = False
        gone = [k for k in sl.keys - vs.keys() if k in self._values]
        for k in gone:
            del self._values[k]
        ch: dict[str, StateValue] = dict.fromkeys(gone)
        for k, v in vs.items():
            if k not in self._values or self._values[k] != v:
                ch[k] = v
            self._values[k] = v
        sl.keys = set(vs)
        return ch

    def _disable(self, sl: ProviderSlot, t: float, e: Exception) -> dict[str, StateValue]:
        if not sl.failing:
            log.warning(
                "state_provider_disabled",
                provider=sl.provider.name,
                error_type=type(e).__name__,
                retry_s=self._cfg.retry_s,
            )
        sl.failing = True
        sl.disabled_until = t + self._cfg.retry_s
        ch: dict[str, StateValue] = {k: None for k in sl.keys if k in self._values}
        for k in sl.keys:
            self._values.pop(k, None)
        sl.keys = set()
        return ch


class SystemProvider:
    name = "system"

    async def poll(self) -> dict[str, StateValue]:
        return await asyncio.to_thread(read_system)


def read_system() -> dict[str, StateValue]:
    import psutil  # noqa: PLC0415

    return {
        "sys.cpu": round(psutil.cpu_percent(interval=None)),
        "sys.ram": round(psutil.virtual_memory().percent),
    }
