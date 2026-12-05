import re

from deckterity.actions.registry import REGISTRY
from deckterity.editor.catalog import ARG_FIELDS, CHOICES, CHOICES_BY_KEY, ICONS, choice_for
from deckterity.state.hub import STATE_TYPES


def test_every_choice_maps_to_a_real_action_and_state() -> None:
    for c in CHOICES:
        assert c.action is None or REGISTRY[c.action].kind == c.kind
        assert c.state is None or c.state in STATE_TYPES
        assert c.icon in ICONS
        assert c.arg is None or c.arg in ARG_FIELDS
    assert len(CHOICES_BY_KEY) == len(CHOICES)


def test_icons_match_the_config_pattern() -> None:
    assert all(re.fullmatch(r"[a-z_]{1,32}", i) for i in ICONS)
    assert len(set(ICONS)) == len(ICONS)


def test_choice_for_finds_actions_and_tiles() -> None:
    pp = choice_for("media.play_pause", None)
    assert pp is not None
    assert pp.key == "media.play_pause"
    tl = choice_for(None, "sys.cpu")
    assert tl is not None
    assert tl.kind == "tile"
    assert choice_for("nope", None) is None
