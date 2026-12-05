import json
import secrets
import ssl
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from websockets.asyncio.client import ClientConnection

from deckterity.pki import Pki, cert_fp, issue_client_cert
from deckterity.store import DeviceStore
from tests.phone import client_context, open_pinned


@dataclass(frozen=True)
class Device:
    device_id: str
    key: ec.EllipticCurvePrivateKey
    cert_der: bytes

    def context(self, wd: Path) -> ssl.SSLContext:
        return mtls_context(wd, self.key, self.cert_der)


def mtls_context(wd: Path, k: ec.EllipticCurvePrivateKey, der: bytes) -> ssl.SSLContext:
    cx = client_context()
    n = secrets.token_hex(6)
    kp, cp = wd / f"client-{n}.key", wd / f"client-{n}.crt"
    kp.write_bytes(
        k.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    cp.write_bytes(ssl.DER_cert_to_PEM_cert(der).encode("ascii"))
    cx.load_cert_chain(cp, kp)
    return cx


def enroll(pk: Pki, st: DeviceStore, nm: str = "Phone", stored: bool = True) -> Device:
    k = ec.generate_private_key(ec.SECP256R1())
    di = str(uuid.uuid4())
    der = issue_client_cert(pk, k.public_key(), di).public_bytes(serialization.Encoding.DER)
    if stored:
        st.add(di, nm, cert_fp(der), int(time.time()))
    return Device(di, k, der)


async def open_session(pt: int, pk: Pki, cx: ssl.SSLContext) -> ClientConnection:
    return await open_pinned(pt, pk.server_spki_sha256, "/v1", cx)


async def start_session(
    pt: int, pk: Pki, cx: ssl.SSLContext
) -> tuple[ClientConnection, dict[str, Any]]:
    ws = await open_session(pt, pk, cx)
    await ws.send(json.dumps({"type": "hello", "v": 1, "app": "test"}))
    return ws, json.loads(await ws.recv())


async def request(ws: ClientConnection, ms: dict[str, Any]) -> dict[str, Any]:
    await ws.send(json.dumps(ms))
    r: dict[str, Any] = json.loads(await ws.recv())
    return r
