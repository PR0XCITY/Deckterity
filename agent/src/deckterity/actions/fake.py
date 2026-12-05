import threading
from collections.abc import Sequence
from dataclasses import dataclass

from deckterity.actions.backend import MouseButton, RadioKind


class FakeActionError(RuntimeError):
    pass


@dataclass(frozen=True)
class BackendCall:
    method: str
    args: tuple[object, ...] = ()


class FakeBackend:
    def __init__(self, fl: frozenset[str] = frozenset()) -> None:
        self.failing = fl
        self.calls: list[BackendCall] = []
        self._lock = threading.Lock()

    def _record(self, mt: str, *ar: object) -> None:
        if mt in self.failing:
            raise FakeActionError(mt)
        with self._lock:
            self.calls.append(BackendCall(mt, ar))

    def send_keys(self, vk: Sequence[int]) -> None:
        self._record("send_keys", tuple(vk))

    def set_master_volume(self, v: int) -> None:
        self._record("set_master_volume", v)

    def toggle_mic_mute(self) -> None:
        self._record("toggle_mic_mute")

    def toggle_app_mute(self, pr: str) -> None:
        self._record("toggle_app_mute", pr)

    def launch(self, pt: str) -> None:
        self._record("launch", pt)

    def launch_store_app(self, aid: str) -> None:
        self._record("launch_store_app", aid)

    def open_url(self, u: str) -> None:
        self._record("open_url", u)

    def lock(self) -> None:
        self._record("lock")

    def sleep(self) -> None:
        self._record("sleep")

    def shutdown(self) -> None:
        self._record("shutdown")

    def cancel_shutdown(self) -> None:
        self._record("cancel_shutdown")

    def obs_scene(self, nm: str) -> None:
        self._record("obs_scene", nm)

    def obs_toggle_record(self) -> None:
        self._record("obs_toggle_record")

    def obs_toggle_stream(self) -> None:
        self._record("obs_toggle_stream")

    def toggle_radio(self, kd: RadioKind) -> None:
        self._record("toggle_radio", kd)

    def run_script(self, nm: str) -> None:
        self._record("run_script", nm)

    def pointer(self, dx: int, dy: int) -> None:
        self._record("pointer", dx, dy)

    def click(self, b: MouseButton) -> None:
        self._record("click", b)

    def scroll(self, dy: int) -> None:
        self._record("scroll", dy)

    def text(self, s: str) -> None:
        self._record("text", s)
