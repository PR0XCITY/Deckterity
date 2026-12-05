import json
import logging
import sys
from pathlib import Path

import pytest

from deckterity.log import configure_logging, get_logger


def read_lines(home: Path) -> list[dict[str, object]]:
    for h in logging.getLogger().handlers:
        h.flush()
    tx = (home / "logs" / "deckterity.log").read_text(encoding="utf-8")
    return [json.loads(ln) for ln in tx.splitlines()]


def test_json_file_output(tmp_path: Path) -> None:
    configure_logging(tmp_path, "info", tty=False)
    get_logger("t").info("pair_started", port=1)
    get_logger("t").debug("hidden")

    ls = read_lines(tmp_path)
    assert len(ls) == 1
    assert ls[0]["event"] == "pair_started"
    assert ls[0]["port"] == 1
    assert ls[0]["level"] == "info"
    assert "timestamp" in ls[0]


def test_secrets_redacted(tmp_path: Path) -> None:
    configure_logging(tmp_path, "info", tty=True)
    get_logger("t").info("x", token="abc", s="typed text", password="pw", ok="fine")

    ln = read_lines(tmp_path)[0]
    assert ln["token"] == "[redacted]"
    assert ln["s"] == "[redacted]"
    assert ln["password"] == "[redacted]"
    assert ln["ok"] == "fine"
    tx = (tmp_path / "logs" / "deckterity.log").read_text(encoding="utf-8")
    assert "abc" not in tx
    assert "typed text" not in tx


def test_reconfigure_replaces_handlers(tmp_path: Path) -> None:
    configure_logging(tmp_path, "info", tty=False)
    configure_logging(tmp_path, "warning", tty=False)
    assert len(logging.getLogger().handlers) == 2
    get_logger("t").info("dropped")
    get_logger("t").warning("kept")
    assert [ln["event"] for ln in read_lines(tmp_path)] == ["kept"]


def test_stdlib_records_are_json(tmp_path: Path) -> None:
    configure_logging(tmp_path, "info", tty=False)
    logging.getLogger("websockets").warning("plain %s", "message")
    assert read_lines(tmp_path)[0]["event"] == "plain message"


def test_windowless_mode_logs_to_file_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stderr", None)
    configure_logging(tmp_path, "info")
    get_logger("t").info("hello_file")
    for h in logging.getLogger().handlers:
        h.flush()
    assert "hello_file" in (tmp_path / "logs" / "deckterity.log").read_text(encoding="utf-8")
    assert all(
        not isinstance(h, logging.StreamHandler) or hasattr(h, "baseFilename")
        for h in logging.getLogger().handlers
    )
