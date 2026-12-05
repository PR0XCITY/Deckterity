import asyncio
import ssl
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from http import HTTPStatus

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.x509.oid import NameOID
from pydantic import ValidationError
from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

from deckterity.actions.backend import Backend
from deckterity.config import Deck
from deckterity.log import get_logger
from deckterity.pki import cert_fp
from deckterity.protocol import (
    AnyClientMessage,
    Click,
    Hello,
    Ping,
    Pointer,
    Press,
    Scroll,
    Slider,
    Text,
    ack,
    error,
    layout,
    parse_client,
    pong,
    state,
    welcome,
)
from deckterity.ratelimit import RateConfig, SessionLimiter, Verdict
from deckterity.state.hub import StateHub, StateValue
from deckterity.store import Device, DeviceStore

SESSION_PATH = "/v1"
CLOSE_POLICY = 1008
CLOSE_TRY_LATER = 1013
CLOSE_REPLACED = 4000

BUCKETS: dict[type, str] = {
    Press: "deck",
    Slider: "deck",
    Pointer: "motion",
    Scroll: "motion",
    Click: "click",
    Text: "text",
    Ping: "control",
    Hello: "control",
}

log = get_logger(__name__)


@dataclass(frozen=True)
class ServerConfig:
    max_sessions: int = 4
    max_frame: int = 4096
    open_timeout_s: float = 5.0
    hello_timeout_s: float = 5.0
    ping_interval_s: float = 10.0
    ping_timeout_s: float = 10.0
    close_timeout_s: float = 2.0
    refresh_s: float = 1.0
    rates: RateConfig = field(default_factory=RateConfig)


@dataclass(eq=False)
class Session:
    device_id: str
    ws: ServerConnection
    remote_input: bool
    limiter: SessionLimiter
    ready: bool = False
    throttled: bool = False
    opened: float = field(default_factory=time.monotonic)


class SessionClosedError(Exception):
    pass


def check_path(cn: ServerConnection, rq: Request) -> Response | None:
    if rq.path != SESSION_PATH:
        return cn.respond(HTTPStatus.NOT_FOUND, "")
    return None


def peer_cert(ws: ServerConnection) -> x509.Certificate | None:
    so = ws.transport.get_extra_info("ssl_object")
    der = so.getpeercert(binary_form=True) if so is not None else None
    return x509.load_der_x509_certificate(der) if der else None


def common_name(c: x509.Certificate) -> str | None:
    at = c.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    return str(at[0].value) if at else None


