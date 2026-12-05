import json

import pytest
from pydantic import ValidationError

from deckterity.protocol import (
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
    parse_client,
    pong,
    welcome,
)


@pytest.mark.parametrize(
    ("ms", "cl"),
    [
        ({"type": "hello", "v": 1, "app": "android"}, Hello),
        ({"type": "press", "id": "pp", "seq": 0}, Press),
        ({"type": "slider", "id": "vol", "value": 100, "seq": 3}, Slider),
        ({"type": "pointer", "dx": -200, "dy": 200}, Pointer),
        ({"type": "click", "b": "right"}, Click),
        ({"type": "scroll", "dy": -20}, Scroll),
        ({"type": "text", "s": "x" * 256}, Text),
        ({"type": "ping", "t": 123}, Ping),
    ],
)
def test_valid_messages(ms: dict[str, object], cl: type) -> None:
    assert isinstance(parse_client(json.dumps(ms)), cl)


@pytest.mark.parametrize(
    "ms",
    [
        {"type": "hello", "v": 2, "app": "a"},
        {"type": "hello", "v": 1, "app": "a" * 21},
        {"type": "hello", "v": 1, "app": ""},
        {"type": "press", "id": "pp", "seq": -1},
        {"type": "press", "id": "x" * 33, "seq": 1},
        {"type": "press", "id": "pp", "seq": 2**53},
        {"type": "press", "id": "pp", "seq": "1"},
        {"type": "press", "id": "pp", "seq": 1, "action": "system.lock"},
        {"type": "press", "id": "pp"},
        {"type": "slider", "id": "vol", "value": -1, "seq": 1},
        {"type": "slider", "id": "vol", "value": 101, "seq": 1},
        {"type": "pointer", "dx": 201, "dy": 0},
        {"type": "pointer", "dx": 0, "dy": -201},
        {"type": "pointer", "dx": 1.5, "dy": 0},
        {"type": "click", "b": "middle"},
        {"type": "scroll", "dy": 21},
        {"type": "text", "s": ""},
        {"type": "text", "s": "x" * 257},
        {"type": "ping", "t": -1},
        {"type": "ping", "t": False},
        {"type": "exec", "cmd": "calc"},
        {"id": "pp", "seq": 1},
    ],
)
def test_invalid_messages(ms: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        parse_client(json.dumps(ms))


@pytest.mark.parametrize("rw", ["", "[]", "null", "{", '"press"'])
def test_non_object_payloads(rw: str) -> None:
    with pytest.raises(ValidationError):
        parse_client(rw)


def test_server_messages() -> None:
    assert json.loads(ack(4, 1.5)) == {"type": "ack", "seq": 4, "ms": 1.5}
    assert json.loads(pong(9)) == {"type": "pong", "t": 9}
    assert json.loads(error("forbidden")) == {"type": "error", "code": "forbidden"}
    assert json.loads(error("unknown_item", 3)) == {
        "type": "error",
        "code": "unknown_item",
        "seq": 3,
    }
    assert json.loads(welcome("d", True, {"pages": []})) == {
        "type": "welcome",
        "device_id": "d",
        "caps": {"remote_input": True},
        "layout": {"pages": []},
    }
