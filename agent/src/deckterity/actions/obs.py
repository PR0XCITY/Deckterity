import logging
import threading
from collections.abc import Callable
from contextlib import suppress
from typing import Any
from urllib.parse import urlsplit

DEFAULT_OBS_PORT = 4455
OBS_TIMEOUT_S = 3
LIBRARY_LOGGER = "obsws_python"

ClientFactory = Callable[..., Any]


def default_factory(**kw: Any) -> Any:
    import obsws_python  # noqa: PLC0415

    return obsws_python.ReqClient(**kw)


def silence_library_logs() -> None:
    lg = logging.getLogger(LIBRARY_LOGGER)
    lg.setLevel(logging.CRITICAL + 1)
    lg.propagate = False


class ObsController:
    def __init__(self, url: str, pw: str, fc: ClientFactory = default_factory) -> None:
        silence_library_logs()
        u = urlsplit(url)
        if u.scheme not in {"ws", "wss"} or not u.hostname:
            raise ValueError("OBS_WS_URL must use the ws or wss scheme")
        self._host = u.hostname
        self._port = u.port or DEFAULT_OBS_PORT
        self._password = pw
        self._factory = fc
        self._client: Any = None
        self._lock = threading.Lock()

    def _call(self, nm: str, *ar: object) -> Any:
        with self._lock:
            if self._client is None:
                self._client = self._factory(
                    host=self._host,
                    port=self._port,
                    password=self._password,
                    timeout=OBS_TIMEOUT_S,
                )
            try:
                return getattr(self._client, nm)(*ar)
            except Exception:
                self._drop()
                raise

    def _drop(self) -> None:
        c, self._client = self._client, None
        with suppress(Exception):
            c.disconnect()

    def set_scene(self, nm: str) -> None:
        self._call("set_current_program_scene", nm)

    def toggle_record(self) -> None:
        self._call("toggle_record")

    def toggle_stream(self) -> None:
        self._call("toggle_stream")

    def status(self) -> dict[str, str | bool]:
        sc = self._call("get_current_program_scene")
        rc = self._call("get_record_status")
        st = self._call("get_stream_status")
        return {
            "obs.scene": str(sc.current_program_scene_name),
            "obs.recording": bool(rc.output_active),
            "obs.streaming": bool(st.output_active),
        }
