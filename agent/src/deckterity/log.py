import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

LOG_FILE = "deckterity.log"
MAX_BYTES = 2_000_000
BACKUPS = 5
SECRET_KEYS = frozenset({"token", "key", "cert", "sig", "spki", "password", "s", "text"})


def drop_secrets(lo: WrappedLogger, mn: str, ed: EventDict) -> EventDict:
    for k in SECRET_KEYS.intersection(ed):
        ed[k] = "[redacted]"
    return ed


def shared_processors() -> list[Processor]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        drop_secrets,
    ]


def build_formatter(rn: Processor) -> structlog.stdlib.ProcessorFormatter:
    return structlog.stdlib.ProcessorFormatter(
        processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, rn],
        foreign_pre_chain=shared_processors(),
    )


def configure_logging(home: Path, level: str, tty: bool | None = None) -> None:
    d = home / "logs"
    d.mkdir(parents=True, exist_ok=True)

    fh = RotatingFileHandler(
        d / LOG_FILE, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8"
    )
    fh.setFormatter(build_formatter(structlog.processors.JSONRenderer()))

    rt = logging.getLogger()
    for h in list(rt.handlers):
        rt.removeHandler(h)
        h.close()
    rt.addHandler(fh)
    if sys.stderr is not None:
        it = sys.stderr.isatty() if tty is None else tty
        rn: Processor = (
            structlog.dev.ConsoleRenderer() if it else structlog.processors.JSONRenderer()
        )
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(build_formatter(rn))
        rt.addHandler(sh)
    rt.setLevel(level.upper())

    structlog.configure(
        processors=[*shared_processors(), structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )


def get_logger(nm: str) -> Any:
    return structlog.stdlib.get_logger(nm)
