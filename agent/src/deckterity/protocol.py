import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

ITEM_ID_RE = r"^[a-z0-9_]{1,32}$"
MAX_SEQ = 2**53 - 1

ErrorCode = Literal["bad_message", "unknown_item", "forbidden", "rate_limited", "action_failed"]
ItemId = Annotated[str, Field(pattern=ITEM_ID_RE, max_length=32)]
Seq = Annotated[int, Field(ge=0, le=MAX_SEQ)]


class ClientMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Hello(ClientMessage):
    type: Literal["hello"]
    v: Literal[1]
    app: str = Field(min_length=1, max_length=20)


class Press(ClientMessage):
    type: Literal["press"]
    id: ItemId
    seq: Seq


class Slider(ClientMessage):
    type: Literal["slider"]
    id: ItemId
    value: int = Field(ge=0, le=100)
    seq: Seq


class Pointer(ClientMessage):
    type: Literal["pointer"]
    dx: int = Field(ge=-200, le=200)
    dy: int = Field(ge=-200, le=200)


class Click(ClientMessage):
    type: Literal["click"]
    b: Literal["left", "right"]


class Scroll(ClientMessage):
    type: Literal["scroll"]
    dy: int = Field(ge=-20, le=20)


class Text(ClientMessage):
    type: Literal["text"]
    s: str = Field(min_length=1, max_length=256)


class Ping(ClientMessage):
    type: Literal["ping"]
    t: int = Field(ge=0, le=MAX_SEQ)


AnyClientMessage = Annotated[
    Hello | Press | Slider | Pointer | Click | Scroll | Text | Ping,
    Field(discriminator="type"),
]

CLIENT_ADAPTER: TypeAdapter[AnyClientMessage] = TypeAdapter(AnyClientMessage)


def parse_client(rw: str) -> AnyClientMessage:
    return CLIENT_ADAPTER.validate_json(rw, strict=True)


def encode(ms: dict[str, Any]) -> str:
    return json.dumps(ms, separators=(",", ":"))


def welcome(di: str, ri: bool, ly: dict[str, Any]) -> str:
    return encode({"type": "welcome", "device_id": di, "caps": {"remote_input": ri}, "layout": ly})


def ack(sq: int, ms: float) -> str:
    return encode({"type": "ack", "seq": sq, "ms": ms})


def pong(t: int) -> str:
    return encode({"type": "pong", "t": t})


def error(cd: ErrorCode, sq: int | None = None) -> str:
    if sq is None:
        return encode({"type": "error", "code": cd})
    return encode({"type": "error", "code": cd, "seq": sq})


def layout(ly: dict[str, Any]) -> str:
    return encode({"type": "layout", **ly})


def state(vs: dict[str, Any]) -> str:
    return encode({"type": "state", **vs})
