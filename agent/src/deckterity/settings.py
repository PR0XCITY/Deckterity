import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

LogLevel = Literal["debug", "info", "warning", "error"]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    home: Path
    bind: str = Field(default="0.0.0.0", min_length=1, max_length=64)  # noqa: S104
    port: int = Field(default=47821, ge=1, le=65535)
    pair_port: int = Field(default=47822, ge=1, le=65535)
    obs_ws_url: str = Field(default="ws://127.0.0.1:4455", max_length=256)
    obs_ws_password: SecretStr = SecretStr("")
    log_level: LogLevel = "info"


ENV_KEYS = {
    "DECKTERITY_HOME": "home",
    "DECKTERITY_BIND": "bind",
    "DECKTERITY_PORT": "port",
    "DECKTERITY_PAIR_PORT": "pair_port",
    "OBS_WS_URL": "obs_ws_url",
    "OBS_WS_PASSWORD": "obs_ws_password",
    "DECKTERITY_LOG_LEVEL": "log_level",
}


def default_home(ev: Mapping[str, str]) -> Path:
    ad = ev.get("APPDATA")
    if ad:
        return Path(ad) / "Deckterity"
    return Path.home() / ".deckterity"


def load_settings(ev: Mapping[str, str] | None = None) -> Settings:
    e = os.environ if ev is None else ev
    vs: dict[str, object] = {ENV_KEYS[k]: v for k, v in e.items() if k in ENV_KEYS and v != ""}
    vs.setdefault("home", default_home(e))
    if isinstance(vs.get("log_level"), str):
        vs["log_level"] = str(vs["log_level"]).lower()
    return Settings.model_validate(vs)
