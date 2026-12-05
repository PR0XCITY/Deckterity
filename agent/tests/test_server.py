import asyncio
import base64
import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from structlog.testing import capture_logs
from websockets.asyncio.client import ClientConnection
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus

from deckterity.actions.fake import BackendCall, FakeBackend
from deckterity.config import Deck, example_path, load_deck
from deckterity.pairing import PairingService
from deckterity.pki import Pki, PlainVault, load_or_create_pki, server_tls_context
from deckterity.ratelimit import RateConfig
from deckterity.server import ServerConfig, SessionServer
from deckterity.store import DeviceStore
from tests.conftest import ScriptedApprover
from tests.device import enroll, mtls_context, open_session, request, start_session
from tests.phone import Phone, client_context

REJECTED = (OSError, InvalidHandshake, ConnectionClosed, TimeoutError)

Starter = Callable[..., Awaitable[tuple[SessionServer, int]]]


@pytest.fixture
def backend() -> FakeBackend:
    return FakeBackend(frozenset({"toggle_mic_mute"}))


@pytest.fixture(scope="session")
def deck() -> Deck:
    return load_deck(example_path())


@pytest.fixture
async def start_server(
    shared_pki: Pki, store: DeviceStore, backend: FakeBackend, deck: Deck, tmp_path: Path
) -> AsyncIterator[Starter]:
    ss: list[SessionServer] = []

    async def start(cf: ServerConfig | None = None) -> tuple[SessionServer, int]:
        sv = SessionServer(store, deck, backend, cf=cf)
        pt = await sv.start("127.0.0.1", 0, server_tls_context(shared_pki, tmp_path, mtls=True))
        ss.append(sv)
        return sv, pt

    yield start
    for sv in ss:
        await sv.close()


async def closed_code(ws: ClientConnection, tm: float = 5.0) -> int | None:
    with pytest.raises(ConnectionClosed):
        while True:
            await asyncio.wait_for(ws.recv(), tm)
    return ws.close_code


def other_store(tmp_path: Path) -> DeviceStore:
    return DeviceStore(tmp_path / "deckterity.db")


async def test_pair_then_connect_then_press(
    start_server: Starter,
    shared_pki: Pki,
    store: DeviceStore,
    backend: FakeBackend,
    tmp_path: Path,
) -> None:
    ps = PairingService(shared_pki, store, ScriptedApprover())
    pp = await ps.start("127.0.0.1", 0, server_tls_context(shared_pki, tmp_path))
    ph = Phone()
    fp = shared_pki.server_spki_sha256
    ms = await ph.pair(pp, fp, ph.request(ps.token, fp))
    await ps.wait()
    der = base64.b64decode(ms[1]["cert"])

    _, pt = await start_server()
    ws, wl = await start_session(pt, shared_pki, mtls_context(tmp_path, ph.key, der))

    assert wl["type"] == "welcome"
    assert wl["device_id"] == ms[1]["device_id"]
    assert wl["caps"] == {"remote_input": False}
    assert [i["id"] for i in wl["layout"]["pages"][0]["items"]] == ["pp", "mic", "vol"]
    assert "action" not in json.dumps(wl)
    assert "args" not in json.dumps(wl)

    r = await request(ws, {"type": "press", "id": "pp", "seq": 7})
    assert r["type"] == "ack"
    assert r["seq"] == 7
    assert r["ms"] >= 0
    assert backend.calls == [BackendCall("send_keys", ((0xB3,),))]

    r = await request(ws, {"type": "slider", "id": "vol", "value": 40, "seq": 8})
    assert (r["type"], r["seq"]) == ("ack", 8)
    assert backend.calls[-1] == BackendCall("set_master_volume", (40,))

    d = store.get(wl["device_id"])
    assert d is not None
    assert d.last_seen is not None
    await ws.close()


async def test_no_client_cert_rejected(
    start_server: Starter, shared_pki: Pki, backend: FakeBackend
) -> None:
    sv, pt = await start_server()
    with pytest.raises(REJECTED):
        ws = await open_session(pt, shared_pki, client_context())
        await asyncio.wait_for(ws.recv(), 5)
    assert sv.live_devices == []
    assert backend.calls == []


