import base64
import json

from deckterity.pairing import b64url_decode
from deckterity.sas import compute_sas
from tests.sas_vector import VECTOR_PATH, build_vector


def test_fixture_matches_vector() -> None:
    v = json.loads(VECTOR_PATH.read_text(encoding="utf-8"))
    ss = base64.b64decode(v["server_spki_b64"])
    cs = base64.b64decode(v["client_spki_b64"])
    tk = b64url_decode(v["token_b64url"])
    assert compute_sas(ss, cs, tk) == v["sas"]


def test_fixture_is_reproducible() -> None:
    assert json.loads(VECTOR_PATH.read_text(encoding="utf-8")) == build_vector()


def test_sas_format_and_sensitivity() -> None:
    a = compute_sas(b"s", b"c", bytes(16))
    assert len(a) == 6
    assert a.isdigit()
    assert compute_sas(b"s", b"c", bytes(15) + b"\x01") != a
    assert compute_sas(b"c", b"s", bytes(16)) != a


def test_sas_keeps_leading_zeros() -> None:
    ss = [compute_sas(b"s", i.to_bytes(4, "big"), b"") for i in range(5000)]
    assert all(len(s) == 6 for s in ss)
    assert any(s.startswith("0") for s in ss)
