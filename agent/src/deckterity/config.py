from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from deckterity.protocol import ITEM_ID_RE

ItemKind = Literal["button", "slider", "tile"]
PUBLIC_ITEM_FIELDS = ("id", "kind", "label", "icon", "state", "row", "col", "w", "h")


class DeckItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=ITEM_ID_RE)
    kind: ItemKind
    label: str = Field(min_length=1, max_length=40)
    icon: str | None = Field(default=None, pattern=r"^[a-z_]{1,32}$")
    action: str | None = None
    args: dict[str, Any] = Field(default_factory=dict)
    state: str | None = None
    row: int = Field(ge=0, le=7)
    col: int = Field(ge=0, le=7)
    w: int = Field(default=1, ge=1, le=8)
    h: int = Field(default=1, ge=1, le=8)

    def public(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in PUBLIC_ITEM_FIELDS}


class DeckPage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=ITEM_ID_RE)
    title: str = Field(min_length=1, max_length=40)
    cols: int = Field(ge=1, le=8)
    rows: int = Field(ge=1, le=8)
    items: tuple[DeckItem, ...] = Field(max_length=48)


class Deck(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pages: tuple[DeckPage, ...] = Field(min_length=1, max_length=8)

    def find(self, ii: str) -> DeckItem | None:
        for p in self.pages:
            for i in p.items:
                if i.id == ii:
                    return i
        return None

    def public(self) -> dict[str, Any]:
        return {
            "pages": [
                {
                    "id": p.id,
                    "title": p.title,
                    "cols": p.cols,
                    "rows": p.rows,
                    "items": [i.public() for i in p.items],
                }
                for p in self.pages
            ]
        }


def builtin_deck() -> Deck:
    return Deck(
        pages=(
            DeckPage(
                id="main",
                title="Main",
                cols=4,
                rows=3,
                items=(
                    DeckItem(
                        id="pp",
                        kind="button",
                        label="Play/Pause",
                        icon="play_pause",
                        action="media.play_pause",
                        row=0,
                        col=0,
                    ),
                    DeckItem(
                        id="mic",
                        kind="button",
                        label="Mic",
                        icon="mic",
                        action="mic.toggle",
                        state="audio.mic_muted",
                        row=0,
                        col=1,
                    ),
                    DeckItem(
                        id="vol",
                        kind="slider",
                        label="Volume",
                        action="volume.set",
                        state="audio.master",
                        row=0,
                        col=3,
                        h=3,
                    ),
                ),
            ),
        )
    )
