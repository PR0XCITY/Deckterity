import socket

import pytest

from deckterity.discovery import SERVICE_TYPE, Advertiser, build_service_info, instance_name


@pytest.mark.parametrize(
    ("pc", "nm"),
    [("DESKTOP-AB12", "DESKTOP-AB12"), ("my pc.local", "my-pc-local"), ("***", "deckterity")],
)
def test_instance_name(pc: str, nm: str) -> None:
    assert instance_name(pc) == nm


def test_service_info_carries_version_and_short_fp() -> None:
    fp = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789-_abcde"
    si = build_service_info("GAMING-PC", "192.168.1.20", 47821, fp)
    assert si.type == SERVICE_TYPE
    assert si.name == f"GAMING-PC.{SERVICE_TYPE}"
    assert si.port == 47821
    assert si.properties == {b"v": b"1", b"fp": b"AbCdEfGhIjKlMnOp"}
    assert si.addresses == [socket.inet_aton("192.168.1.20")]


async def test_advertiser_registers_and_unregisters() -> None:
    ad = Advertiser("TESTPC", "127.0.0.1", 47821, "x" * 43)
    try:
        await ad.start()
    except OSError as e:
        pytest.skip(f"multicast unavailable: {e}")
    await ad.stop()
    await ad.stop()
