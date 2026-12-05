import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomli_w

from deckterity.config import ConfigError, DeckConfig, ItemConfig, PageConfig, parse_deck
from deckterity.editor.catalog import ARG_FIELDS, Choice

MAX_PAGES = 8
MAX_ITEMS = 48
MAX_GRID = 8
SLIDER_HEIGHT = 2
SLUG_RE = re.compile(r"[^a-z0-9]+")


@dataclass
class ItemDraft:
    id: str
    kind: str
    label: str
    row: int
    col: int
    w: int = 1
    h: int = 1
    icon: str | None = None
    action: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    state: str | None = None

    def cells(self) -> set[tuple[int, int]]:
        return {
            (r, c)
            for r in range(self.row, self.row + self.h)
            for c in range(self.col, self.col + self.w)
        }

    def to_toml(self) -> dict[str, Any]:
        out: dict[str, Any] = {"id": self.id, "kind": self.kind, "label": self.label}
        for k, v in (("icon", self.icon), ("action", self.action), ("state", self.state)):
            if v is not None:
                out[k] = v
        if self.args:
            out["args"] = dict(self.args)
        out.update({"row": self.row, "col": self.col})
        if self.w != 1:
            out["w"] = self.w
        if self.h != 1:
            out["h"] = self.h
        return out

    @classmethod
    def from_config(cls, i: ItemConfig) -> "ItemDraft":
        return cls(
            id=i.id,
            kind=i.kind,
            label=i.label,
            row=i.row,
            col=i.col,
            w=i.w,
            h=i.h,
            icon=i.icon,
            action=i.action,
            args=dict(i.args),
            state=i.state,
        )


@dataclass
class PageDraft:
    id: str
    title: str
    cols: int = 4
    rows: int = 3
    items: list[ItemDraft] = field(default_factory=list)

    def occupied(self, *sk: str) -> set[tuple[int, int]]:
        out: set[tuple[int, int]] = set()
        for i in self.items:
            if i.id not in sk:
                out |= i.cells()
        return out

    def inside(self, r: int, c: int, w: int, h: int) -> bool:
        return r >= 0 and c >= 0 and r + h <= self.rows and c + w <= self.cols

    def fits(self, r: int, c: int, w: int, h: int, *sk: str) -> bool:
        if not self.inside(r, c, w, h):
            return False
        return not rect(r, c, w, h) & self.occupied(*sk)

    def free_cell(self, w: int = 1, h: int = 1) -> tuple[int, int] | None:
        for r in range(self.rows):
            for c in range(self.cols):
                if self.fits(r, c, w, h):
                    return r, c
        return None

    def item(self, ii: str) -> ItemDraft | None:
        for i in self.items:
            if i.id == ii:
                return i
        return None

    def to_toml(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "cols": self.cols,
            "rows": self.rows,
            "item": [i.to_toml() for i in self.items],
        }


class DraftError(ValueError):
    pass


@dataclass(frozen=True)
class ItemEdit:
    label: str
    args: dict[str, Any]
    icon: str | None = None


def place(
    p: PageDraft, at: tuple[int, int] | None, sz: tuple[int, int]
) -> tuple[tuple[int, int], tuple[int, int]] | None:
    w, h = sz
    if at is not None and p.fits(at[0], at[1], w, h):
        return at, sz
    fc = p.free_cell(w, h)
    return (fc, sz) if fc is not None else None


