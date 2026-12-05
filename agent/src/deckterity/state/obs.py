import asyncio

from deckterity.actions.obs import ObsController
from deckterity.state.hub import StateValue

MAX_SCENE_TEXT = 120


class ObsProvider:
    name = "obs"

    def __init__(self, ob: ObsController) -> None:
        self._obs = ob

    async def poll(self) -> dict[str, StateValue]:
        st = await asyncio.to_thread(self._obs.status)
        return {
            "obs.scene": str(st["obs.scene"])[:MAX_SCENE_TEXT],
            "obs.recording": bool(st["obs.recording"]),
            "obs.streaming": bool(st["obs.streaming"]),
        }
