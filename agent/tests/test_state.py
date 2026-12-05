import logging
from typing import Any, ClassVar

import pytest

from deckterity.actions.obs import ObsController
from deckterity.state.hub import (
    HubConfig,
    StateHub,
    StateValue,
    SystemProvider,
    read_system,
)
from deckterity.state.obs import ObsProvider
from tests.conftest import FakeClock


class ScriptedProvider:
    def __init__(self, nm: str, *rs: dict[str, StateValue] | Exception) -> None:
        self.name = nm
        self.results = list(rs)
        self.polls = 0

    async def poll(self) -> dict[str, StateValue]:
        self.polls += 1
        r = self.results.pop(0) if len(self.results) > 1 else self.results[0]
        if isinstance(r, Exception):
            raise r
        return dict(r)


async def test_hub_pushes_only_changes() -> None:
    p = ScriptedProvider(
        "a",
        {"sys.cpu": 5, "sys.ram": 40},
        {"sys.cpu": 5, "sys.ram": 41},
        {"sys.cpu": 5, "sys.ram": 41},
    )
    hb = StateHub([p], HubConfig(clock=FakeClock()))
    seen: list[dict[str, StateValue]] = []
    hb.subscribe(seen.append)

    assert await hb.tick() == {"sys.cpu": 5, "sys.ram": 40}
    assert await hb.tick() == {"sys.ram": 41}
    assert await hb.tick() == {}
    assert seen == [{"sys.cpu": 5, "sys.ram": 40}, {"sys.ram": 41}]
    assert hb.snapshot == {"sys.cpu": 5, "sys.ram": 41}


async def test_unknown_keys_are_dropped() -> None:
    hb = StateHub([ScriptedProvider("a", {"sys.cpu": 1, "secret.key": "x"})])
    assert await hb.tick() == {"sys.cpu": 1}


async def test_failing_provider_disabled_retried_and_keys_absent(
    capsys: pytest.CaptureFixture[str],
) -> None:
    c = FakeClock()
    ok = {"obs.scene": "Live", "obs.recording": False, "obs.streaming": False}
    p = ScriptedProvider("obs", ok, ConnectionError(), ConnectionError(), ok)
    other = ScriptedProvider("sys", {"sys.cpu": 3})
    hb = StateHub([p, other], HubConfig(retry_s=30.0, clock=c))

    await hb.tick()
    assert hb.snapshot["obs.scene"] == "Live"

    ch = await hb.tick()
    assert ch == {"obs.scene": None, "obs.recording": None, "obs.streaming": None}
    assert "obs.scene" not in hb.snapshot
    assert hb.snapshot == {"sys.cpu": 3}

    c.t += 10
    assert await hb.tick() == {}
    assert p.polls == 2

    c.t += 25
    assert await hb.tick() == {}
    assert p.polls == 3

    c.t += 31
    assert await hb.tick() == ok
    assert p.polls == 4

    out = capsys.readouterr().out
    assert out.count("state_provider_disabled") == 1
    assert "state_provider_recovered" in out


async def test_provider_dropping_a_key_reports_removal() -> None:
    p = ScriptedProvider("m", {"media.now": None}, {})
    hb = StateHub([p])
    assert await hb.tick() == {"media.now": None}
    assert "media.now" in hb.snapshot
    assert await hb.tick() == {"media.now": None}
    assert "media.now" not in hb.snapshot


async def test_slow_provider_times_out() -> None:
    import asyncio  # noqa: PLC0415

    class Slow:
        name = "slow"

        async def poll(self) -> dict[str, StateValue]:
            await asyncio.sleep(5)
            return {}

    hb = StateHub([Slow()], HubConfig(poll_timeout_s=0.05))
    assert await hb.tick() == {}


async def test_system_provider_reads_psutil() -> None:
    vs = await SystemProvider().poll()
    assert set(vs) == {"sys.cpu", "sys.ram"}
    assert all(isinstance(v, int) and 0 <= v <= 100 for v in vs.values())
    assert set(read_system()) == {"sys.cpu", "sys.ram"}


class FakeObsClient:
    instances: ClassVar[list["FakeObsClient"]] = []

    def __init__(self, **kw: Any) -> None:
        self.kw = kw
        self.calls: list[tuple[str, tuple[object, ...]]] = []
        self.fail_next = False
        self.closed = False
        FakeObsClient.instances.append(self)

    def __getattr__(self, nm: str) -> Any:
        def call(*ar: object) -> Any:
            if self.fail_next:
                self.fail_next = False
                raise ConnectionError(nm)
            self.calls.append((nm, ar))
            return FakeResponse()

        return call

    def disconnect(self) -> None:
        self.closed = True


class FakeResponse:
    current_program_scene_name = "Gaming"
    output_active = True


def make_obs() -> ObsController:
    FakeObsClient.instances = []
    return ObsController("ws://127.0.0.1:4460", "pw", FakeObsClient)


def test_obs_controller_calls_and_reconnects() -> None:
    ob = make_obs()
    ob.set_scene("Gaming")
    ob.toggle_record()
    c = FakeObsClient.instances[0]
    assert c.kw == {"host": "127.0.0.1", "port": 4460, "password": "pw", "timeout": 3}
    assert c.calls == [("set_current_program_scene", ("Gaming",)), ("toggle_record", ())]

    c.fail_next = True
    with pytest.raises(ConnectionError):
        ob.toggle_stream()
    assert c.closed
    ob.toggle_stream()
    assert len(FakeObsClient.instances) == 2
    assert FakeObsClient.instances[1].calls == [("toggle_stream", ())]


@pytest.mark.parametrize("url", ["http://127.0.0.1:4455", "127.0.0.1:4455", "ws://"])
def test_obs_controller_rejects_bad_url(url: str) -> None:
    with pytest.raises(ValueError, match="OBS_WS_URL"):
        ObsController(url, "", FakeObsClient)


async def test_obs_provider_maps_status() -> None:
    assert await ObsProvider(make_obs()).poll() == {
        "obs.scene": "Gaming",
        "obs.recording": True,
        "obs.streaming": True,
    }


def test_obs_library_logs_are_silenced(capsys: pytest.CaptureFixture[str]) -> None:
    make_obs()
    lg = logging.getLogger("obsws_python.baseclient.ObsClient")
    lg.info("Connecting with parameters: password='hunter2'")
    lg.exception("ConnectionRefusedError")
    cp = capsys.readouterr()
    assert "hunter2" not in cp.out + cp.err
    assert "ConnectionRefusedError" not in cp.out + cp.err
    assert not lg.isEnabledFor(logging.CRITICAL)
