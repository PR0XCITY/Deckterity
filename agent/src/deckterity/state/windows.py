import sys

assert sys.platform == "win32"  # noqa: S101

import asyncio

from pycaw.pycaw import AudioUtilities
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as MediaManager,
)

from deckterity.actions.windows import ensure_com
from deckterity.radios import read_radios_async
from deckterity.state.hub import StateValue

MAX_MEDIA_TEXT = 120


class AudioProvider:
    name = "audio"

    async def poll(self) -> dict[str, StateValue]:
        return await asyncio.to_thread(read_audio)


def read_audio() -> dict[str, StateValue]:
    ensure_com()
    sp = AudioUtilities.GetSpeakers().EndpointVolume
    mc = AudioUtilities.CreateDevice(AudioUtilities.GetMicrophone()).EndpointVolume
    return {
        "audio.master": round(sp.GetMasterVolumeLevelScalar() * 100),
        "audio.mic_muted": bool(mc.GetMute()),
    }


class MediaProvider:
    name = "media"

    def __init__(self) -> None:
        self._manager: MediaManager | None = None

    async def poll(self) -> dict[str, StateValue]:
        if self._manager is None:
            self._manager = await MediaManager.request_async()
        ss = self._manager.get_current_session()
        if ss is None:
            return {"media.now": None}
        pr = await ss.try_get_media_properties_async()
        if pr is None:
            return {"media.now": None}
        return {
            "media.now": {
                "title": str(pr.title or "")[:MAX_MEDIA_TEXT],
                "artist": str(pr.artist or "")[:MAX_MEDIA_TEXT],
            }
        }


class RadioProvider:
    name = "radio"

    async def poll(self) -> dict[str, StateValue]:
        return dict(await read_radios_async())
