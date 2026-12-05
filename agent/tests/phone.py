import base64
import hashlib
import hmac
import json
import ssl
from typing import Any
from urllib.parse import parse_qs, urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from websockets.asyncio.client import ClientConnection, connect

from deckterity.pairing import PAIR_LABEL


def client_context() -> ssl.SSLContext:
    cx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    cx.minimum_version = ssl.TLSVersion.TLSv1_2
    cx.check_hostname = False
    cx.verify_mode = ssl.CERT_NONE
    return cx


def parse_invite(uri: str) -> dict[str, str]:
    u = urlsplit(uri)
    assert u.scheme == "deckterity"
    assert u.netloc == "pair"
    return {k: v[0] for k, v in parse_qs(u.query, strict_parsing=True).items()}


def b64url_bytes(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


async def open_pinned(
    pt: int, fp: bytes, ph: str = "/pair", cx: ssl.SSLContext | None = None
) -> ClientConnection:
    ws = await connect(f"wss://127.0.0.1:{pt}{ph}", ssl=cx or client_context(), open_timeout=5)
    der = ws.transport.get_extra_info("ssl_object").getpeercert(binary_form=True)
    sp = (
        x509.load_der_x509_certificate(der)
        .public_key()
        .public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    )
    if not hmac.compare_digest(hashlib.sha256(sp).digest(), fp):
        await ws.close()
        raise ssl.SSLError("pin mismatch")
    return ws


class Phone:
    def __init__(self, cv: ec.EllipticCurve | None = None) -> None:
        self.key = ec.generate_private_key(cv or ec.SECP256R1())

    @property
    def spki(self) -> bytes:
        return self.key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )

    def request(
        self, tk: bytes, sf: bytes, nm: str = "Pixel 3", sg: bytes | None = None
    ) -> dict[str, Any]:
        sig = self.key.sign(sg or PAIR_LABEL + tk + sf, ec.ECDSA(hashes.SHA256()))
        return {
            "type": "pair",
            "v": 1,
            "token": base64.urlsafe_b64encode(tk).rstrip(b"=").decode("ascii"),
            "name": nm,
            "spki": base64.b64encode(self.spki).decode("ascii"),
            "sig": base64.b64encode(sig).decode("ascii"),
        }

    async def pair(self, pt: int, fp: bytes, rq: dict[str, Any]) -> list[dict[str, Any]]:
        ws = await open_pinned(pt, fp)
        await ws.send(json.dumps(rq))
        ms = [json.loads(m) async for m in ws]
        return ms
