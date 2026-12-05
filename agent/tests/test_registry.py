from pathlib import Path

import pytest
from pydantic import ValidationError

from deckterity.actions.fake import BackendCall, FakeActionError, FakeBackend
from deckterity.actions.registry import (
    REGISTRY,
    UnknownActionError,
    bind_action,
    parse_combo,
)


def run(nm: str, ar: dict[str, object] | None = None, v: int | None = None) -> list[BackendCall]:
    be = FakeBackend()
    bind_action(nm, ar or {}).run(be, v)
    return be.calls


def test_registry_covers_the_spec_table() -> None:
    assert {n: s.kind for n, s in REGISTRY.items()} == {
        "media.play_pause": "button",
        "media.next": "button",
        "media.prev": "button",
        "volume.up": "button",
        "volume.down": "button",
        "volume.mute": "button",
        "volume.set": "slider",
        "mic.toggle": "button",
        "app.mute_toggle": "button",
        "app.launch": "button",
        "app.open_store": "button",
        "keys.hotkey": "button",
        "url.open": "button",
        "obs.scene": "button",
        "obs.record_toggle": "button",
        "obs.stream_toggle": "button",
        "system.lock": "button",
        "system.sleep": "button",
        "system.shutdown": "button",
        "system.shutdown_cancel": "button",
        "bluetooth.toggle": "button",
        "wifi.toggle": "button",
        "script.run": "button",
    }


@pytest.mark.parametrize(
    ("nm", "vk"),
    [
        ("media.play_pause", 0xB3),
        ("media.next", 0xB0),
        ("media.prev", 0xB1),
        ("volume.up", 0xAF),
        ("volume.down", 0xAE),
        ("volume.mute", 0xAD),
    ],
)
def test_key_actions(nm: str, vk: int) -> None:
    assert run(nm) == [BackendCall("send_keys", ((vk,),))]


def test_simple_actions() -> None:
    assert run("volume.set", v=37) == [BackendCall("set_master_volume", (37,))]
    assert run("mic.toggle") == [BackendCall("toggle_mic_mute")]
    assert run("system.lock") == [BackendCall("lock")]
    assert run("obs.record_toggle") == [BackendCall("obs_toggle_record")]
    assert run("obs.stream_toggle") == [BackendCall("obs_toggle_stream")]


def test_actions_with_args(tmp_path: Path) -> None:
    ex = tmp_path / "app.exe"
    ex.write_bytes(b"")
    assert run("app.mute_toggle", {"process": "spotify.exe"}) == [
        BackendCall("toggle_app_mute", ("spotify.exe",))
    ]
    assert run("app.launch", {"path": str(ex)}) == [BackendCall("launch", (str(ex),))]
    assert run("keys.hotkey", {"combo": "ctrl+shift+m"}) == [
        BackendCall("send_keys", ((0x11, 0x10, 0x4D),))
    ]
    assert run("url.open", {"url": "https://example.com"}) == [
        BackendCall("open_url", ("https://example.com",))
    ]
    assert run("obs.scene", {"name": "Gaming"}) == [BackendCall("obs_scene", ("Gaming",))]


def test_volume_set_requires_value() -> None:
    with pytest.raises(ValueError, match="slider value"):
        run("volume.set")


def test_unknown_action() -> None:
    with pytest.raises(UnknownActionError):
        bind_action("shell.exec", {})


def test_args_are_strict() -> None:
    with pytest.raises(ValidationError):
        bind_action("media.next", {"extra": 1})
    with pytest.raises(ValidationError):
        bind_action("obs.scene", {"name": 1})


def test_backend_failures_propagate() -> None:
    be = FakeBackend(frozenset({"lock"}))
    with pytest.raises(FakeActionError):
        bind_action("system.lock", {}).run(be)
    assert be.calls == []


@pytest.mark.parametrize(
    ("cb", "vk"),
    [
        ("a", (0x41,)),
        ("Z", (0x5A,)),
        ("0", (0x30,)),
        ("f1", (0x70,)),
        ("f24", (0x87,)),
        ("ctrl+alt+delete", (0x11, 0x12, 0x2E)),
        (" win+space ", (0x5B, 0x20)),
    ],
)
def test_parse_combo(cb: str, vk: tuple[int, ...]) -> None:
    assert parse_combo(cb) == vk


def test_radio_and_script_actions() -> None:
    assert run("bluetooth.toggle") == [BackendCall("toggle_radio", ("bluetooth",))]
    assert run("wifi.toggle") == [BackendCall("toggle_radio", ("wifi",))]
    assert run("script.run", {"name": "Backup now.ps1"}) == [
        BackendCall("run_script", ("Backup now.ps1",))
    ]


@pytest.mark.parametrize(
    "nm",
    [r"..\evil.ps1", "a/b.bat", "x.exe", "run.ps1 ", ".ps1", "a" * 61 + ".cmd", "c:x.bat"],
)
def test_script_names_are_bounded(nm: str) -> None:
    with pytest.raises(ValidationError):
        bind_action("script.run", {"name": nm})


def test_store_app_action() -> None:
    aid = "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"
    assert run("app.open_store", {"app_id": aid}) == [BackendCall("launch_store_app", (aid,))]


@pytest.mark.parametrize(
    "aid",
    [
        "Spotify",
        "SpotifyAB.SpotifyMusic_zpdnekdrzrea0",
        "a_pzs8sxrjxfjjc!x",
        "x y_pzs8sxrjxfjjc!A",
        "C:_pzs8sxrjxfjjc!A",
    ],
)
def test_store_app_ids_are_bounded(aid: str) -> None:
    with pytest.raises(ValidationError):
        bind_action("app.open_store", {"app_id": aid})


def test_power_actions() -> None:
    assert run("system.sleep") == [BackendCall("sleep")]
    assert run("system.shutdown") == [BackendCall("shutdown")]
    assert run("system.shutdown_cancel") == [BackendCall("cancel_shutdown")]