async def test_cert_from_other_ca_rejected(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    ot = load_or_create_pki(tmp_path / "other", "EVIL", PlainVault())
    dv = enroll(ot, store)
    sv, pt = await start_server()
    with pytest.raises(REJECTED):
        ws = await open_session(pt, shared_pki, dv.context(tmp_path))
        await asyncio.wait_for(ws.recv(), 5)
    assert sv.live_devices == []


async def test_server_cert_cannot_act_as_client(
    start_server: Starter, shared_pki: Pki, tmp_path: Path
) -> None:
    from cryptography.hazmat.primitives import serialization  # noqa: PLC0415

    der = shared_pki.server_cert.public_bytes(serialization.Encoding.DER)
    _, pt = await start_server()
    with pytest.raises(REJECTED):
        ws = await open_session(pt, shared_pki, mtls_context(tmp_path, shared_pki.server_key, der))
        await asyncio.wait_for(ws.recv(), 5)


async def test_valid_cert_without_device_row_closed(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store, stored=False)
    sv, pt = await start_server()
    ws = await open_session(pt, shared_pki, dv.context(tmp_path))
    assert await closed_code(ws) == 1008
    assert sv.live_devices == []


async def test_revoked_device_cannot_connect(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store)
    store.revoke(dv.device_id)
    _, pt = await start_server()
    ws = await open_session(pt, shared_pki, dv.context(tmp_path))
    assert await closed_code(ws) == 1008


async def test_revoked_mid_session_closed_within_2s(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store)
    sv, pt = await start_server()
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))
    assert sv.live_devices == [dv.device_id]

    cl = other_store(tmp_path)
    t0 = time.monotonic()
    assert cl.revoke(dv.device_id)
    cl.close()

    assert await closed_code(ws, 3.0) == 1008
    assert time.monotonic() - t0 < 2.0
    assert sv.live_devices == []


async def test_remote_input_denied_by_default_then_granted(
    start_server: Starter,
    shared_pki: Pki,
    store: DeviceStore,
    backend: FakeBackend,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dv = enroll(shared_pki, store)
    _, pt = await start_server()
    ws, wl = await start_session(pt, shared_pki, dv.context(tmp_path))
    assert wl["caps"]["remote_input"] is False

    for ms in (
        {"type": "pointer", "dx": 5, "dy": -5},
        {"type": "click", "b": "left"},
        {"type": "scroll", "dy": 3},
        {"type": "text", "s": "hello"},
    ):
        assert await request(ws, ms) == {"type": "error", "code": "forbidden"}
    assert backend.calls == []
    await ws.close()

    cl = other_store(tmp_path)
    assert cl.set_remote_input(dv.device_id, True)
    cl.close()

    ws, wl = await start_session(pt, shared_pki, dv.context(tmp_path))
    assert wl["caps"]["remote_input"] is True
    for ms in (
        {"type": "pointer", "dx": 5, "dy": -5},
        {"type": "click", "b": "right"},
        {"type": "scroll", "dy": -3},
        {"type": "text", "s": "very secret words"},
    ):
        await ws.send(json.dumps(ms))
    assert await request(ws, {"type": "ping", "t": 1}) == {"type": "pong", "t": 1}
    assert backend.calls == [
        BackendCall("pointer", (5, -5)),
        BackendCall("click", ("right",)),
        BackendCall("scroll", (-3,)),
        BackendCall("text", ("very secret words",)),
    ]
    out = capsys.readouterr().out
    assert "very secret words" not in out
    assert "length=17" in out
    await ws.close()


async def test_remote_input_withdrawn_mid_session(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store)
    store.set_remote_input(dv.device_id, True)
    _, pt = await start_server()
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))

    store.set_remote_input(dv.device_id, False)
    await asyncio.sleep(1.5)
    assert await request(ws, {"type": "click", "b": "left"}) == {
        "type": "error",
        "code": "forbidden",
    }
    await ws.close()


async def test_oversize_frame_closes(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store)
    _, pt = await start_server()
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))
    await ws.send(json.dumps({"type": "text", "s": "x" * 5000}))
    assert await closed_code(ws) == 1009


async def test_hello_must_come_first(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store)
    _, pt = await start_server()
    ws = await open_session(pt, shared_pki, dv.context(tmp_path))
    r = await request(ws, {"type": "press", "id": "pp", "seq": 1})
    assert r == {"type": "error", "code": "bad_message"}
    assert await closed_code(ws) == 1008


async def test_hello_timeout(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store)
    _, pt = await start_server(ServerConfig(hello_timeout_s=0.2))
    ws = await open_session(pt, shared_pki, dv.context(tmp_path))
    assert await closed_code(ws) == 1008


