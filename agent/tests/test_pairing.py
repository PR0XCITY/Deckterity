import asyncio
import base64
import json
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from websockets.exceptions import ConnectionClosedError, InvalidStatus

from deckterity.pairing import (
    MAX_INVITE_HOSTS,
    PairConfig,
    PairDeniedError,
    PairingService,
    PairInvite,
    PairRequest,
    b64url,
    b64url_decode,
)
from deckterity.pki import Pki, cert_fp, server_tls_context
from deckterity.sas import compute_sas
from deckterity.store import DeviceStore
from tests.conftest import FakeClock, ScriptedApprover
from tests.phone import Phone, open_pinned, parse_invite

Service = tuple[PairingService, int]


async def test_happy_path(
    service: Service, shared_pki: Pki, store: DeviceStore, approver: ScriptedApprover
) -> None:
    sv, pt = service
    ph = Phone()
    ms = await ph.pair(
        pt, shared_pki.server_spki_sha256, ph.request(sv.token, shared_pki.server_spki_sha256)
    )

    sas = compute_sas(shared_pki.server_spki_der, ph.spki, sv.token)
    assert ms[0] == {"type": "pair_pending", "sas": sas}
    assert approver.calls == [("Pixel 3", sas)]
    assert ms[1]["type"] == "pair_ok"
    assert set(ms[1]) == {"type", "device_id", "cert"}

    der = base64.b64decode(ms[1]["cert"])
    c = x509.load_der_x509_certificate(der)
    c.verify_directly_issued_by(shared_pki.ca_cert)
    assert c.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value == ms[1]["device_id"]
    eku = c.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert list(eku) == [ExtendedKeyUsageOID.CLIENT_AUTH]
    assert c.public_key().public_numbers() == ph.key.public_key().public_numbers()

    d = store.find_by_fp(cert_fp(der))
    assert d is not None
    assert d.id == ms[1]["device_id"]
    assert d.name == "Pixel 3"
    assert not d.remote_input

    r = await sv.wait()
    assert r is not None
    assert r.device_id == d.id
    assert sv.done


async def test_reused_token_rejected(service: Service, shared_pki: Pki) -> None:
    sv, pt = service
    ph = Phone()
    rq = ph.request(sv.token, shared_pki.server_spki_sha256)
    await ph.pair(pt, shared_pki.server_spki_sha256, rq)

    with pytest.raises(PairDeniedError) as e:
        sv.check_request(PairRequest.model_validate(rq))
    assert e.value.reason == "token_used"


async def test_token_unusable_after_sas_denied(
    service: Service, shared_pki: Pki, store: DeviceStore, approver: ScriptedApprover
) -> None:
    sv, pt = service
    approver.ok = False
    ph = Phone()
    rq = ph.request(sv.token, shared_pki.server_spki_sha256)
    ms = await ph.pair(pt, shared_pki.server_spki_sha256, rq)

    assert [m["type"] for m in ms] == ["pair_pending", "pair_denied"]
    assert store.all() == []
    assert await sv.wait() is None
    with pytest.raises(PairDeniedError) as e:
        sv.check_request(PairRequest.model_validate(rq))
    assert e.value.reason == "token_used"


async def test_expired_token(
    service: Service, shared_pki: Pki, store: DeviceStore, clock: FakeClock
) -> None:
    sv, pt = service
    clock.t += 121
    ph = Phone()
    ms = await ph.pair(
        pt, shared_pki.server_spki_sha256, ph.request(sv.token, shared_pki.server_spki_sha256)
    )

    assert ms == [{"type": "pair_denied"}]
    assert sv.attempts == 1
    assert store.all() == []


async def test_bad_signature(service: Service, shared_pki: Pki, approver: ScriptedApprover) -> None:
    sv, pt = service
    ph = Phone()
    rq = ph.request(sv.token, shared_pki.server_spki_sha256, sg=b"something else")
    ms = await ph.pair(pt, shared_pki.server_spki_sha256, rq)

    assert ms == [{"type": "pair_denied"}]
    assert approver.calls == []
    with pytest.raises(PairDeniedError) as e:
        sv.check_request(PairRequest.model_validate(rq))
    assert e.value.reason == "bad_sig"