class SessionServer:
    def __init__(
        self,
        st: DeviceStore,
        dk: Deck,
        be: Backend,
        hb: StateHub | None = None,
        cf: ServerConfig | None = None,
    ) -> None:
        self._store = st
        self._deck = dk
        self._backend = be
        self._hub = hb
        self._cfg = cf or ServerConfig()
        self._hub_task: asyncio.Task[None] | None = None
        self._sessions: dict[str, Session] = {}
        self._server: Server | None = None
        self._refresher: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def live_devices(self) -> list[str]:
        return list(self._sessions)

    async def start(self, h: str, p: int, cx: ssl.SSLContext) -> int:
        self._server = await serve(
            self.handle,
            h,
            p,
            ssl=cx,
            max_size=self._cfg.max_frame,
            open_timeout=self._cfg.open_timeout_s,
            ping_interval=self._cfg.ping_interval_s,
            ping_timeout=self._cfg.ping_timeout_s,
            close_timeout=self._cfg.close_timeout_s,
            process_request=check_path,
        )
        self._refresher = asyncio.create_task(self._refresh_loop())
        if self._hub is not None:
            self._hub.subscribe(self.push_state)
            self._hub_task = asyncio.create_task(self._hub.run())
        pt: int = next(iter(self._server.sockets)).getsockname()[1]
        log.info("server_started", port=pt)
        return pt

    async def wait_closed(self) -> None:
        if self._server is not None:
            await self._server.wait_closed()

    async def close(self) -> None:
        for t in (self._refresher, self._hub_task):
            if t is not None:
                t.cancel()
        self._refresher = self._hub_task = None
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    def authenticate(self, ws: ServerConnection) -> Device | None:
        c = peer_cert(ws)
        if c is None:
            return None
        d = self._store.find_by_fp(cert_fp(c.public_bytes(serialization.Encoding.DER)))
        if d is None or d.revoked or common_name(c) != d.id:
            return None
        return d

    async def handle(self, ws: ServerConnection) -> None:
        d = self.authenticate(ws)
        if d is None:
            log.warning("session_rejected", reason="unknown_device")
            await ws.close(CLOSE_POLICY, "unauthorized")
            return

        ss = self._register(d, ws)
        if ss is None:
            log.warning("session_rejected", device_id=d.id, reason="session_cap")
            await ws.close(CLOSE_TRY_LATER, "busy")
            return

        self._store.touch(d.id, int(time.time()))
        log.info("session_open", device_id=d.id)
        try:
            if await self._hello(ss):
                await self._loop(ss)
        except (ConnectionClosed, SessionClosedError):
            pass
        finally:
            self._unregister(ss)
            log.info(
                "session_closed",
                device_id=d.id,
                code=ws.close_code,
                duration_s=round(time.monotonic() - ss.opened, 3),
            )

    def _register(self, d: Device, ws: ServerConnection) -> Session | None:
        old = self._sessions.get(d.id)
        others = len(self._sessions) - (1 if old else 0)
        if others >= self._cfg.max_sessions:
            return None
        ss = Session(d.id, ws, d.remote_input, SessionLimiter(self._cfg.rates))
        self._sessions[d.id] = ss
        if old is not None:
            log.info("session_replaced", device_id=d.id)
            self._spawn(old.ws.close(CLOSE_REPLACED, "replaced"))
        return ss

    def _live(self, ss: Session) -> bool:
        return self._sessions.get(ss.device_id) is ss

    def _unregister(self, ss: Session) -> None:
        if self._live(ss):
            del self._sessions[ss.device_id]

    async def _hello(self, ss: Session) -> bool:
        try:
            rw = await asyncio.wait_for(ss.ws.recv(), self._cfg.hello_timeout_s)
        except TimeoutError:
            await ss.ws.close(CLOSE_POLICY, "hello timeout")
            return False

        ms = self._parse(rw)
        if not isinstance(ms, Hello):
            await self._send(ss, error("bad_message"))
            await ss.ws.close(CLOSE_POLICY, "hello required")
            return False

        await self._send(ss, welcome(ss.device_id, ss.remote_input, self._deck.public()))
        sn = self._hub.snapshot if self._hub is not None else {}
        if sn:
            await self._send(ss, state(sn))
        ss.ready = True
        return True

    def set_deck(self, dk: Deck) -> None:
        self._deck = dk
        self._broadcast(layout(dk.public()))

    def push_state(self, ch: dict[str, StateValue]) -> None:
        self._broadcast(state(ch))

    def _broadcast(self, tx: str) -> None:
        for ss in list(self._sessions.values()):
            if ss.ready:
                self._spawn(ss.ws.send(tx))

    async def _loop(self, ss: Session) -> None:
        async for rw in ss.ws:
            if not self._live(ss):
                return
            t0 = time.perf_counter()
            ms = self._parse(rw)
            bk = "control" if ms is None else BUCKETS[type(ms)]
            sq = ms.seq if isinstance(ms, Press | Slider) else None

            vd = ss.limiter.check(bk)
            if vd is Verdict.CLOSE:
                log.warning("rate_limited", device_id=ss.device_id, bucket=bk, closed=True)
                await ss.ws.close(CLOSE_POLICY, "rate limited")
                return
            if vd is Verdict.LIMITED:
                if not ss.throttled:
                    log.warning("rate_limited", device_id=ss.device_id, bucket=bk, closed=False)
                ss.throttled = True
                await self._send(ss, error("rate_limited", sq))
                continue
            ss.throttled = False

            if ms is None or isinstance(ms, Hello):
                await self._send(ss, error("bad_message"))
                continue
            await self._dispatch(ss, ms, t0)

    def _parse(self, rw: str | bytes) -> AnyClientMessage | None:
        if not isinstance(rw, str):
            return None
        try:
            return parse_client(rw)
        except ValidationError:
            return None

    async def _dispatch(
        self, ss: Session, ms: Press | Slider | Pointer | Click | Scroll | Text | Ping, t0: float
    ) -> None:
        if isinstance(ms, Ping):
            await self._send(ss, pong(ms.t))
            return
        if isinstance(ms, Press | Slider):
            await self._run_item(ss, ms, t0)
            return
        if not ss.remote_input:
            log.warning("remote_input_forbidden", device_id=ss.device_id, kind=ms.type)
            await self._send(ss, error("forbidden"))
            return
        await self._run_remote(ss, ms)

    async def _run_item(self, ss: Session, ms: Press | Slider, t0: float) -> None:
        fd = self._deck.find(ms.id)
        kd = "button" if isinstance(ms, Press) else "slider"
        it, ba = fd if fd is not None else (None, None)
        if it is None or ba is None or it.kind != kd:
            await self._send(ss, error("unknown_item", ms.seq))
            return

        v = ms.value if isinstance(ms, Slider) else None
        ok = await self._call(ba.run, self._backend, v)
        el = round((time.perf_counter() - t0) * 1000, 3)
        log.info("action", device_id=ss.device_id, item=it.id, action=ba.spec.name, ms=el, ok=ok)
        if ok:
            await self._send(ss, ack(ms.seq, el))
        else:
            await self._send(ss, error("action_failed", ms.seq))

    async def _run_remote(self, ss: Session, ms: Pointer | Click | Scroll | Text) -> None:
        if isinstance(ms, Pointer):
            ok = await self._call(self._backend.pointer, ms.dx, ms.dy)
            log.debug("action", device_id=ss.device_id, kind="pointer", ok=ok)
        elif isinstance(ms, Scroll):
            ok = await self._call(self._backend.scroll, ms.dy)
            log.debug("action", device_id=ss.device_id, kind="scroll", ok=ok)
        elif isinstance(ms, Click):
            ok = await self._call(self._backend.click, ms.b)
            log.info("action", device_id=ss.device_id, kind="click", button=ms.b, ok=ok)
        else:
            ok = await self._call(self._backend.text, ms.s)
            log.info("action", device_id=ss.device_id, kind="text", length=len(ms.s), ok=ok)
        if not ok:
            await self._send(ss, error("action_failed"))

    async def _call(self, fn: Callable[..., None], *ar: object) -> bool:
        try:
            await asyncio.to_thread(fn, *ar)
        except Exception as e:
            log.warning("action_error", error_type=type(e).__name__)
            return False
        return True

    async def _send(self, ss: Session, tx: str) -> None:
        try:
            await ss.ws.send(tx)
        except ConnectionClosed as e:
            raise SessionClosedError from e

    def _spawn(self, cr: Awaitable[None]) -> None:
        t = asyncio.create_task(close_quietly(cr))
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    async def _refresh_loop(self) -> None:
        while True:
            await asyncio.sleep(self._cfg.refresh_s)
            try:
                self.refresh()
            except Exception as e:
                log.error("refresh_failed", error_type=type(e).__name__)

    def refresh(self) -> None:
        if not self._sessions:
            return
        ds = {d.id: d for d in self._store.all()}
        for ss in list(self._sessions.values()):
            d = ds.get(ss.device_id)
            if d is None or d.revoked:
                log.warning("revoked", device_id=ss.device_id, live_session=True)
                self._unregister(ss)
                self._spawn(ss.ws.close(CLOSE_POLICY, "revoked"))
            else:
                ss.remote_input = d.remote_input


async def close_quietly(cr: Awaitable[None]) -> None:
    try:
        await cr
    except ConnectionClosed:
        return
