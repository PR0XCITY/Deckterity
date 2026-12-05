import pytest

from deckterity.store_apps import EXPLORER, is_app_id, store_app_command


def test_store_app_command() -> None:
    aid = "OpenAI.ChatGPT-Desktop_2p2nqsd0c76g0!ChatGPT"
    assert is_app_id(aid)
    assert store_app_command(aid) == [EXPLORER, "shell:AppsFolder\\" + aid]


@pytest.mark.parametrize("aid", ["", "notepad.exe", "a_b!c", "X_pzs8sxrjxfjjc!A & calc"])
def test_store_app_command_refuses_other_text(aid: str) -> None:
    assert not is_app_id(aid)
    with pytest.raises(ValueError, match="store app id"):
        store_app_command(aid)