async def test_signature_from_other_key(service: Service, shared_pki: Pki) -> None:
    sv, _ = service
    a, b = Phone(), Phone()
    rq = a.request(sv.token, shared_pki.server_spki_sha256)
    rq["spki"] = b.request(sv.token, shared_pki.server_spki_sha256)["spki"]
    with pytest.raises(PairDeniedError) as e:
        sv.check_request(PairRequest.model_validate(rq))
    assert e.value.reason == "bad_sig"


@pytest.mark.parametrize("cv", [ec.SECP384R1(), ec.SECP256K1()])
async def test_wrong_curve(service: Service, shared_pki: Pki, cv: ec.EllipticCurve) -> None:
    sv, pt = service
    ph = Phone(cv)
    rq = ph.request(sv.token, shared_pki.server_spki_sha256)
    with pytest.raises(PairDeniedError) as e:
        sv.check_request(PairRequest.model_validate(rq))
    assert e.value.reason == "wrong_curve"

    ms = await ph.pair(pt, shared_pki.server_spki_sha256, rq)
    assert ms == [{"type": "pair_denied"}]


async def test_garbage_key(service: Service, shared_pki: Pki) -> None:
    sv, _ = service
    rq = Phone().request(sv.token, shared_pki.server_spki_sha256)
    rq["spki"] = base64.b64encode(b"not a key at all").decode("ascii")
    with pytest.raises(PairDeniedError) as e:
        sv.check_request(PairRequest.model_validate(rq))
    assert e.value.reason == "bad_key"


async def test_wrong_token(service: Service, shared_pki: Pki) -> None:
    sv, _ = service
    rq = Phone().request(bytes(16), shared_pki.server_spki_sha256)
    with pytest.raises(PairDeniedError) as e:
        sv.check_request(PairRequest.model_validate(rq))
    assert e.value.reason == "bad_token"


async def test_attempt_cap(service: Service, shared_pki: Pki, store: DeviceStore) -> None:
    sv, pt = service
    ph = Phone()
    for _ in range(3):
        ms = await ph.pair(
            pt, shared_pki.server_spki_sha256, ph.request(bytes(16), shared_pki.server_spki_sha256)
        )
        assert ms == [{"type": "pair_denied"}]

    assert sv.done
    assert sv.attempts == 3
    assert await sv.wait() is None
    with pytest.raises(OSError):
        await ph.pair(
            pt, shared_pki.server_spki_sha256, ph.request(sv.token, shared_pki.server_spki_sha256)
        )
    assert store.all() == []


@pytest.mark.parametrize(
    "ch",
    [
        {"extra": 1},
        {"v": 2},
        {"type": "hello"},
        {"name": "x" * 41},
        {"name": "bad;name"},
        {"name": ""},
        {"token": "short"},
        {"sig": "%%%%"},
        {"v": "1"},
    ],
)
async def test_malformed_requests_denied(
    service: Service, shared_pki: Pki, approver: ScriptedApprover, ch: dict[str, object]
) -> None:
    sv, pt = service
    rq = Phone().request(sv.token, shared_pki.server_spki_sha256) | ch
    ws = await open_pinned(pt, shared_pki.server_spki_sha256)
    await ws.send(json.dumps(rq))
    ms = [json.loads(m) async for m in ws]
    assert ms == [{"type": "pair_denied"}]
    assert approver.calls == []
    assert sv.attempts == 1


async def test_binary_frame_denied(service: Service, shared_pki: Pki) -> None:
    sv, pt = service
    ws = await open_pinned(pt, shared_pki.server_spki_sha256)
    await ws.send(b"\x00\x01")
    assert [json.loads(m) async for m in ws] == [{"type": "pair_denied"}]
    assert sv.attempts == 1


