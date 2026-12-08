import asyncio
import socket

import pytest

from deckterity import cli
from deckterity.discovery import (
    SERVICE_TYPE,
    Advertiser,
    build_service_info,
    instance_name,
    local_ipv4,
    ordered_addresses,
    usable_ip,
)


@pytest.mark.parametrize(
    ("pc", "nm"),
    [("DESKTOP-AB12", "DESKTOP-AB12"), ("my pc.local", "my-pc-local"), ("***", "deckterity")],
)
def test_instance_name(pc: str, nm: str) -> None:
    assert instance_name(pc) == nm


def test_service_info_carries_version_short_fp_and_every_address() -> None:
    fp = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789-_abcde"
    si = build_service_info("GAMING-PC", ["172.20.184.195", "192.168.137.1"], 47821, fp)
    assert si.type == SERVICE_TYPE
    assert si.name == f"GAMING-PC.{SERVICE_TYPE}"
    assert si.port == 47821
    assert si.properties == {b"v": b"1", b"fp": b"AbCdEfGhIjKlMnOp"}
    assert si.addresses == [socket.inet_aton("172.20.184.195"), socket.inet_aton("192.168.137.1")]


@pytest.mark.parametrize(
    ("ip", "ok"),
    [
        ("192.168.137.1", True),
        ("172.20.184.195", True),
        ("127.0.0.1", False),
        ("169.254.7.184", False),
        ("0.0.0.0", False),
        ("224.0.0.251", False),
        ("not an ip", False),
    ],
)
def test_usable_ip(ip: str, ok: bool) -> None:
    assert usable_ip(ip) is ok


def test_ordered_addresses_put_the_preferred_one_first() -> None:
    ips = ["127.0.0.1", "192.168.137.1", "169.254.1.1", "172.20.184.195", "192.168.137.1"]
    assert ordered_addresses("172.20.184.195", ips) == ["172.20.184.195", "192.168.137.1"]
    assert ordered_addresses("127.0.0.1", ips) == ["192.168.137.1", "172.20.184.195"]


def test_local_ipv4_lists_addresses() -> None:
    assert all(socket.inet_aton(ip) for ip in local_ipv4())


def test_advertised_addresses_respect_a_fixed_bind() -> None:
    assert cli.advertised_addresses("192.168.5.5") == ["192.168.5.5"]
    assert cli.advertised_addresses("127.0.0.1") == []
    assert all(usable_ip(ip) for ip in cli.advertised_addresses("0.0.0.0"))


class Scan:
    def __init__(self, *rs: list[str]) -> None:
        self.results = list(rs)

    def __call__(self) -> list[str]:
        return self.results[0] if len(self.results) == 1 else self.results.pop(0)


async def test_advertiser_waits_for_a_network() -> None:
    ad = Advertiser("TESTPC", 47821, "x" * 43, Scan([]))
    await ad.start()
    assert ad.addresses == []
    assert not await ad.refresh()
    await ad.stop()


async def test_advertiser_follows_address_changes() -> None:
    ad = Advertiser("TESTPC", 47821, "x" * 43, Scan([], ["127.0.0.1"], ["127.0.0.1"]))
    await ad.start()
    try:
        assert await ad.refresh()
    except OSError as e:
        pytest.skip(f"multicast unavailable: {e}")
    assert ad.addresses == ["127.0.0.1"]
    assert not await ad.refresh()
    await ad.stop()
    await ad.stop()


async def test_keep_fresh_survives_errors() -> None:
    class Failing(Advertiser):
        calls = 0

        async def refresh(self) -> bool:
            Failing.calls += 1
            raise OSError

    ad = Failing("TESTPC", 47821, "x" * 43, Scan([]))
    t = asyncio.create_task(ad.keep_fresh(0.01))
    await asyncio.sleep(0.1)
    t.cancel()
    assert Failing.calls >= 2