@dataclass
class DeckDraft:
    pages: list[PageDraft]

    @classmethod
    def from_config(cls, dc: DeckConfig) -> "DeckDraft":
        return cls([page_from_config(p) for p in dc.page])

    def ids(self) -> set[str]:
        return {i.id for p in self.pages for i in p.items}

    def unique_id(self, bs: str, ex: set[str]) -> str:
        sl = SLUG_RE.sub("_", bs.lower()).strip("_")[:24] or "item"
        if sl[0].isdigit():
            sl = f"i_{sl}"[:24]
        if sl not in ex:
            return sl
        n = 2
        while f"{sl}_{n}" in ex:
            n += 1
        return f"{sl}_{n}"

    def page(self, pi: str) -> PageDraft:
        for p in self.pages:
            if p.id == pi:
                return p
        raise DraftError(f"no page {pi!r}")

    def add_page(self, ti: str) -> PageDraft:
        if len(self.pages) >= MAX_PAGES:
            raise DraftError(f"a deck has at most {MAX_PAGES} pages")
        p = PageDraft(self.unique_id(ti, {p.id for p in self.pages}), ti.strip()[:40] or "Page")
        self.pages.append(p)
        return p

    def remove_page(self, pi: str) -> None:
        if len(self.pages) == 1:
            raise DraftError("a deck needs at least one page")
        self.pages.remove(self.page(pi))

    def move_page(self, pi: str, dl: int) -> int:
        p = self.page(pi)
        ix = self.pages.index(p)
        nx = ix + dl
        if not 0 <= nx < len(self.pages):
            raise DraftError("the page is already at that end")
        self.pages.insert(nx, self.pages.pop(ix))
        return nx

    def resize_page(self, pi: str, cs: int, rs: int) -> None:
        if not (1 <= cs <= MAX_GRID and 1 <= rs <= MAX_GRID):
            raise DraftError(f"pages are 1 to {MAX_GRID} cells each way")
        p = self.page(pi)
        for i in p.items:
            if i.row + i.h > rs or i.col + i.w > cs:
                raise DraftError(f"{i.label} would fall outside a {cs}x{rs} grid")
        p.cols, p.rows = cs, rs

    def add_item(
        self, pi: str, ch: Choice, ed: ItemEdit, at: tuple[int, int] | None = None
    ) -> ItemDraft:
        p = self.page(pi)
        if len(p.items) >= MAX_ITEMS:
            raise DraftError(f"a page has at most {MAX_ITEMS} items")
        sz = (1, SLIDER_HEIGHT) if ch.kind == "slider" and p.rows >= SLIDER_HEIGHT else (1, 1)
        ps = place(p, at, sz) or place(p, at, (1, 1))
        if ps is None:
            raise DraftError("this page is full")
        (r, c), (w, h) = ps
        it = ItemDraft(
            id=self.unique_id(ed.label or ch.title, self.ids()),
            kind=ch.kind,
            label=ed.label.strip()[:40] or ch.title,
            row=r,
            col=c,
            w=w,
            h=h,
            icon=ed.icon or ch.icon,
            action=ch.action,
            args=build_args(ch, ed.args),
            state=ch.state,
        )
        p.items.append(it)
        return it

    def update_item(self, pi: str, ii: str, ch: Choice, ed: ItemEdit) -> ItemDraft:
        it = self.item(pi, ii)
        it.kind, it.action, it.state = ch.kind, ch.action, ch.state
        it.label = ed.label.strip()[:40] or ch.title
        it.icon = ed.icon or ch.icon
        it.args = build_args(ch, ed.args)
        return it

    def move_item(
        self, pi: str, ii: str, at: tuple[int, int], sz: tuple[int, int] | None = None
    ) -> None:
        p = self.page(pi)
        it = self.item(pi, ii)
        w, h = sz or (it.w, it.h)
        if not p.fits(at[0], at[1], w, h, ii):
            raise DraftError("that spot is taken or outside the grid")
        it.row, it.col, it.w, it.h = at[0], at[1], w, h

    def swap_items(self, pi: str, ia: str, ib: str) -> None:
        p = self.page(pi)
        a, b = self.item(pi, ia), self.item(pi, ib)
        if a is b:
            return
        ra = rect(b.row, b.col, a.w, a.h)
        rb = rect(a.row, a.col, b.w, b.h)
        ok = (
            p.inside(b.row, b.col, a.w, a.h)
            and p.inside(a.row, a.col, b.w, b.h)
            and not ra & rb
            and not (ra | rb) & p.occupied(ia, ib)
        )
        if not ok:
            raise DraftError(f"{a.label} and {b.label} cannot swap, their sizes do not fit")
        a.row, a.col, b.row, b.col = b.row, b.col, a.row, a.col

    def remove_item(self, pi: str, ii: str) -> None:
        p = self.page(pi)
        p.items.remove(self.item(pi, ii))

    def item(self, pi: str, ii: str) -> ItemDraft:
        it = self.page(pi).item(ii)
        if it is None:
            raise DraftError(f"no item {ii!r}")
        return it

    def to_toml_text(self) -> str:
        return tomli_w.dumps({"page": [p.to_toml() for p in self.pages]})

    def validate(self) -> list[str]:
        try:
            parse_deck(self.to_toml_text())
        except ConfigError as e:
            return e.errors
        return []


def rect(r: int, c: int, w: int, h: int) -> set[tuple[int, int]]:
    return {(y, x) for y in range(r, r + h) for x in range(c, c + w)}


def page_from_config(p: PageConfig) -> PageDraft:
    return PageDraft(p.id, p.title, p.cols, p.rows, [ItemDraft.from_config(i) for i in p.item])


def build_args(ch: Choice, ar: dict[str, Any]) -> dict[str, Any]:
    if ch.arg is None:
        return {}
    fd = ARG_FIELDS[ch.arg]
    v = ar.get(fd)
    return {fd: v.strip() if isinstance(v, str) else v}


def save_draft(dr: DeckDraft, pt: Path) -> list[str]:
    es = dr.validate()
    if es:
        return es
    tp = pt.with_name(f".{pt.name}.tmp")
    tp.write_text(dr.to_toml_text(), encoding="utf-8", newline="\n")
    os.replace(tp, pt)
    return []