async def test_wrong_path_rejected(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    from tests.phone import open_pinned  # noqa: PLC0415

    dv = enroll(shared_pki, store)
    _, pt = await start_server()
    with pytest.raises(InvalidStatus):
        await open_pinned(pt, shared_pki.server_spki_sha256, "/pair", dv.context(tmp_path))


@pytest.mark.parametrize(
    ("ms", "ex"),
    [
        ({"type": "press", "id": "nope", "seq": 1}, {"code": "unknown_item", "seq": 1}),
        ({"type": "press", "id": "vol", "seq": 2}, {"code": "unknown_item", "seq": 2}),
        ({"type": "slider", "id": "pp", "value": 5, "seq": 3}, {"code": "unknown_item", "seq": 3}),
        ({"type": "press", "id": "mic", "seq": 4}, {"code": "action_failed", "seq": 4}),
        ({"type": "press", "id": "pp", "seq": 5, "x": 1}, {"code": "bad_message"}),
        ({"type": "press", "id": "pp", "seq": True}, {"code": "bad_message"}),
        ({"type": "press", "id": "pp", "seq": 1.0}, {"code": "bad_message"}),
        ({"type": "press", "id": "PP", "seq": 1}, {"code": "bad_message"}),
        ({"type": "slider", "id": "vol", "value": 101, "seq": 1}, {"code": "bad_message"}),
        ({"type": "run", "action": "system.lock"}, {"code": "bad_message"}),
        ({"type": "hello", "v": 1, "app": "again"}, {"code": "bad_message"}),
    ],
)
async def test_message_errors(
    start_server: Starter,
    shared_pki: Pki,
    store: DeviceStore,
    backend: FakeBackend,
    tmp_path: Path,
    ms: dict[str, Any],
    ex: dict[str, Any],
) -> None:
    dv = enroll(shared_pki, store)
    _, pt = await start_server()
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))
    assert await request(ws, ms) == {"type": "error", **ex}
    assert backend.calls == []
    assert await request(ws, {"type": "ping", "t": 9}) == {"type": "pong", "t": 9}
    await ws.close()


async def test_binary_frame_is_bad_message(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store)
    _, pt = await start_server()
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))
    await ws.send(b"\x01\x02")
    assert json.loads(await ws.recv()) == {"type": "error", "code": "bad_message"}
    await ws.close()


async def test_press_burst_is_rate_limited(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store)
    _, pt = await start_server()
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))
    for i in range(60):
        await ws.send(json.dumps({"type": "press", "id": "pp", "seq": i}))
    rs = [json.loads(await ws.recv()) for _ in range(60)]

    lm = [r for r in rs if r["type"] == "error"]
    assert 40 <= sum(r["type"] == "ack" for r in rs) < 60
    assert lm
    assert all(r["code"] == "rate_limited" and "seq" in r for r in lm)
    await ws.close()


async def test_rate_limited_is_audited_once_per_episode(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store)
    _, pt = await start_server()
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))
    with capture_logs() as cl:
        for i in range(60):
            await ws.send(json.dumps({"type": "press", "id": "pp", "seq": i}))
        for _ in range(60):
            await ws.recv()
    rl = [e for e in cl if e["event"] == "rate_limited"]
    assert len(rl) == 1
    assert rl[0]["device_id"] == dv.device_id
    assert rl[0]["closed"] is False
    await ws.close()


async def test_revoked_session_runs_nothing_while_closing(
    start_server: Starter,
    shared_pki: Pki,
    store: DeviceStore,
    backend: FakeBackend,
    tmp_path: Path,
) -> None:
    dv = enroll(shared_pki, store)
    sv, pt = await start_server()
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))
    store.revoke(dv.device_id)
    sv.refresh()
    with pytest.raises(ConnectionClosed):
        for i in range(5):
            await ws.send(json.dumps({"type": "press", "id": "pp", "seq": i}))
        await ws.recv()
    assert await closed_code(ws) == 1008
    assert backend.calls == []


async def test_sustained_flood_closes_session(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    dv = enroll(shared_pki, store)
    _, pt = await start_server(ServerConfig(rates=RateConfig(close_after_s=0.3)))
    ws, _ = await start_session(pt, shared_pki, dv.context(tmp_path))
    rd = asyncio.create_task(closed_code(ws))
    t0 = time.monotonic()
    with pytest.raises(ConnectionClosed):
        for _ in range(200):
            await ws.send(json.dumps({"type": "text", "s": "spam"}))
            await asyncio.sleep(0.02)
    assert await rd == 1008
    assert 0.3 <= time.monotonic() - t0 < 3.0


async def test_session_cap_and_replacement(
    start_server: Starter, shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    ds = [enroll(shared_pki, store, f"P{i}") for i in range(5)]
    sv, pt = await start_server()
    ws = [(await start_session(pt, shared_pki, d.context(tmp_path)))[0] for d in ds[:4]]
    assert len(sv.live_devices) == 4

    fifth = await open_session(pt, shared_pki, ds[4].context(tmp_path))
    assert await closed_code(fifth) == 1013

    nw, wl = await start_session(pt, shared_pki, ds[0].context(tmp_path))
    assert wl["type"] == "welcome"
    assert await closed_code(ws[0]) == 4000
    assert len(sv.live_devices) == 4
    assert await request(nw, {"type": "ping", "t": 2}) == {"type": "pong", "t": 2}
    for w in [*ws[1:], nw]:
        await w.close()
