import json
import tomllib
from pathlib import Path

import pytest

from deckterity.config import (
    MAX_CONFIG_BYTES,
    ConfigError,
    ensure_deck_file,
    example_path,
    load_deck,
    parse_deck,
)

PAGE = '[[page]]\nid = "main"\ntitle = "Main"\ncols = 4\nrows = 3\n'


def item(**kw: object) -> str:
    base: dict[str, object] = {
        "id": "a",
        "kind": "button",
        "label": "A",
        "action": "media.next",
        "row": 0,
        "col": 0,
    }
    base.update(kw)
    lines = ["[[page.item]]"]
    for k, v in base.items():
        if v is None:
            continue
        if isinstance(v, dict):
            lines.append(
                f"args = {{ {', '.join(f'{a} = {json.dumps(b)}' for a, b in v.items())} }}"
            )
        else:
            lines.append(f"{k} = {json.dumps(v)}")
    return "\n".join(lines) + "\n"


def deck(*its: str, pg: str = PAGE) -> str:
    return pg + "\n".join(its)


def errors_of(tx: str) -> str:
    with pytest.raises(ConfigError) as e:
        parse_deck(tx)
    return "\n".join(e.value.errors)


def test_example_has_exactly_three_items() -> None:
    dk = load_deck(example_path())
    its = dk.config.page[0].item
    assert [(i.id, i.kind, i.action) for i in its] == [
        ("pp", "button", "media.play_pause"),
        ("mic", "button", "mic.toggle"),
        ("vol", "slider", "volume.set"),
    ]
    tx = json.dumps(dk.public())
    assert "action" not in tx
    assert "args" not in tx
    assert dk.public()["pages"][0]["items"][2] == {
        "id": "vol",
        "kind": "slider",
        "label": "Volume",
        "icon": None,
        "state": "audio.master",
        "row": 0,
        "col": 3,
        "w": 1,
        "h": 3,
    }


def test_example_parses_as_plain_toml() -> None:
    rw = tomllib.loads(example_path().read_text(encoding="utf-8"))
    assert len(rw["page"]) == 1


def test_minimal_valid_deck_defaults() -> None:
    dk = parse_deck(deck(item()))
    i = dk.config.page[0].item[0]
    assert (i.w, i.h, i.icon, i.state) == (1, 1, None, None)
    fd = dk.find("a")
    assert fd is not None
    assert fd[1] is not None
    assert fd[1].spec.name == "media.next"
    assert dk.find("zzz") is None


@pytest.mark.parametrize(
    ("tx", "msg"),
    [
        ("[[page]\n", "invalid TOML"),
        ('title = "x"\n' + deck(item()), "Extra inputs are not permitted"),
        (deck(item(colour="red")), "Extra inputs are not permitted"),
        (deck(item(id="Bad")), "String should match pattern"),
        (deck(item(id="a" * 33)), "String should match pattern"),
        (deck(item(), pg=PAGE.replace('"main"', '"Main Page"')), "String should match pattern"),
        (deck(item(icon="Play")), "String should match pattern"),
        (deck(item(icon="x" * 33)), "String should match pattern"),
        (deck(item(label="")), "at least 1 character"),
        (deck(item(kind="knob")), "Input should be 'button', 'slider' or 'tile'"),
        (deck(item(row="0")), "Input should be a valid integer"),
        (deck(item(row=-1)), "greater than or equal to 0"),
        (deck(item(w=0)), "greater than or equal to 1"),
        (deck(item(), pg=PAGE.replace("cols = 4", "cols = 0")), "greater than or equal to 1"),
        (deck(item(), pg=PAGE.replace("cols = 4", "cols = 9")), "less than or equal to 8"),
        (deck(item(), pg=PAGE.replace("rows = 3", "rows = 9")), "less than or equal to 8"),
        ("", "Field required"),
    ],
)
def test_schema_rules(tx: str, msg: str) -> None:
    assert msg in errors_of(tx)


