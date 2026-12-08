import asyncio
import ipaddress
import re
import socket
from collections.abc import Callable

import ifaddr
from zeroconf import IPVersion, ServiceInfo
from zeroconf.asyncio import AsyncZeroconf

from deckterity.log import get_logger

SERVICE_TYPE = "_deckterity._tcp.local."
FP_PREFIX_LEN = 16
INSTANCE_MAX = 40
REFRESH_S = 15.0

log = get_logger(__name__)


def instance_name(pc: str) -> str:
    s = re.sub(r"[^A-Za-z0-9-]", "-", pc).strip("-")[:INSTANCE_MAX]
    return s or "deckterity"


def usable_ip(ip: str) -> bool:
    try:
        a = ipaddress.IPv4Address(ip)
    except ipaddress.AddressValueError:
        return False
    return not (a.is_loopback or a.is_link_local or a.is_unspecified or a.is_multicast)


def ordered_addresses(pr: str, ips: list[str]) -> list[str]:
    out: list[str] = []
    for ip in [pr, *ips]:
        if usable_ip(ip) and ip not in out:
            out.append(ip)
    return out


def local_ipv4() -> list[str]:
    out: list[str] = []
    for ad in ifaddr.get_adapters():
        for ip in ad.ips:
            if ip.is_IPv4 and isinstance(ip.ip, str):
                out.append(ip.ip)
    return out


def build_service_info(pc: str, ips: list[str], pt: int, fp: str) -> ServiceInfo:
    nm = instance_name(pc)
    return ServiceInfo(
        SERVICE_TYPE,
        f"{nm}.{SERVICE_TYPE}",
        port=pt,
        properties={"v": "1", "fp": fp[:FP_PREFIX_LEN]},
        server=f"{nm}.local.",
        addresses=[socket.inet_aton(ip) for ip in ips],
    )


class Advertiser:
    def __init__(self, pc: str, pt: int, fp: str, sc: Callable[[], list[str]]) -> None:
        self._pc = pc
        self._port = pt
        self._fp = fp
        self._scan = sc
        self._ips: list[str] = []
        self._info: ServiceInfo | None = None
        self._zc: AsyncZeroconf | None = None

    @property
    def addresses(self) -> list[str]:
        return list(self._ips)

    async def start(self) -> None:
        ips = self._scan()
        self._ips = ips
        if not ips:
            log.info("discovery_waiting_for_network")
            return
        si = build_service_info(self._pc, ips, self._port, self._fp)
        zc = AsyncZeroconf(ip_version=IPVersion.V4Only, interfaces=ips)
        try:
            await zc.async_register_service(si, allow_name_change=True)
        except BaseException:
            await zc.async_close()
            raise
        self._zc, self._info = zc, si
        log.info("discovery_advertised", service=si.name, port=self._port, addresses=len(ips))

    async def refresh(self) -> bool:
        if self._scan() == self._ips:
            return False
        await self.stop()
        await self.start()
        return True

    async def keep_fresh(self, ev: float = REFRESH_S) -> None:
        while True:
            await asyncio.sleep(ev)
            try:
                await self.refresh()
            except OSError as e:
                log.warning("discovery_refresh_failed", error_type=type(e).__name__)
                self._ips = []

    async def stop(self) -> None:
        zc, si = self._zc, self._info
        self._zc, self._info = None, None
        if zc is None or si is None:
            return
        await zc.async_unregister_service(si)
        await zc.async_close()
