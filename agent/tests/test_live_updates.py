import asyncio
import json
import shutil
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.client import ClientConnection

from deckterity.actions.fake import BackendCall, FakeBackend
from deckterity.config import DeckWatcher, example_path, load_deck
from deckterity.pki import Pki, server_tls_context
from deckterity.server import SessionServer
from deckterity.state.hub import HubConfig, StateHub, StateValue
from deckterity.store import DeviceStore
from tests.device import enroll, request, start_session


class StepProvider:
    name = "sys"

    def __init__(self) -> None:
        self.value = 10

    async def poll(self) -> dict[str, StateValue]:
        return {"sys.cpu": self.value}


Live = tuple[SessionServer, int, Path, FakeBackend, StepProvider]


@pytest.fixture
async def live(shared_pki: Pki, store: DeviceStore, tmp_path: Path) -> AsyncIterator[Live]:
    dp = tmp_path / "deck.toml"
    shutil.copyfile(example_path(), dp)
    be = FakeBackend()
    pv = StepProvider()
    hb = StateHub([pv], HubConfig(interval_s=0.1))
    sv = SessionServer(store, load_deck(dp), be, hb)
    pt = await sv.start("127.0.0.1", 0, server_tls_context(shared_pki, tmp_path, mtls=True))
    wt = DeckWatcher(dp, sv.set_deck, db=0.1)
    wt.start()
    yield sv, pt, dp, be, pv
    wt.stop()
    await sv.close()


async def next_of(ws: ClientConnection, tp: str, tm: float = 5.0) -> dict[str, Any]:
    async with asyncio.timeout(tm):
        while True:
            m: dict[str, Any] = json.loads(await ws.recv())
            if m["type"] == tp:
                return m


async def test_hot_reload_pushes_layout(
    live: Live, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    _, pt, dp, be, _ = live
    dv = enroll(shared_pki, store)
    ws, wl = await start_session(pt, shared_pki, dv.context(tmp_path))
    assert wl["layout"]["pages"][0]["items"][0]["label"] == "Play/Pause"

    tx = dp.read_text(encoding="utf-8")
    dp.write_text(
        tx.replace('label = "Play/Pause"', 'label = "Toggle"').replace(
            'action = "media.play_pause"', 'action = "media.next"'
        ),
        encoding="utf-8",
    )
    ly = await next_of(ws, "layout")
    assert ly["pages"][0]["items"][0]["label"] == "Toggle"
    assert "action" not in json.dumps(ly)

    r = await request(ws, {"type": "press", "id": "pp", "seq": 1})
    while r["type"] != "ack":
        r = json.loads(await ws.recv())
    assert be.calls[-1] == BackendCall("send_keys", ((0xB0,),))
    await ws.close()


async def test_invalid_reload_keeps_old_deck(
    live: Live,
    shared_pki: Pki,
    store: DeviceStore,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, pt, dp, be, _ = live
    dv = enroll(shared_pki, store)
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))

    dp.write_text(dp.read_text(encoding="utf-8").replace("media.play_pause", "shell.run"))
    out = ""
    for _ in range(100):
        out += capsys.readouterr().out
        if "config_invalid" in out:
            break
        await asyncio.sleep(0.05)
    assert "config_invalid" in out
    assert "shell.run" in out
    with pytest.raises(TimeoutError):
        await next_of(ws, "layout", 0.3)

    await ws.send(json.dumps({"type": "press", "id": "pp", "seq": 2}))
    r = await next_of(ws, "ack")
    assert r["seq"] == 2
    assert be.calls[-1] == BackendCall("send_keys", ((0xB3,),))
    await ws.close()


async def test_removed_item_becomes_unknown(
    live: Live, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    _, pt, dp, _, _ = live
    dv = enroll(shared_pki, store)
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))

    tx = dp.read_text(encoding="utf-8")
    head, _, tail = tx.partition('[[page.item]]\nid = "mic"')
    dp.write_text(head + '[[page.item]]\nid = "vol"' + tail.split('id = "vol"', 1)[1])
    ly = await next_of(ws, "layout")
    assert [i["id"] for i in ly["pages"][0]["items"]] == ["pp", "vol"]

    await ws.send(json.dumps({"type": "press", "id": "mic", "seq": 3}))
    assert await next_of(ws, "error") == {"type": "error", "code": "unknown_item", "seq": 3}
    await ws.close()


async def test_state_snapshot_then_changes(
    live: Live, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    _, pt, _, _, pv = live
    await asyncio.sleep(0.3)
    dv = enroll(shared_pki, store)
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))
    assert await next_of(ws, "state") == {"type": "state", "sys.cpu": 10}

    pv.value = 55
    assert await next_of(ws, "state") == {"type": "state", "sys.cpu": 55}
    await ws.close()
