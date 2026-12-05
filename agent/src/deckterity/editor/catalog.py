from dataclasses import dataclass
from typing import Literal

ArgKind = Literal["path", "app_id", "combo", "url", "scene", "process", "script"]
ItemKind = Literal["button", "slider", "tile"]


@dataclass(frozen=True)
class InstalledApps:
    exe: dict[str, str]
    store: dict[str, str]


@dataclass(frozen=True)
class Choice:
    key: str
    title: str
    group: str
    kind: ItemKind
    icon: str
    action: str | None = None
    state: str | None = None
    arg: ArgKind | None = None


CHOICES: tuple[Choice, ...] = (
    Choice("media.play_pause", "Play / pause", "Media", "button", "play_pause", "media.play_pause"),
    Choice("media.next", "Next track", "Media", "button", "next", "media.next"),
    Choice("media.prev", "Previous track", "Media", "button", "prev", "media.prev"),
    Choice(
        "volume.set", "Volume slider", "Audio", "slider", "volume", "volume.set", "audio.master"
    ),
    Choice("volume.up", "Volume up", "Audio", "button", "volume_up", "volume.up"),
    Choice("volume.down", "Volume down", "Audio", "button", "volume_down", "volume.down"),
    Choice("volume.mute", "Mute speakers", "Audio", "button", "volume_off", "volume.mute"),
    Choice("mic.toggle", "Mute mic", "Audio", "button", "mic", "mic.toggle", "audio.mic_muted"),
    Choice(
        "app.mute_toggle",
        "Mute an app",
        "Audio",
        "button",
        "volume_off",
        "app.mute_toggle",
        arg="process",
    ),
    Choice("app.launch", "Open an app", "Apps", "button", "app", "app.launch", arg="path"),
    Choice(
        "app.open_store",
        "Open a Store app",
        "Apps",
        "button",
        "app",
        "app.open_store",
        arg="app_id",
    ),
    Choice("script.run", "Run a script", "Apps", "button", "script", "script.run", arg="script"),
    Choice("url.open", "Open a website", "Apps", "button", "link", "url.open", arg="url"),
    Choice(
        "keys.hotkey", "Keyboard shortcut", "Apps", "button", "keyboard", "keys.hotkey", arg="combo"
    ),
    Choice(
        "bluetooth.toggle",
        "Bluetooth on / off",
        "System",
        "button",
        "bluetooth",
        "bluetooth.toggle",
        "radio.bluetooth",
    ),
    Choice(
        "wifi.toggle", "Wi-Fi on / off", "System", "button", "wifi", "wifi.toggle", "radio.wifi"
    ),
    Choice("system.lock", "Lock PC", "System", "button", "lock", "system.lock"),
    Choice("system.sleep", "Sleep", "System", "button", "sleep", "system.sleep"),
    Choice("system.shutdown", "Shut down (30 s)", "System", "button", "power", "system.shutdown"),
    Choice(
        "system.shutdown_cancel",
        "Cancel shutdown",
        "System",
        "button",
        "cancel",
        "system.shutdown_cancel",
    ),
    Choice("obs.scene", "OBS scene", "OBS", "button", "scene", "obs.scene", arg="scene"),
    Choice(
        "obs.record_toggle",
        "OBS record",
        "OBS",
        "button",
        "record",
        "obs.record_toggle",
        "obs.recording",
    ),
    Choice(
        "obs.stream_toggle",
        "OBS stream",
        "OBS",
        "button",
        "stream",
        "obs.stream_toggle",
        "obs.streaming",
    ),
    Choice("show.media", "Now playing", "Display", "tile", "music", state="media.now"),
    Choice("show.cpu", "CPU usage", "Display", "tile", "cpu", state="sys.cpu"),
    Choice("show.ram", "Memory usage", "Display", "tile", "memory", state="sys.ram"),
    Choice("show.volume", "Volume level", "Display", "tile", "volume", state="audio.master"),
    Choice("show.scene", "OBS scene name", "Display", "tile", "scene", state="obs.scene"),
)

CHOICES_BY_KEY = {c.key: c for c in CHOICES}

ICONS: tuple[str, ...] = (
    "play_pause",
    "next",
    "prev",
    "volume",
    "volume_up",
    "volume_down",
    "volume_off",
    "mic",
    "app",
    "script",
    "link",
    "keyboard",
    "bluetooth",
    "wifi",
    "lock",
    "scene",
    "record",
    "stream",
    "music",
    "cpu",
    "memory",
    "terminal",
    "folder",
    "game",
    "chat",
    "star",
    "power",
    "sleep",
    "cancel",
    "settings",
    "camera",
    "code",
)

ARG_FIELDS: dict[ArgKind, str] = {
    "path": "path",
    "app_id": "app_id",
    "combo": "combo",
    "url": "url",
    "scene": "name",
    "process": "process",
    "script": "name",
}


def choice_for(action: str | None, state: str | None) -> Choice | None:
    if action is not None:
        return CHOICES_BY_KEY.get(action)
    for c in CHOICES:
        if c.kind == "tile" and c.state == state:
            return c
    return None
