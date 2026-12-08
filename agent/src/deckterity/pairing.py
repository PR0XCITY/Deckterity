import asyncio
import base64
import binascii
import hmac
import json
import secrets
import ssl
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Literal
from urllib.parse import quote, urlencode

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

from deckterity.log import get_logger
from deckterity.pki import Pki, cert_fp, is_p256, issue_client_cert, spki_der
from deckterity.sas import compute_sas
from deckterity.store import DeviceStore

PAIR_LABEL = b"deckterity-pair-v1"
PAIR_PATH = "/pair"
MAX_INVITE_HOSTS = 8
TOKEN_BYTES = 16
MAX_FRAME = 4096
OPEN_TIMEOUT_S = 5.0
B64_RE = r"^[A-Za-z0-9+/]+={0,2}$"
URLSAFE_22_RE = r"^[A-Za-z0-9_-]{22}$"
NAME_RE = r"^[A-Za-z0-9 _-]{1,40}$"

Approver = Callable[[str, str], Awaitable[bool]]

log = get_logger(__name__)


class PairRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    type: Literal["pair"]
    v: Literal[1]
    token: str = Field(pattern=URLSAFE_22_RE)
    name: str = Field(pattern=NAME_RE)
    spki: str = Field(min_length=4, max_length=256, pattern=B64_RE)
    sig: str = Field(min_length=4, max_length=160, pattern=B64_RE)


class PairDeniedError(Exception):
    def __init__(self, rs: str) -> None:
        super().__init__(rs)
        self.reason = rs


@dataclass(frozen=True)
class PairResult:
    device_id: str
    name: str


@dataclass(frozen=True)
class PairConfig:
    window_s: float = 120.0
    approve_timeout_s: float = 60.0
    recv_timeout_s: float = 10.0
    max_attempts: int = 3
    clock: Callable[[], float] = field(default=time.monotonic)


def b64url(da: bytes) -> str:
    return base64.urlsafe_b64encode(da).rstrip(b"=").decode("ascii")


