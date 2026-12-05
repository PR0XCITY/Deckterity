import sys

assert sys.platform == "win32"  # noqa: S101

from winrt.windows.devices.radios import Radio, RadioAccessStatus, RadioKind, RadioState

from deckterity.actions.backend import RadioKind as RadioName

KINDS: dict[RadioName, RadioKind] = {"bluetooth": RadioKind.BLUETOOTH, "wifi": RadioKind.WI_FI}
STATE_KEYS: dict[RadioKind, str] = {
    RadioKind.BLUETOOTH: "radio.bluetooth",
    RadioKind.WI_FI: "radio.wifi",
}


async def find_radio(kd: RadioKind) -> Radio:
    if await Radio.request_access_async() != RadioAccessStatus.ALLOWED:
        raise PermissionError("radio access denied")
    for r in await Radio.get_radios_async():
        if r.kind == kd:
            return r
    raise LookupError("radio not found")


async def toggle_radio_async(nm: RadioName) -> None:
    r = await find_radio(KINDS[nm])
    st = RadioState.OFF if r.state == RadioState.ON else RadioState.ON
    if await r.set_state_async(st) != RadioAccessStatus.ALLOWED:
        raise PermissionError("radio change denied")


async def read_radios_async() -> dict[str, bool]:
    out: dict[str, bool] = {}
    for r in await Radio.get_radios_async():
        ky = STATE_KEYS.get(r.kind)
        if ky is not None:
            out[ky] = r.state == RadioState.ON
    return out