async def test_oversize_frame_closes(service: Service, shared_pki: Pki) -> None:
    _, pt = service
    ws = await open_pinned(pt, shared_pki.server_spki_sha256)
    await ws.send("x" * 5000)
    with pytest.raises(ConnectionClosedError):
        await ws.recv()
    assert ws.close_code == 1009


async def test_wrong_path_rejected(service: Service, shared_pki: Pki) -> None:
    _, pt = service
    with pytest.raises(InvalidStatus):
        await open_pinned(pt, shared_pki.server_spki_sha256, "/v1")


async def test_approval_timeout_denies(shared_pki: Pki, store: DeviceStore, tmp_path: Path) -> None:
    sv = PairingService(
        shared_pki, store, ScriptedApprover(dl=5.0), PairConfig(approve_timeout_s=0.2)
    )
    pt = await sv.start("127.0.0.1", 0, server_tls_context(shared_pki, tmp_path))
    ph = Phone()
    ms = await ph.pair(
        pt, shared_pki.server_spki_sha256, ph.request(sv.token, shared_pki.server_spki_sha256)
    )
    assert [m["type"] for m in ms] == ["pair_pending", "pair_denied"]
    assert await sv.wait() is None
    assert store.all() == []


async def test_recv_timeout_counts_attempt(
    shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    sv = PairingService(shared_pki, store, ScriptedApprover(), PairConfig(recv_timeout_s=0.2))
    pt = await sv.start("127.0.0.1", 0, server_tls_context(shared_pki, tmp_path))
    ws = await open_pinned(pt, shared_pki.server_spki_sha256)
    assert [json.loads(m) async for m in ws] == [{"type": "pair_denied"}]
    assert sv.attempts == 1
    await sv.close()


async def test_window_expiry_returns_none(
    shared_pki: Pki, store: DeviceStore, tmp_path: Path
) -> None:
    sv = PairingService(shared_pki, store, ScriptedApprover(), PairConfig(window_s=0.2))
    await sv.start("127.0.0.1", 0, server_tls_context(shared_pki, tmp_path))
    assert await asyncio.wait_for(sv.wait(), 5) is None
    assert sv.done


async def test_client_disconnect_during_approval(
    service: Service, shared_pki: Pki, store: DeviceStore, approver: ScriptedApprover
) -> None:
    sv, pt = service
    approver.delay = 0.5
    ph = Phone()
    ws = await open_pinned(pt, shared_pki.server_spki_sha256)
    await ws.send(json.dumps(ph.request(sv.token, shared_pki.server_spki_sha256)))
    assert json.loads(await ws.recv())["type"] == "pair_pending"
    await ws.close()

    assert await asyncio.wait_for(sv.wait(), 5) is None
    assert all(d.revoked for d in store.all())


def test_invite_uri_round_trip() -> None:
    fp, tk = bytes(range(32)), bytes(range(16))
    uri = PairInvite(("192.168.1.20", "192.168.137.1"), 47822, 47821, fp, tk, "My PC & co").uri()
    q = parse_invite(uri)

    assert uri.startswith("deckterity://pair?v=1&h=192.168.1.20,192.168.137.1&p=47822&m=47821&fp=")
    assert q == {
        "v": "1",
        "h": "192.168.1.20,192.168.137.1",
        "p": "47822",
        "m": "47821",
        "fp": b64url(fp),
        "t": b64url(tk),
        "n": "My PC & co",
    }
    assert b64url_decode(q["fp"]) == fp
    assert len(q["fp"]) == 43
    assert "=" not in q["t"]


def test_invite_caps_the_host_list() -> None:
    hs = tuple(f"10.0.0.{i}" for i in range(1, 20))
    q = parse_invite(PairInvite(hs, 47822, 47821, bytes(32), bytes(16), "PC").uri())
    assert q["h"].split(",") == list(hs[:MAX_INVITE_HOSTS])
