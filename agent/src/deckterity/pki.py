import hashlib
import os
import secrets
import ssl
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.types import PublicKeyTypes
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from deckterity.log import get_logger

CA_DAYS = 3650
SERVER_DAYS = 730
CLIENT_DAYS = 365
RENEW_BEFORE = timedelta(days=30)
BACKDATE = timedelta(minutes=5)
SERVER_DNS = "deckterity.local"
FILE_MODE = 0o600
TLS_CIPHERS = "ECDHE+AESGCM:ECDHE+CHACHA20"
DPAPI_LABEL = "deckterity"

log = get_logger(__name__)


class KeyVault(Protocol):
    def seal(self, da: bytes) -> bytes: ...

    def unseal(self, da: bytes) -> bytes: ...


class DpapiVault:
    def seal(self, da: bytes) -> bytes:
        import win32crypt  # noqa: PLC0415

        r: bytes = win32crypt.CryptProtectData(da, DPAPI_LABEL, None, None, None, 0)
        return r

    def unseal(self, da: bytes) -> bytes:
        import win32crypt  # noqa: PLC0415

        r: bytes = win32crypt.CryptUnprotectData(da, None, None, None, 0)[1]
        return r


class PlainVault:
    def seal(self, da: bytes) -> bytes:
        return da

    def unseal(self, da: bytes) -> bytes:
        return da


def default_vault() -> KeyVault:
    if sys.platform == "win32":
        return DpapiVault()
    log.warning("key_storage_unprotected", detail="DPAPI unavailable, keys stored as 0600 PEM")
    return PlainVault()


@dataclass(frozen=True)
class Pki:
    ca_key: ec.EllipticCurvePrivateKey
    ca_cert: x509.Certificate
    server_key: ec.EllipticCurvePrivateKey
    server_cert: x509.Certificate

    @property
    def server_spki_der(self) -> bytes:
        return spki_der(self.server_cert.public_key())

    @property
    def server_spki_sha256(self) -> bytes:
        return hashlib.sha256(self.server_spki_der).digest()


def utcnow() -> datetime:
    return datetime.now(UTC)


def spki_der(pk: PublicKeyTypes) -> bytes:
    return pk.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def cert_fp(der: bytes) -> str:
    return hashlib.sha256(der).hexdigest()


def new_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


def is_p256(pk: object) -> bool:
    return isinstance(pk, ec.EllipticCurvePublicKey) and isinstance(pk.curve, ec.SECP256R1)


def serial() -> int:
    return secrets.randbits(159) | 1


def build_ca(pc: str, now: datetime) -> tuple[ec.EllipticCurvePrivateKey, x509.Certificate]:
    k = new_key()
    nm = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Deckterity CA {pc}"[:64])])
    pk = k.public_key()
    c = (
        x509.CertificateBuilder()
        .subject_name(nm)
        .issuer_name(nm)
        .public_key(pk)
        .serial_number(serial())
        .not_valid_before(now - BACKDATE)
        .not_valid_after(now + timedelta(days=CA_DAYS))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(pk), critical=False)
        .sign(k, hashes.SHA256())
    )
    return k, c


def leaf_usage() -> x509.KeyUsage:
    return x509.KeyUsage(
        digital_signature=True,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=False,
        crl_sign=False,
        encipher_only=False,
        decipher_only=False,
    )


def leaf_builder(
    ca: x509.Certificate,
    sj: x509.Name,
    pk: ec.EllipticCurvePublicKey,
    now: datetime,
    dy: int,
) -> x509.CertificateBuilder:
    ski = ca.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value
    return (
        x509.CertificateBuilder()
        .subject_name(sj)
        .issuer_name(ca.subject)
        .public_key(pk)
        .serial_number(serial())
        .not_valid_before(now - BACKDATE)
        .not_valid_after(min(now + timedelta(days=dy), ca.not_valid_after_utc))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(leaf_usage(), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(pk), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ski), critical=False
        )
    )


