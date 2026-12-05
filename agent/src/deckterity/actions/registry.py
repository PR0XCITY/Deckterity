from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from types import MappingProxyType
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from deckterity.actions.backend import Backend
from deckterity.scripts import SCRIPT_RE
from deckterity.store_apps import APP_ID_RE

ActionKind = Literal["button", "slider"]

VK_MEDIA_NEXT = 0xB0
VK_MEDIA_PREV = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF

MODIFIERS: Mapping[str, int] = MappingProxyType(
    {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B}
)
NAMED_KEYS: Mapping[str, int] = MappingProxyType(
    {
        "space": 0x20,
        "enter": 0x0D,
        "tab": 0x09,
        "esc": 0x1B,
        "backspace": 0x08,
        "delete": 0x2E,
        "insert": 0x2D,
        "home": 0x24,
        "end": 0x23,
        "pageup": 0x21,
        "pagedown": 0x22,
        "left": 0x25,
        "up": 0x26,
        "right": 0x27,
        "down": 0x28,
        "printscreen": 0x2C,
        **{chr(c): c - 32 for c in range(ord("a"), ord("z") + 1)},
        **{str(d): 0x30 + d for d in range(10)},
        **{f"f{n}": 0x6F + n for n in range(1, 25)},
    }
)
MAX_COMBO_KEYS = 4
MAX_URL = 2048


def parse_combo(s: str) -> tuple[int, ...]:
    ps = s.strip().lower().split("+")
    if not 1 <= len(ps) <= MAX_COMBO_KEYS or len(set(ps)) != len(ps):
        raise ValueError("combo must have 1 to 4 distinct keys")
    *ms, k = ps
    if any(m not in MODIFIERS for m in ms):
        raise ValueError("only ctrl, shift, alt and win may precede the final key")
    if k not in NAMED_KEYS:
        raise ValueError(f"unknown key {k!r}")
    return (*(MODIFIERS[m] for m in ms), NAMED_KEYS[k])


class ActionArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class NoArgs(ActionArgs):
    pass


class ProcessArgs(ActionArgs):
    process: str = Field(pattern=r"^[A-Za-z0-9 ._()-]{1,60}\.[eE][xX][eE]$")


class PathArgs(ActionArgs):
    path: str = Field(min_length=3, max_length=260)

    @field_validator("path")
    @classmethod
    def check_path(cls, v: str) -> str:
        wp = PureWindowsPath(v)
        if v.startswith(("\\\\", "//")) or wp.drive.startswith("\\\\"):
            raise ValueError("network paths are not allowed")
        p = Path(v)
        if not p.is_absolute():
            raise ValueError("path must be absolute")
        if not p.is_file():
            raise ValueError("path must point to an existing file")
        return v


class StoreAppArgs(ActionArgs):
    app_id: str = Field(pattern=APP_ID_RE)


class ComboArgs(ActionArgs):
    combo: str = Field(min_length=1, max_length=64)

    @field_validator("combo")
    @classmethod
    def check_combo(cls, v: str) -> str:
        parse_combo(v)
        return v


class UrlArgs(ActionArgs):
    url: str = Field(min_length=9, max_length=MAX_URL)

    @field_validator("url")
    @classmethod
    def check_url(cls, v: str) -> str:
        if any(c.isspace() or not c.isprintable() for c in v):
            raise ValueError("url must not contain whitespace or control characters")
        u = urlsplit(v)
        if u.scheme != "https" or not u.hostname:
            raise ValueError("only https urls are allowed")
        if u.username is not None or u.password is not None:
            raise ValueError("urls with credentials are not allowed")
        return v


class SceneArgs(ActionArgs):
    name: str = Field(min_length=1, max_length=256)


class ScriptArgs(ActionArgs):
    name: str = Field(pattern=SCRIPT_RE)


Handler = Callable[[Backend, ActionArgs, int | None], None]


@dataclass(frozen=True)
class ActionSpec:
    name: str
    kind: ActionKind
    args_model: type[ActionArgs]
    handler: Handler


@dataclass(frozen=True)
class BoundAction:
    spec: ActionSpec
    args: ActionArgs

    def run(self, be: Backend, v: int | None = None) -> None:
        self.spec.handler(be, self.args, v)


def key_handler(vk: int) -> Handler:
    def press_key(be: Backend, ar: ActionArgs, v: int | None) -> None:
        be.send_keys((vk,))

    return press_key


def set_volume(be: Backend, ar: ActionArgs, v: int | None) -> None:
    if v is None:
        raise ValueError("volume.set needs a slider value")
    be.set_master_volume(v)


def toggle_mic(be: Backend, ar: ActionArgs, v: int | None) -> None:
    be.toggle_mic_mute()