def test_max_eight_pages() -> None:
    pgs = "".join(PAGE.replace('"main"', f'"p{n}"') + item(id=f"i{n}") for n in range(9))
    assert "at most 8 items" in errors_of(pgs)
    ok = "".join(PAGE.replace('"main"', f'"p{n}"') + item(id=f"i{n}") for n in range(8))
    assert len(parse_deck(ok).config.page) == 8


def test_max_48_items_per_page() -> None:
    pg = '[[page]]\nid = "big"\ntitle = "Big"\ncols = 8\nrows = 8\n'
    its = [item(id=f"i{n}", row=n // 8, col=n % 8) for n in range(49)]
    assert "at most 48 items" in errors_of(deck(*its, pg=pg))
    assert len(parse_deck(deck(*its[:48], pg=pg)).config.page[0].item) == 48


def test_unique_item_ids_across_pages() -> None:
    tx = deck(item()) + PAGE.replace('"main"', '"two"') + item(id="a")
    assert "page two item a: duplicate item id" in errors_of(tx)


def test_unique_page_ids() -> None:
    tx = deck(item()) + PAGE + item(id="b")
    assert "page main: duplicate page id" in errors_of(tx)


@pytest.mark.parametrize(
    "it",
    [
        {"row": 3},
        {"col": 4},
        {"row": 2, "h": 2},
        {"col": 3, "w": 2},
    ],
)
def test_items_inside_grid(it: dict[str, int]) -> None:
    assert "outside the 4x3 grid" in errors_of(deck(item(**it)))


def test_items_may_not_overlap() -> None:
    tx = deck(item(id="a", w=2, h=2), item(id="b", row=1, col=1))
    assert "page main item b: overlaps item a" in errors_of(tx)
    assert parse_deck(deck(item(id="a", w=2), item(id="b", col=2, w=2)))


@pytest.mark.parametrize(
    ("it", "msg"),
    [
        ({"action": "shell.run"}, "unknown action 'shell.run'"),
        ({"action": None}, "button items need an action"),
        ({"kind": "slider", "action": None}, "slider items need an action"),
        ({"kind": "slider", "action": "media.next"}, "is a button action, not a slider"),
        ({"action": "volume.set"}, "is a slider action, not a button"),
        ({"kind": "tile", "state": "sys.cpu"}, "tile items cannot have an action"),
        ({"kind": "tile", "action": None}, "tile items need a state key"),
        ({"args": {"x": 1}}, "Extra inputs are not permitted"),
        ({"action": "app.mute_toggle"}, "args.process: Field required"),
        ({"action": "obs.scene", "args": {"name": 5}}, "Input should be a valid string"),
        ({"state": "cpu.temp"}, "unknown state key 'cpu.temp'"),
        ({"state": "sys.cpu"}, "state 'sys.cpu' cannot drive a button"),
        (
            {"kind": "slider", "action": "volume.set", "state": "audio.mic_muted"},
            "cannot drive a slider",
        ),
    ],
)
def test_action_kind_args_and_state_rules(it: dict[str, object], msg: str) -> None:
    assert msg in errors_of(deck(item(**it)))


def test_tile_with_state_is_valid() -> None:
    dk = parse_deck(deck(item(kind="tile", action=None, state="media.now")))
    assert dk.bindings == {}
    assert dk.find("a") == (dk.config.page[0].item[0], None)


@pytest.mark.parametrize(
    "ar",
    [
        {"url": "http://example.com"},
        {"url": "ftp://example.com"},
        {"url": "https://"},
        {"url": "https://user:pw@example.com"},
        {"url": "https://exa mple.com"},
        {"url": "https://example.com/\u0007"},
        {"url": "javascript:alert(1)"},
    ],
)
def test_url_open_https_only(ar: dict[str, str]) -> None:
    assert "args.url" in errors_of(deck(item(action="url.open", args=ar)))


def test_url_open_accepts_https() -> None:
    assert parse_deck(deck(item(action="url.open", args={"url": "https://example.com/a?b=c"})))


def test_app_launch_path_checked_at_load(tmp_path: Path) -> None:
    ex = tmp_path / "tool.exe"
    ex.write_bytes(b"")
    ok = parse_deck(deck(item(action="app.launch", args={"path": str(ex)})))
    assert ok.bindings["a"].spec.name == "app.launch"

    for p, msg in [
        ("tool.exe", "must be absolute"),
        (str(tmp_path / "missing.exe"), "existing file"),
        (str(tmp_path), "existing file"),
        ("\\\\server\\share\\tool.exe", "network paths"),
        ("//server/share/tool.exe", "network paths"),
    ]:
        assert msg in errors_of(deck(item(action="app.launch", args={"path": p})))


@pytest.mark.parametrize(
    ("cb", "ok"),
    [
        ("ctrl+shift+m", True),
        ("F13", True),
        ("win+left", True),
        ("ctrl+alt+shift+delete", True),
        ("ctrl+alt+shift+win+x", False),
        ("ctrl+ctrl+m", False),
        ("ctrl+shift", False),
        ("m+ctrl", False),
        ("ctrl+hyper", False),
        ("", False),
    ],
)
def test_hotkey_combo_parsed_at_load(cb: str, ok: bool) -> None:
    tx = deck(item(action="keys.hotkey", args={"combo": cb}))
    if ok:
        assert parse_deck(tx)
    else:
        assert "args.combo" in errors_of(tx)


@pytest.mark.parametrize(
    ("pr", "ok"),
    [("Spotify.exe", True), ("chrome.EXE", True), ("../evil.exe", False), ("x.dll", False)],
)
def test_app_mute_process_name(pr: str, ok: bool) -> None:
    tx = deck(item(action="app.mute_toggle", args={"process": pr}))
    if ok:
        assert parse_deck(tx)
    else:
        assert "args.process" in errors_of(tx)


def test_all_errors_are_reported_together() -> None:
    tx = deck(item(id="a", action="nope"), item(id="a", col=1, state="x.y"))
    es = errors_of(tx)
    assert "unknown action 'nope'" in es
    assert "duplicate item id" in es
    assert "unknown state key 'x.y'" in es


def test_load_deck_file_errors(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="cannot read"):
        load_deck(tmp_path / "missing.toml")

    big = tmp_path / "big.toml"
    big.write_bytes(b"#" * (MAX_CONFIG_BYTES + 1))
    with pytest.raises(ConfigError, match="larger than"):
        load_deck(big)

    bad = tmp_path / "bad.toml"
    bad.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(ConfigError, match="UTF-8"):
        load_deck(bad)


def test_ensure_deck_file_copies_example_once(tmp_path: Path) -> None:
    p = ensure_deck_file(tmp_path / "home")
    assert p.read_bytes() == example_path().read_bytes()
    p.write_text(PAGE + item(), encoding="utf-8")
    assert ensure_deck_file(tmp_path / "home").read_text(encoding="utf-8").startswith("[[page]]")
    assert "media.next" in p.read_text(encoding="utf-8")


def test_radio_buttons_and_script_items_are_valid() -> None:
    dk = parse_deck(
        deck(
            item(id="bt", action="bluetooth.toggle", state="radio.bluetooth"),
            item(id="wf", action="wifi.toggle", state="radio.wifi", col=1),
            item(id="sc", action="script.run", args={"name": "deploy.bat"}, col=2),
        )
    )
    assert set(dk.bindings) == {"bt", "wf", "sc"}


@pytest.mark.parametrize("nm", ["../deploy.bat", "deploy.exe", "deploy"])
def test_script_run_name_checked_at_load(nm: str) -> None:
    assert "args.name" in errors_of(deck(item(action="script.run", args={"name": nm})))
