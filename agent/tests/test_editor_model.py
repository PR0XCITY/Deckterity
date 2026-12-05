from pathlib import Path

import pytest

from deckterity.config import load_deck, parse_deck
from deckterity.editor.catalog import CHOICES_BY_KEY
from deckterity.editor.model import (
    MAX_GRID,
    MAX_PAGES,
    SLIDER_HEIGHT,
    DeckDraft,
    DraftError,
    ItemEdit,
    PageDraft,
    save_draft,
)

PLAY = CHOICES_BY_KEY["media.play_pause"]
SLIDER = CHOICES_BY_KEY["volume.set"]
SCRIPT = CHOICES_BY_KEY["script.run"]
CPU = CHOICES_BY_KEY["show.cpu"]


def fresh() -> DeckDraft:
    return DeckDraft([PageDraft("main", "Main")])


def plain(lb: str = "") -> ItemEdit:
    return ItemEdit(lb, {})


def test_add_item_places_in_first_free_cell() -> None:
    dr = fresh()
    a = dr.add_item("main", PLAY, plain())
    b = dr.add_item("main", PLAY, plain("Pause 2"), (2, 3))
    c = dr.add_item("main", PLAY, plain(), (2, 3))
    assert (a.row, a.col, a.label, a.icon) == (0, 0, "Play / pause", "play_pause")
    assert (b.row, b.col, b.id) == (2, 3, "pause_2")
    assert (c.row, c.col) == (0, 1)
    assert a.id != c.id


def test_sliders_get_tall_cells_and_fall_back() -> None:
    dr = fresh()
    s = dr.add_item("main", SLIDER, plain())
    assert (s.w, s.h, s.state) == (1, SLIDER_HEIGHT, "audio.master")
    with pytest.raises(DraftError, match="outside"):
        dr.resize_page("main", 4, 1)
    dr.remove_item("main", s.id)
    dr.resize_page("main", 1, 1)
    t = dr.add_item("main", SLIDER, plain())
    assert (t.w, t.h) == (1, 1)
    with pytest.raises(DraftError, match="full"):
        dr.add_item("main", PLAY, plain())


def test_unique_ids_are_slugs() -> None:
    dr = fresh()
    assert dr.unique_id("Open Steam!", set()) == "open_steam"
    assert dr.unique_id("9 lives", set()) == "i_9_lives"
    assert dr.unique_id("***", set()) == "item"
    assert dr.unique_id("a", {"a", "a_2"}) == "a_3"


def test_icon_override_and_update() -> None:
    dr = fresh()
    it = dr.add_item("main", SCRIPT, ItemEdit("Backup", {"name": " backup.ps1 "}, "folder"))
    assert (it.icon, it.args) == ("folder", {"name": "backup.ps1"})
    up = dr.update_item("main", it.id, PLAY, plain())
    assert (up.action, up.args, up.icon, up.label) == (
        "media.play_pause",
        {},
        "play_pause",
        "Play / pause",
    )


def test_move_checks_bounds_and_overlap() -> None:
    dr = fresh()
    a = dr.add_item("main", PLAY, plain())
    b = dr.add_item("main", PLAY, plain())
    dr.move_item("main", a.id, (1, 1), (2, 2))
    assert a.cells() == {(1, 1), (1, 2), (2, 1), (2, 2)}
    with pytest.raises(DraftError, match="taken"):
        dr.move_item("main", b.id, (2, 2))
    with pytest.raises(DraftError, match="taken"):
        dr.move_item("main", b.id, (0, 3), (2, 1))
    dr.move_item("main", a.id, (1, 2))
    assert (a.row, a.col, a.w, a.h) == (1, 2, 2, 2)


