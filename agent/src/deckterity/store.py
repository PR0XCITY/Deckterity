import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices(
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    cert_fp TEXT UNIQUE NOT NULL,
    created_at INT NOT NULL,
    last_seen INT,
    revoked INT NOT NULL DEFAULT 0,
    remote_input INT NOT NULL DEFAULT 0
)
"""

SELECT_BY_ID = (
    "SELECT id, name, cert_fp, created_at, last_seen, revoked, remote_input "
    "FROM devices WHERE id = ?"
)
SELECT_BY_FP = (
    "SELECT id, name, cert_fp, created_at, last_seen, revoked, remote_input "
    "FROM devices WHERE cert_fp = ?"
)
SELECT_ALL = (
    "SELECT id, name, cert_fp, created_at, last_seen, revoked, remote_input "
    "FROM devices ORDER BY created_at, id"
)


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    cert_fp: str
    created_at: int
    last_seen: int | None
    revoked: bool
    remote_input: bool


def row_to_device(r: sqlite3.Row) -> Device:
    return Device(
        id=r["id"],
        name=r["name"],
        cert_fp=r["cert_fp"],
        created_at=r["created_at"],
        last_seen=r["last_seen"],
        revoked=bool(r["revoked"]),
        remote_input=bool(r["remote_input"]),
    )


class DeviceStore:
    def __init__(self, p: Path) -> None:
        p.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(p, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def add(self, di: str, nm: str, fp: str, ts: int) -> Device:
        with self._lock:
            self._db.execute(
                "INSERT INTO devices (id, name, cert_fp, created_at) VALUES (?, ?, ?, ?)",
                (di, nm, fp, ts),
            )
        return Device(di, nm, fp, ts, None, revoked=False, remote_input=False)

    def get(self, di: str) -> Device | None:
        with self._lock:
            r = self._db.execute(SELECT_BY_ID, (di,)).fetchone()
        return row_to_device(r) if r else None

    def find_by_fp(self, fp: str) -> Device | None:
        with self._lock:
            r = self._db.execute(SELECT_BY_FP, (fp,)).fetchone()
        return row_to_device(r) if r else None

    def all(self) -> list[Device]:
        with self._lock:
            rs = self._db.execute(SELECT_ALL).fetchall()
        return [row_to_device(r) for r in rs]

    def revoke(self, di: str) -> bool:
        with self._lock:
            c = self._db.execute("UPDATE devices SET revoked = 1 WHERE id = ?", (di,))
        return c.rowcount == 1

    def set_remote_input(self, di: str, on: bool) -> bool:
        with self._lock:
            c = self._db.execute(
                "UPDATE devices SET remote_input = ? WHERE id = ? AND revoked = 0",
                (int(on), di),
            )
        return c.rowcount == 1

    def touch(self, di: str, ts: int) -> None:
        with self._lock:
            self._db.execute("UPDATE devices SET last_seen = ? WHERE id = ?", (ts, di))
