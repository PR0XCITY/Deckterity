import sqlite3
from pathlib import Path

import pytest

from deckterity.store import DeviceStore


def test_add_and_lookup(store: DeviceStore) -> None:
    d = store.add("a1", "Pixel", "ff" * 32, 100)
    assert store.get("a1") == d
    assert store.find_by_fp("ff" * 32) == d
    assert not d.revoked
    assert not d.remote_input
    assert d.last_seen is None


def test_missing_lookups(store: DeviceStore) -> None:
    assert store.get("nope") is None
    assert store.find_by_fp("00") is None
    assert store.all() == []


def test_all_ordered_by_creation(store: DeviceStore) -> None:
    store.add("b", "Two", "02", 200)
    store.add("a", "One", "01", 100)
    assert [d.id for d in store.all()] == ["a", "b"]


def test_cert_fp_unique(store: DeviceStore) -> None:
    store.add("a", "One", "01", 1)
    with pytest.raises(sqlite3.IntegrityError):
        store.add("b", "Two", "01", 2)


def test_revoke(store: DeviceStore) -> None:
    store.add("a", "One", "01", 1)
    assert store.revoke("a")
    d = store.get("a")
    assert d is not None
    assert d.revoked
    assert not store.revoke("missing")


def test_remote_input_grant(store: DeviceStore) -> None:
    store.add("a", "One", "01", 1)
    assert store.set_remote_input("a", True)
    d = store.get("a")
    assert d is not None
    assert d.remote_input
    assert store.set_remote_input("a", False)
    d = store.get("a")
    assert d is not None
    assert not d.remote_input
    assert not store.set_remote_input("missing", True)


def test_remote_input_refused_for_revoked(store: DeviceStore) -> None:
    store.add("a", "One", "01", 1)
    store.revoke("a")
    assert not store.set_remote_input("a", True)


def test_injection_is_inert(store: DeviceStore) -> None:
    store.add("a", "One", "01", 1)
    assert store.get("a' OR '1'='1") is None
    assert not store.revoke("x' OR '1'='1")
    d = store.get("a")
    assert d is not None
    assert not d.revoked


def test_persists_and_uses_wal(tmp_path: Path) -> None:
    p = tmp_path / "sub" / "deckterity.db"
    s = DeviceStore(p)
    s.add("a", "One", "01", 1)
    s.close()

    s = DeviceStore(p)
    assert [d.id for d in s.all()] == ["a"]
    s.close()

    with sqlite3.connect(p) as c:
        assert c.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
