from pathlib import Path

import pytest
from pydantic import ValidationError

from deckterity.settings import load_settings


def test_defaults_use_appdata() -> None:
    s = load_settings({"APPDATA": "C:/Users/x/AppData/Roaming"})
    assert s.home == Path("C:/Users/x/AppData/Roaming") / "Deckterity"
    assert s.bind == "0.0.0.0"
    assert s.port == 47821
    assert s.pair_port == 47822
    assert s.obs_ws_url == "ws://127.0.0.1:4455"
    assert s.obs_ws_password.get_secret_value() == ""
    assert s.log_level == "info"


def test_home_fallback_without_appdata() -> None:
    assert load_settings({}).home == Path.home() / ".deckterity"


def test_env_overrides(tmp_path: Path) -> None:
    s = load_settings(
        {
            "DECKTERITY_HOME": str(tmp_path),
            "DECKTERITY_BIND": "127.0.0.1",
            "DECKTERITY_PORT": "5000",
            "DECKTERITY_PAIR_PORT": "5001",
            "OBS_WS_URL": "ws://10.0.0.2:4455",
            "OBS_WS_PASSWORD": "hunter2",
            "DECKTERITY_LOG_LEVEL": "DEBUG",
            "UNRELATED": "x",
        }
    )
    assert s.home == tmp_path
    assert s.bind == "127.0.0.1"
    assert (s.port, s.pair_port) == (5000, 5001)
    assert s.log_level == "debug"
    assert s.obs_ws_password.get_secret_value() == "hunter2"
    assert "hunter2" not in repr(s)


def test_empty_values_fall_back_to_defaults() -> None:
    s = load_settings({"DECKTERITY_PORT": "", "APPDATA": "C:/a"})
    assert s.port == 47821


@pytest.mark.parametrize(
    "ev",
    [
        {"DECKTERITY_PORT": "0"},
        {"DECKTERITY_PORT": "70000"},
        {"DECKTERITY_PAIR_PORT": "abc"},
        {"DECKTERITY_LOG_LEVEL": "loud"},
    ],
)
def test_invalid_values_rejected(ev: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        load_settings({"APPDATA": "C:/a", **ev})
