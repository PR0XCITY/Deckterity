import os
import stat
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from cryptography.x509.verification import PolicyBuilder, Store, VerificationError

from deckterity import pki
from deckterity.pki import (
    DpapiVault,
    PlainVault,
    issue_client_cert,
    load_or_create_pki,
    server_tls_context,
    utcnow,
)


def days(c: x509.Certificate) -> int:
    return (c.not_valid_after_utc - c.not_valid_before_utc - pki.BACKDATE).days


def ekus(c: x509.Certificate) -> list[x509.ObjectIdentifier]:
    return list(c.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value)


def test_ca_properties(shared_pki: pki.Pki) -> None:
    c = shared_pki.ca_cert
    bc = c.extensions.get_extension_for_class(x509.BasicConstraints)
    assert bc.critical
    assert bc.value.ca
    assert bc.value.path_length == 0
    assert c.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value == "Deckterity CA TESTPC"
    assert days(c) == pki.CA_DAYS
    assert isinstance(c.public_key(), ec.EllipticCurvePublicKey)
    assert pki.is_p256(c.public_key())
    c.verify_directly_issued_by(c)


def test_server_cert_chain_and_eku(shared_pki: pki.Pki) -> None:
    c = shared_pki.server_cert
    assert ekus(c) == [ExtendedKeyUsageOID.SERVER_AUTH]
    assert days(c) == pki.SERVER_DAYS
    sn = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert sn.get_values_for_type(x509.DNSName) == ["deckterity.local"]

    vf = (
        PolicyBuilder()
        .store(Store([shared_pki.ca_cert]))
        .time(utcnow())
        .build_server_verifier(x509.DNSName("deckterity.local"))
    )
    ch = vf.verify(c, [])
    assert ch[-1] == shared_pki.ca_cert


def test_server_cert_rejected_after_expiry(shared_pki: pki.Pki) -> None:
    vf = (
        PolicyBuilder()
        .store(Store([shared_pki.ca_cert]))
        .time(shared_pki.server_cert.not_valid_after_utc + timedelta(seconds=1))
        .build_server_verifier(x509.DNSName("deckterity.local"))
    )
    with pytest.raises(VerificationError):
        vf.verify(shared_pki.server_cert, [])


def test_client_cert_chain_eku_and_expiry(shared_pki: pki.Pki) -> None:
    k = ec.generate_private_key(ec.SECP256R1())
    c = issue_client_cert(shared_pki, k.public_key(), "3f1c2a9e-0b6d-4c1e-9a7f-2d8e5b4c6a10")

    assert ekus(c) == [ExtendedKeyUsageOID.CLIENT_AUTH]
    assert (
        c.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
        == "3f1c2a9e-0b6d-4c1e-9a7f-2d8e5b4c6a10"
    )
    assert days(c) == pki.CLIENT_DAYS
    assert not c.extensions.get_extension_for_class(x509.BasicConstraints).value.ca

    vf = PolicyBuilder().store(Store([shared_pki.ca_cert])).time(utcnow()).build_client_verifier()
    assert vf.verify(c, []).chain[-1] == shared_pki.ca_cert

    late = (
        PolicyBuilder()
        .store(Store([shared_pki.ca_cert]))
        .time(c.not_valid_after_utc + timedelta(seconds=1))
        .build_client_verifier()
    )
    with pytest.raises(VerificationError):
        late.verify(c, [])


def test_client_cert_from_other_ca_rejected(shared_pki: pki.Pki, tmp_path: Path) -> None:
    ot = load_or_create_pki(tmp_path, "OTHER", PlainVault())
    c = issue_client_cert(ot, ec.generate_private_key(ec.SECP256R1()).public_key(), "x")
    vf = PolicyBuilder().store(Store([shared_pki.ca_cert])).time(utcnow()).build_client_verifier()
    with pytest.raises(VerificationError):
        vf.verify(c, [])


def test_client_cert_requires_p256(shared_pki: pki.Pki) -> None:
    k = ec.generate_private_key(ec.SECP384R1())
    with pytest.raises(ValueError, match="P-256"):
        issue_client_cert(shared_pki, k.public_key(), "dev-2")


def test_reload_keeps_identity(tmp_path: Path) -> None:
    a = load_or_create_pki(tmp_path, "PC", PlainVault())
    b = load_or_create_pki(tmp_path, "PC", PlainVault())
    assert a.server_spki_sha256 == b.server_spki_sha256
    assert a.ca_cert == b.ca_cert
    assert a.server_cert == b.server_cert
    assert sorted(p.name for p in (tmp_path / "pki").iterdir()) == [
        "ca.crt",
        "ca.key",
        "server.crt",
        "server.key",
    ]


def test_server_cert_renewed_near_expiry_keeps_pin(tmp_path: Path) -> None:
    old = utcnow() - timedelta(days=pki.SERVER_DAYS - 10)
    a = load_or_create_pki(tmp_path, "PC", PlainVault(), now=old)
    b = load_or_create_pki(tmp_path, "PC", PlainVault())
    assert b.server_cert != a.server_cert
    assert b.server_spki_sha256 == a.server_spki_sha256
    assert b.server_cert.not_valid_after_utc > a.server_cert.not_valid_after_utc


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_key_files_are_0600(tmp_path: Path) -> None:
    load_or_create_pki(tmp_path, "PC", PlainVault())
    for n in ("ca.key", "server.key"):
        assert stat.S_IMODE(os.stat(tmp_path / "pki" / n).st_mode) == 0o600


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows only")
def test_dpapi_vault_protects_keys(tmp_path: Path) -> None:
    v = DpapiVault()
    assert v.unseal(v.seal(b"secret")) == b"secret"

    load_or_create_pki(tmp_path, "PC", v)
    raw = (tmp_path / "pki" / "ca.key").read_bytes()
    assert b"PRIVATE KEY" not in raw
    assert load_or_create_pki(tmp_path, "PC", v).ca_cert is not None


def test_default_vault_by_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert isinstance(pki.default_vault(), PlainVault)
    monkeypatch.setattr(sys, "platform", "win32")
    assert isinstance(pki.default_vault(), DpapiVault)


def test_plain_vault_keys_are_pem(tmp_path: Path) -> None:
    load_or_create_pki(tmp_path, "PC", PlainVault())
    assert (tmp_path / "pki" / "server.key").read_bytes().startswith(b"-----BEGIN PRIVATE KEY")


def test_unexpected_key_type_rejected(tmp_path: Path) -> None:
    from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric import ed25519  # noqa: PLC0415

    load_or_create_pki(tmp_path, "PC", PlainVault())
    k = ed25519.Ed25519PrivateKey.generate()
    (tmp_path / "pki" / "server.key").write_bytes(
        k.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    with pytest.raises(ValueError, match="unexpected key type"):
        load_or_create_pki(tmp_path, "PC", PlainVault())


def test_server_tls_context_leaves_no_temp_files(shared_pki: pki.Pki, tmp_path: Path) -> None:
    cx = server_tls_context(shared_pki, tmp_path)
    assert cx.minimum_version.name in {"TLSv1_2", "TLSv1_3"}
    assert list(tmp_path.iterdir()) == []
