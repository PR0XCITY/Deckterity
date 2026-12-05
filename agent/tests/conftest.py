import asyncio
import logging
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import structlog

from deckterity.pairing import PairConfig, PairingService
from deckterity.pki import Pki, PlainVault, load_or_create_pki, server_tls_context
from deckterity.store import DeviceStore


@pytest.fixture(autouse=True)
def reset_logging() -> Iterator[None]:
    yield
    rt = logging.getLogger()
    for h in list(rt.handlers):
        rt.removeHandler(h)
        h.close()
    structlog.reset_defaults()


class FakeClock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class ScriptedApprover:
    def __init__(self, ok: bool = True, dl: float = 0.0) -> None:
        self.ok = ok
        self.delay = dl
        self.calls: list[tuple[str, str]] = []

    async def __call__(self, nm: str, sas: str) -> bool:
        self.calls.append((nm, sas))
        await asyncio.sleep(self.delay)
        return self.ok


@pytest.fixture(scope="session")
def shared_pki(tmp_path_factory: pytest.TempPathFactory) -> Pki:
    return load_or_create_pki(tmp_path_factory.mktemp("pkihome"), "TESTPC", PlainVault())


@pytest.fixture
def store(tmp_path: Path) -> Iterator[DeviceStore]:
    s = DeviceStore(tmp_path / "deckterity.db")
    yield s
    s.close()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def approver() -> ScriptedApprover:
    return ScriptedApprover()


@pytest.fixture
async def service(
    shared_pki: Pki,
    store: DeviceStore,
    approver: ScriptedApprover,
    clock: FakeClock,
    tmp_path: Path,
) -> AsyncIterator[tuple[PairingService, int]]:
    sv = PairingService(shared_pki, store, approver, PairConfig(approve_timeout_s=2.0, clock=clock))
    pt = await sv.start("127.0.0.1", 0, server_tls_context(shared_pki, tmp_path))
    yield sv, pt
    await sv.close()