def toggle_app(be: Backend, ar: ActionArgs, v: int | None) -> None:
    if isinstance(ar, ProcessArgs):
        be.toggle_app_mute(ar.process)


def launch_app(be: Backend, ar: ActionArgs, v: int | None) -> None:
    if isinstance(ar, PathArgs):
        be.launch(ar.path)


def open_store_app(be: Backend, ar: ActionArgs, v: int | None) -> None:
    if isinstance(ar, StoreAppArgs):
        be.launch_store_app(ar.app_id)


def send_hotkey(be: Backend, ar: ActionArgs, v: int | None) -> None:
    if isinstance(ar, ComboArgs):
        be.send_keys(parse_combo(ar.combo))


def open_url(be: Backend, ar: ActionArgs, v: int | None) -> None:
    if isinstance(ar, UrlArgs):
        be.open_url(ar.url)


def obs_scene(be: Backend, ar: ActionArgs, v: int | None) -> None:
    if isinstance(ar, SceneArgs):
        be.obs_scene(ar.name)


def obs_record(be: Backend, ar: ActionArgs, v: int | None) -> None:
    be.obs_toggle_record()


def obs_stream(be: Backend, ar: ActionArgs, v: int | None) -> None:
    be.obs_toggle_stream()


def lock_system(be: Backend, ar: ActionArgs, v: int | None) -> None:
    be.lock()


def sleep_system(be: Backend, ar: ActionArgs, v: int | None) -> None:
    be.sleep()


def shutdown_system(be: Backend, ar: ActionArgs, v: int | None) -> None:
    be.shutdown()


def cancel_shutdown(be: Backend, ar: ActionArgs, v: int | None) -> None:
    be.cancel_shutdown()


def toggle_bluetooth(be: Backend, ar: ActionArgs, v: int | None) -> None:
    be.toggle_radio("bluetooth")


def toggle_wifi(be: Backend, ar: ActionArgs, v: int | None) -> None:
    be.toggle_radio("wifi")


def run_script(be: Backend, ar: ActionArgs, v: int | None) -> None:
    if isinstance(ar, ScriptArgs):
        be.run_script(ar.name)


def build_registry() -> Mapping[str, ActionSpec]:
    ss = [
        ActionSpec("media.play_pause", "button", NoArgs, key_handler(VK_MEDIA_PLAY_PAUSE)),
        ActionSpec("media.next", "button", NoArgs, key_handler(VK_MEDIA_NEXT)),
        ActionSpec("media.prev", "button", NoArgs, key_handler(VK_MEDIA_PREV)),
        ActionSpec("volume.up", "button", NoArgs, key_handler(VK_VOLUME_UP)),
        ActionSpec("volume.down", "button", NoArgs, key_handler(VK_VOLUME_DOWN)),
        ActionSpec("volume.mute", "button", NoArgs, key_handler(VK_VOLUME_MUTE)),
        ActionSpec("volume.set", "slider", NoArgs, set_volume),
        ActionSpec("mic.toggle", "button", NoArgs, toggle_mic),
        ActionSpec("app.mute_toggle", "button", ProcessArgs, toggle_app),
        ActionSpec("app.launch", "button", PathArgs, launch_app),
        ActionSpec("app.open_store", "button", StoreAppArgs, open_store_app),
        ActionSpec("keys.hotkey", "button", ComboArgs, send_hotkey),
        ActionSpec("url.open", "button", UrlArgs, open_url),
        ActionSpec("obs.scene", "button", SceneArgs, obs_scene),
        ActionSpec("obs.record_toggle", "button", NoArgs, obs_record),
        ActionSpec("obs.stream_toggle", "button", NoArgs, obs_stream),
        ActionSpec("system.lock", "button", NoArgs, lock_system),
        ActionSpec("system.sleep", "button", NoArgs, sleep_system),
        ActionSpec("system.shutdown", "button", NoArgs, shutdown_system),
        ActionSpec("system.shutdown_cancel", "button", NoArgs, cancel_shutdown),
        ActionSpec("bluetooth.toggle", "button", NoArgs, toggle_bluetooth),
        ActionSpec("wifi.toggle", "button", NoArgs, toggle_wifi),
        ActionSpec("script.run", "button", ScriptArgs, run_script),
    ]
    return MappingProxyType({s.name: s for s in ss})


REGISTRY = build_registry()


class UnknownActionError(ValueError):
    pass


def bind_action(nm: str, ar: Mapping[str, object]) -> BoundAction:
    sp = REGISTRY.get(nm)
    if sp is None:
        raise UnknownActionError(f"unknown action {nm!r}")
    return BoundAction(sp, sp.args_model.model_validate(dict(ar), strict=True))
