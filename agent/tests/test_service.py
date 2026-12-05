import asyncio
from pathlib import Path

from deckterity.actions.fake import FakeBackend
from deckterity.cli import Runtime
from deckterity.service import AgentService
from deckterity.settings import Settings, load_settings
from tests.test_cli import env_for, free_port


def fake_runtime(se: Settings) -> Runtime:
    return Runtime(FakeBackend(), [], advertise=False)


def started(home: Path) -> AgentService:
    ev = {**env_for(home), "DECKTERITY_PORT": str(free_port())}
    sv = AgentService(load_settings(ev), fake_runtime)
    sv.start()
    return sv


async def test_service_starts_and_stops(tmp_path: Path) -> None:
    sv = started(tmp_path)
    assert sv.running
    assert sv.error is None
    assert sv.status == "Agent running"
    sv.stop()
    assert not sv.running
    assert sv.status == "Agent stopped"
    assert (tmp_path / "deck.toml").is_file()


async def test_invalid_deck_is_reported(tmp_path: Path) -> None:
    (tmp_path / "deck.toml").write_text("[[page]]\n", encoding="utf-8")
    sv = started(tmp_path)
    await asyncio.to_thread(sv.stop)
    assert not sv.running
    assert sv.error == "deck.toml is invalid"
    assert sv.status == "Agent stopped: deck.toml is invalid"
