import threading
from collections.abc import Mapping
from dataclasses import dataclass, field


class FakeActionError(RuntimeError):
    pass


@dataclass(frozen=True)
class BackendCall:
    kind: str
    action: str | None = None
    args: Mapping[str, object] = field(default_factory=dict)
    value: object = None


class FakeBackend:
    def __init__(self, fl: frozenset[str] = frozenset()) -> None:
        self.failing = fl
        self.calls: list[BackendCall] = []
        self._lock = threading.Lock()

    def _record(self, c: BackendCall) -> None:
        with self._lock:
            self.calls.append(c)

    def run_action(self, ac: str, ar: Mapping[str, object], v: int | None) -> None:
        if ac in self.failing:
            raise FakeActionError(ac)
        self._record(BackendCall("action", ac, dict(ar), v))

    def pointer(self, dx: int, dy: int) -> None:
        self._record(BackendCall("pointer", value=(dx, dy)))

    def click(self, b: str) -> None:
        self._record(BackendCall("click", value=b))

    def scroll(self, dy: int) -> None:
        self._record(BackendCall("scroll", value=dy))

    def text(self, s: str) -> None:
        self._record(BackendCall("text", value=s))