def b64url_decode(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def b64decode_strict(s: str) -> bytes:
    try:
        return base64.b64decode(s, validate=True)
    except binascii.Error as e:
        raise PairDeniedError("bad_encoding") from e


@dataclass(frozen=True)
class PairInvite:
    hosts: tuple[str, ...]
    pair_port: int
    main_port: int
    fp: bytes
    token: bytes
    pc_name: str

    def uri(self) -> str:
        qs = urlencode(
            {
                "v": 1,
                "h": ",".join(self.hosts[:MAX_INVITE_HOSTS]),
                "p": self.pair_port,
                "m": self.main_port,
                "fp": b64url(self.fp),
                "t": b64url(self.token),
                "n": self.pc_name,
            },
            safe=",",
            quote_via=quote,
        )
        return f"deckterity://pair?{qs}"


def pair_signed_bytes(tk: bytes, sf: bytes) -> bytes:
    return PAIR_LABEL + tk + sf


def check_path(cn: ServerConnection, rq: Request) -> Response | None:
    if rq.path != PAIR_PATH:
        return cn.respond(HTTPStatus.NOT_FOUND, "")
    return None


class PairingService:
    def __init__(
        self, pk: Pki, st: DeviceStore, ap: Approver, cf: PairConfig | None = None
    ) -> None:
        self.token = secrets.token_bytes(TOKEN_BYTES)
        self._pki = pk
        self._store = st
        self._approve = ap
        self._cfg = cf or PairConfig()
        self._issued = self._cfg.clock()
        self._used = False
        self._attempts = 0
        self._result: PairResult | None = None
        self._done = asyncio.Event()
        self._lock = asyncio.Lock()
        self._server: Server | None = None

    @property
    def done(self) -> bool:
        return self._done.is_set()

    @property
    def attempts(self) -> int:
        return self._attempts

    async def start(self, h: str, p: int, cx: ssl.SSLContext) -> int:
        self._server = await serve(
            self.handle,
            h,
            p,
            ssl=cx,
            max_size=MAX_FRAME,
            open_timeout=OPEN_TIMEOUT_S,
            process_request=check_path,
        )
        pt: int = next(iter(self._server.sockets)).getsockname()[1]
        log.info("pair_started", port=pt, window_s=self._cfg.window_s)
        return pt

    async def wait(self) -> PairResult | None:
        rm = self._cfg.window_s - (self._cfg.clock() - self._issued)
        try:
            await asyncio.wait_for(self._done.wait(), max(rm, 0.0))
        except TimeoutError:
            log.info("pair_expired")
        await self.close()
        return self._result

    async def close(self) -> None:
        self._done.set()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    def check_request(self, rq: PairRequest) -> ec.EllipticCurvePublicKey:
        tk = b64url_decode(rq.token)
        if not hmac.compare_digest(tk, self.token):
            raise PairDeniedError("bad_token")
        if self._used:
            raise PairDeniedError("token_used")
        if self._cfg.clock() - self._issued > self._cfg.window_s:
            raise PairDeniedError("token_expired")

        sp = b64decode_strict(rq.spki)
        try:
            pk = serialization.load_der_public_key(sp)
        except (ValueError, UnsupportedAlgorithm) as e:
            raise PairDeniedError("bad_key") from e
        if not isinstance(pk, ec.EllipticCurvePublicKey) or not is_p256(pk):
            raise PairDeniedError("wrong_curve")
        if spki_der(pk) != sp:
            raise PairDeniedError("bad_key")

        try:
            pk.verify(
                b64decode_strict(rq.sig),
                pair_signed_bytes(tk, self._pki.server_spki_sha256),
                ec.ECDSA(hashes.SHA256()),
            )
        except InvalidSignature as e:
            raise PairDeniedError("bad_sig") from e
        return pk

    async def handle(self, ws: ServerConnection) -> None:
        async with self._lock:
            if self.done:
                await ws.close()
                return
            try:
                rq = await self._read(ws)
                pk = self.check_request(rq)
            except PairDeniedError as e:
                await self._deny(ws, e.reason)
                return
            except ConnectionClosed:
                self._count_failure("closed")
                return

            self._used = True
            await self._confirm(ws, rq, pk)

    async def _read(self, ws: ServerConnection) -> PairRequest:
        try:
            rw = await asyncio.wait_for(ws.recv(), self._cfg.recv_timeout_s)
        except TimeoutError as e:
            raise PairDeniedError("timeout") from e
        if not isinstance(rw, str):
            raise PairDeniedError("bad_message")
        try:
            return PairRequest.model_validate_json(rw)
        except ValidationError as e:
            raise PairDeniedError("bad_message") from e

    async def _confirm(
        self, ws: ServerConnection, rq: PairRequest, pk: ec.EllipticCurvePublicKey
    ) -> None:
        sas = compute_sas(self._pki.server_spki_der, spki_der(pk), self.token)
        try:
            await ws.send(json.dumps({"type": "pair_pending", "sas": sas}))
            ok = await asyncio.wait_for(self._approve(rq.name, sas), self._cfg.approve_timeout_s)
        except TimeoutError:
            ok = False
        except ConnectionClosed:
            self._count_failure("closed")
            self._done.set()
            return

        if not ok:
            await self._deny(ws, "sas_rejected")
            self._done.set()
            return

        di = str(uuid.uuid4())
        der = issue_client_cert(self._pki, pk, di).public_bytes(serialization.Encoding.DER)
        self._store.add(di, rq.name, cert_fp(der), int(time.time()))
        ms = {"type": "pair_ok", "device_id": di, "cert": base64.b64encode(der).decode("ascii")}
        try:
            await ws.send(json.dumps(ms))
            await ws.close()
        except ConnectionClosed:
            self._store.revoke(di)
            log.warning("revoked", device_id=di, reason="pair_ok_undelivered")
            self._done.set()
            return

        self._result = PairResult(device_id=di, name=rq.name)
        log.info("pair_completed", device_id=di, name=rq.name)
        self._done.set()

    async def _deny(self, ws: ServerConnection, rs: str) -> None:
        self._count_failure(rs)
        try:
            await ws.send(json.dumps({"type": "pair_denied"}))
            await ws.close()
        except ConnectionClosed:
            return

    def _count_failure(self, rs: str) -> None:
        self._attempts += 1
        log.warning("pair_denied", reason=rs, attempt=self._attempts)
        if self._attempts >= self._cfg.max_attempts:
            self._done.set()
