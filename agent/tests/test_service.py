import asyncio
import threading
from collections.abc import Callable
from pathlib import Path

from deckterity.actions.fake import FakeBackend
from deckterity.cli import Runtime
from deckterity.pairing import PairResult
from deckterity.service import AgentService
from deckterity.settings import Settings, load_settings
from deckterity.store import DeviceStore
from tests.phone import Phone, b64url_bytes, parse_invite
from tests.test_cli import env_for, free_port


def fake_runtime(se: Settings) -> Runtime:
    return Runtime(FakeBackend(), [], advertise=False)


class FakeUi:
    def __init__(self, ok: bool = True, cancel_at_once: bool = False) -> None:
        self.ok = ok
        self.cancel_at_once = cancel_at_once
        self.uri = ""
        self.asked: list[tuple[str, str]] = []
        self.shown = threading.Event()
        self.result: list[PairResult | None] = []

    def show(self, uri: str, pc: str, cancel: Callable[[], None]) -> None:
        self.uri = uri
        self.shown.set()
        if self.cancel_at_once:
            cancel()

    async def approve(self, nm: str, sas: str) -> bool:
        self.asked.append((nm, sas))
        return self.ok

    def finish(self, r: PairResult | None) -> None:
        self.result.append(r)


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


async def test_pairing_through_the_ui(tmp_path: Path) -> None:
    sv = started(tmp_path)
    ui = FakeUi()
    fu = sv.pair(ui)
    assert fu is not None
    assert await asyncio.to_thread(ui.shown.wait, 5)
    assert sv.pairing
    assert sv.status == "Pairing a phone"
    assert sv.pair(FakeUi()) is None

    q = parse_invite(ui.uri)
    fp, t = b64url_bytes(q["fp"]), b64url_bytes(q["t"])
    ph = Phone()
    ms = await ph.pair(int(q["p"]), fp, ph.request(t, fp, nm="Desk Phone"))
    r = await asyncio.wrap_future(fu)

    assert [m["type"] for m in ms] == ["pair_pending", "pair_ok"]
    assert ui.asked == [("Desk Phone", ms[0]["sas"])]
    assert r is not None
    assert ui.result == [r]
    assert not sv.pairing
    st = DeviceStore(tmp_path / "deckterity.db")
    assert [d.name for d in st.all()] == ["Desk Phone"]
    st.close()
    sv.stop()


async def test_closing_the_window_cancels_pairing(tmp_path: Path) -> None:
    sv = started(tmp_path)
    ui = FakeUi(cancel_at_once=True)
    fu = sv.pair(ui)
    assert fu is not None
    assert await asyncio.wait_for(asyncio.wrap_future(fu), 5) is None
    assert ui.result == [None]
    assert sv.running
    sv.stop()


async def test_invalid_deck_is_reported(tmp_path: Path) -> None:
    (tmp_path / "deck.toml").write_text("[[page]]\n", encoding="utf-8")
    sv = started(tmp_path)
    await asyncio.to_thread(sv.stop)
    assert not sv.running
    assert sv.error == "deck.toml is invalid"
    assert sv.status == "Agent stopped: deck.toml is invalid"
    assert sv.pair(FakeUi()) is None