def test_page_limits() -> None:
    dr = fresh()
    with pytest.raises(DraftError, match="at least one"):
        dr.remove_page("main")
    for n in range(MAX_PAGES - 1):
        dr.add_page(f"Page {n}")
    with pytest.raises(DraftError, match="at most"):
        dr.add_page("One more")
    dr.remove_page("page_0")
    with pytest.raises(DraftError, match="no page"):
        dr.page("page_0")
    with pytest.raises(DraftError, match="cells each way"):
        dr.resize_page("main", MAX_GRID + 1, 2)
    dr.add_item("main", PLAY, plain(), (2, 3))
    with pytest.raises(DraftError, match="outside"):
        dr.resize_page("main", 3, 3)
    with pytest.raises(DraftError, match="no item"):
        dr.item("main", "ghost")


def test_toml_round_trip_through_the_real_parser() -> None:
    dr = fresh()
    dr.add_item("main", SLIDER, plain("Vol"))
    dr.add_item("main", CPU, plain())
    dr.add_item("main", SCRIPT, ItemEdit("Sync", {"name": "sync.bat"}))
    dk = parse_deck(dr.to_toml_text())
    again = DeckDraft.from_config(dk.config)
    assert again.to_toml_text() == dr.to_toml_text()
    assert dr.validate() == []


def test_save_draft_is_atomic_and_refuses_invalid(tmp_path: Path) -> None:
    pt = tmp_path / "deck.toml"
    dr = fresh()
    dr.add_item("main", PLAY, plain())
    assert save_draft(dr, pt) == []
    assert load_deck(pt).config.page[0].item[0].action == "media.play_pause"
    before = pt.read_text(encoding="utf-8")
    dr.add_item("main", SCRIPT, ItemEdit("Bad", {"name": "../x.ps1"}))
    es = save_draft(dr, pt)
    assert es
    assert pt.read_text(encoding="utf-8") == before
    assert [p.name for p in tmp_path.iterdir()] == ["deck.toml"]


def test_move_page_reorders_and_stops_at_the_ends() -> None:
    dr = fresh()
    dr.add_page("Two")
    dr.add_page("Three")
    assert dr.move_page("three", -2) == 0
    assert [p.id for p in dr.pages] == ["three", "main", "two"]
    assert dr.move_page("main", 1) == 2
    assert [p.id for p in dr.pages] == ["three", "two", "main"]
    with pytest.raises(DraftError, match="at that end"):
        dr.move_page("main", 1)
    with pytest.raises(DraftError, match="at that end"):
        dr.move_page("three", -1)
    assert parse_deck(dr.to_toml_text()).config.page[0].id == "three"


def test_dropping_on_another_item_swaps_them() -> None:
    dr = fresh()
    a = dr.add_item("main", PLAY, plain("A"))
    b = dr.add_item("main", PLAY, plain("B"), (2, 3))
    dr.swap_items("main", a.id, b.id)
    assert ((a.row, a.col), (b.row, b.col)) == ((2, 3), (0, 0))
    dr.swap_items("main", a.id, a.id)
    assert (a.row, a.col) == (2, 3)
    assert dr.validate() == []


def test_swap_moves_a_tall_slider_into_a_free_column() -> None:
    dr = fresh()
    s = dr.add_item("main", SLIDER, plain("Vol"))
    b = dr.add_item("main", PLAY, plain("B"), (0, 2))
    dr.swap_items("main", s.id, b.id)
    assert ((s.row, s.col, s.h), (b.row, b.col)) == ((0, 2, 2), (0, 0))


def test_swap_refuses_when_sizes_collide() -> None:
    dr = fresh()
    s = dr.add_item("main", SLIDER, plain("Vol"))
    b = dr.add_item("main", PLAY, plain("B"), (2, 0))
    with pytest.raises(DraftError, match="cannot swap"):
        dr.swap_items("main", s.id, b.id)
    c = dr.add_item("main", PLAY, plain("C"), (1, 1))
    with pytest.raises(DraftError, match="cannot swap"):
        dr.swap_items("main", s.id, dr.add_item("main", PLAY, plain("D"), (0, 1)).id)
    assert (s.row, s.col, b.row, b.col, c.row, c.col) == (0, 0, 2, 0, 1, 1)