def issue_server_cert(
    ck: ec.EllipticCurvePrivateKey,
    ca: x509.Certificate,
    pk: ec.EllipticCurvePublicKey,
    now: datetime,
) -> x509.Certificate:
    sj = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, SERVER_DNS)])
    return (
        leaf_builder(ca, sj, pk, now, SERVER_DAYS)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(SERVER_DNS)]), critical=False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(ck, hashes.SHA256())
    )


def issue_client_cert(
    pk: Pki, cp: ec.EllipticCurvePublicKey, di: str, now: datetime | None = None
) -> x509.Certificate:
    if not is_p256(cp):
        raise ValueError("client key must be P-256")
    sj = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, di)])
    return (
        leaf_builder(pk.ca_cert, sj, cp, now or utcnow(), CLIENT_DAYS)
        .add_extension(
            x509.SubjectAlternativeName([x509.UniformResourceIdentifier(f"urn:uuid:{di}")]),
            critical=False,
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
        .sign(pk.ca_key, hashes.SHA256())
    )


def write_private(p: Path, da: bytes) -> None:
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE)
    with os.fdopen(fd, "wb") as f:
        f.write(da)
    os.chmod(p, FILE_MODE)


def save_key(p: Path, k: ec.EllipticCurvePrivateKey, vt: KeyVault) -> None:
    pem = k.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    write_private(p, vt.seal(pem))


def load_key(p: Path, vt: KeyVault) -> ec.EllipticCurvePrivateKey:
    k = serialization.load_pem_private_key(vt.unseal(p.read_bytes()), password=None)
    if not isinstance(k, ec.EllipticCurvePrivateKey):
        raise ValueError(f"unexpected key type in {p.name}")
    return k


def save_cert(p: Path, c: x509.Certificate) -> None:
    p.write_bytes(c.public_bytes(serialization.Encoding.PEM))


def load_cert(p: Path) -> x509.Certificate:
    return x509.load_pem_x509_certificate(p.read_bytes())


def load_or_create_pki(home: Path, pc: str, vt: KeyVault, now: datetime | None = None) -> Pki:
    t = now or utcnow()
    d = home / "pki"
    d.mkdir(parents=True, exist_ok=True)
    cak, cac, sk, sc = d / "ca.key", d / "ca.crt", d / "server.key", d / "server.crt"

    if cak.exists() and cac.exists():
        ck, ca = load_key(cak, vt), load_cert(cac)
    else:
        ck, ca = build_ca(pc, t)
        save_key(cak, ck, vt)
        save_cert(cac, ca)
        log.info("pki_ca_created")

    if sk.exists():
        k = load_key(sk, vt)
    else:
        k = new_key()
        save_key(sk, k, vt)

    sv = load_cert(sc) if sc.exists() else None
    if sv is None or sv.not_valid_after_utc - t < RENEW_BEFORE or sv.issuer != ca.subject:
        sv = issue_server_cert(ck, ca, k.public_key(), t)
        save_cert(sc, sv)
        log.info("pki_server_cert_issued")

    return Pki(ca_key=ck, ca_cert=ca, server_key=k, server_cert=sv)


def server_tls_context(pk: Pki, wd: Path, mtls: bool = False) -> ssl.SSLContext:
    cx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    cx.minimum_version = ssl.TLSVersion.TLSv1_2
    cx.set_ciphers(TLS_CIPHERS)
    if mtls:
        cx.verify_mode = ssl.CERT_REQUIRED
        cx.load_verify_locations(cadata=pk.ca_cert.public_bytes(serialization.Encoding.DER))
    pw = secrets.token_bytes(32)
    kp, cp = wd / f"tmp-{secrets.token_hex(8)}.key", wd / f"tmp-{secrets.token_hex(8)}.crt"
    try:
        write_private(
            kp,
            pk.server_key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.BestAvailableEncryption(pw),
            ),
        )
        save_cert(cp, pk.server_cert)
        cx.load_cert_chain(cp, kp, password=pw)
    finally:
        kp.unlink(missing_ok=True)
        cp.unlink(missing_ok=True)
    return cx
