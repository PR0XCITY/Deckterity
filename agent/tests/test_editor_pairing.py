import asyncio
import socket
import threading
from collections.abc import Callable
from pathlib import Path

from deckterity.editor.pairing import EditorPairing, pair_with_ui
from deckterity.pair_window import AskEvent, DoneEvent, PairWindow
from deckterity.pairing import PairResult
from deckterity.settings import Settings, load_settings
from deckterity.store import DeviceStore
from tests.phone import Phone, b64url_bytes, parse_invite
from tests.test_cli import env_for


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


def settings(home: Path) -> Settings:
    return load_settings(env_for(home))


async def phone_pairs(uri: str, nm: str) -> list[dict[str, str]]:
    q = parse_invite(uri)
    fp, t = b64url_bytes(q["fp"]), b64url_bytes(q["t"])
    ph = Phone()
    return await ph.pair(int(q["p"]), fp, ph.request(t, fp, nm=nm))


def paired_names(home: Path) -> list[str]:
    st = DeviceStore(home / "deckterity.db")
    try:
        return [d.name for d in st.all()]
    finally:
        st.close()


async def test_pairing_through_the_ui(tmp_path: Path) -> None:
    ui = FakeUi()
    ta = asyncio.create_task(pair_with_ui(settings(tmp_path), ui))
    assert await asyncio.to_thread(ui.shown.wait, 5)
    ms = await phone_pairs(ui.uri, "Desk Phone")
    r = await ta

    assert [m["type"] for m in ms] == ["pair_pending", "pair_ok"]
    assert ui.asked == [("Desk Phone", ms[0]["sas"])]
    assert r is not None
    assert ui.result == [r]
    assert paired_names(tmp_path) == ["Desk Phone"]


async def test_denied_pairing_adds_nothing(tmp_path: Path) -> None:
    ui = FakeUi(ok=False)
    ta = asyncio.create_task(pair_with_ui(settings(tmp_path), ui))
    assert await asyncio.to_thread(ui.shown.wait, 5)
    ms = await phone_pairs(ui.uri, "Stranger")
    assert await ta is None
    assert ms[-1]["type"] != "pair_ok"
    assert ui.result == [None]
    assert paired_names(tmp_path) == []


async def test_closing_the_window_cancels_pairing(tmp_path: Path) -> None:
    ui = FakeUi(cancel_at_once=True)
    r = await asyncio.wait_for(pair_with_ui(settings(tmp_path), ui), 5)
    assert r is None
    assert ui.result == [None]


async def test_editor_pairing_runs_in_the_background(tmp_path: Path) -> None:
    pa = EditorPairing(settings(tmp_path))
    assert pa.next_window() is None
    assert pa.start()
    assert pa.busy
    assert not pa.start()

    pw: PairWindow | None = None
    for _ in range(100):
        pw = pa.next_window()
        if pw is not None:
            break
        await asyncio.to_thread(threading.Event().wait, 0.05)
    assert pw is not None

    ta = asyncio.create_task(phone_pairs(pw.uri, "Desk Phone"))
    ev = None
    for _ in range(100):
        ev = pw.next_event()
        if ev is not None:
            break
        await asyncio.to_thread(threading.Event().wait, 0.05)
    assert isinstance(ev, AskEvent)
    pw.answer(True)
    await ta
    await asyncio.to_thread(pa.join, 5)

    assert not pa.busy
    assert isinstance(pw.next_event(), DoneEvent)
    r = pa.next_result()
    assert r is not None
    assert r.name == "Desk Phone"
    assert pa.next_error() is None


async def test_editor_pairing_reports_errors(tmp_path: Path) -> None:
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        sk.listen()
        ev = {**env_for(tmp_path), "DECKTERITY_PAIR_PORT": str(sk.getsockname()[1])}
        pa = EditorPairing(load_settings(ev))
        assert pa.start()
        await asyncio.to_thread(pa.join, 5)
    assert pa.next_error() is not None
    assert pa.next_window() is None
    assert pa.next_result() is None
