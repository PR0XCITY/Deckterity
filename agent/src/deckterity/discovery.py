import re
import socket

from zeroconf import IPVersion, ServiceInfo
from zeroconf.asyncio import AsyncZeroconf

from deckterity.log import get_logger

SERVICE_TYPE = "_deckterity._tcp.local."
FP_PREFIX_LEN = 16
INSTANCE_MAX = 40

log = get_logger(__name__)


def instance_name(pc: str) -> str:
    s = re.sub(r"[^A-Za-z0-9-]", "-", pc).strip("-")[:INSTANCE_MAX]
    return s or "deckterity"


def build_service_info(pc: str, ip: str, pt: int, fp: str) -> ServiceInfo:
    nm = instance_name(pc)
    return ServiceInfo(
        SERVICE_TYPE,
        f"{nm}.{SERVICE_TYPE}",
        port=pt,
        properties={"v": "1", "fp": fp[:FP_PREFIX_LEN]},
        server=f"{nm}.local.",
        addresses=[socket.inet_aton(ip)],
    )


class Advertiser:
    def __init__(self, pc: str, ip: str, pt: int, fp: str) -> None:
        self._info = build_service_info(pc, ip, pt, fp)
        self._ip = ip
        self._zc: AsyncZeroconf | None = None

    async def start(self) -> None:
        self._zc = AsyncZeroconf(ip_version=IPVersion.V4Only, interfaces=[self._ip])
        await self._zc.async_register_service(self._info, allow_name_change=True)
        log.info("discovery_advertised", service=self._info.name, port=self._info.port)

    async def stop(self) -> None:
        if self._zc is None:
            return
        await self._zc.async_unregister_service(self._info)
        await self._zc.async_close()
        self._zc = None
