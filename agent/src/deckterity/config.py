import asyncio
import shutil
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from deckterity.actions.registry import REGISTRY, ActionSpec, BoundAction
from deckterity.log import get_logger
from deckterity.protocol import ITEM_ID_RE
from deckterity.state.hub import STATE_TYPES

DECK_FILE = "deck.toml"
EXAMPLE_FILE = "config.example.toml"
MAX_CONFIG_BYTES = 256 * 1024
RELOAD_EVENTS = frozenset({"modified", "created", "moved", "closed"})
STATE_FOR_KIND: Mapping[str, frozenset[str]] = {
    "button": frozenset({"bool"}),
    "slider": frozenset({"percent"}),
    "tile": frozenset(STATE_TYPES.values()),
}

ItemKind = Literal["button", "slider", "tile"]
PUBLIC_ITEM_FIELDS = ("id", "kind", "label", "icon", "state", "row", "col", "w", "h")

log = get_logger(__name__)


class ConfigError(Exception):
    def __init__(self, es: list[str]) -> None:
        super().__init__("; ".join(es))
        self.errors = es


class ItemConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    id: str = Field(pattern=ITEM_ID_RE)
    kind: ItemKind
    label: str = Field(min_length=1, max_length=40)
    icon: str | None = Field(default=None, pattern=r"^[a-z_]{1,32}$")
    action: str | None = Field(default=None, max_length=64)
    args: dict[str, Any] = Field(default_factory=dict)
    state: str | None = Field(default=None, max_length=64)
    row: int = Field(ge=0, le=7)
    col: int = Field(ge=0, le=7)
    w: int = Field(default=1, ge=1, le=8)
    h: int = Field(default=1, ge=1, le=8)

    def public(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in PUBLIC_ITEM_FIELDS}


class PageConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    id: str = Field(pattern=ITEM_ID_RE)
    title: str = Field(min_length=1, max_length=40)
    cols: int = Field(ge=1, le=8)
    rows: int = Field(ge=1, le=8)
    item: list[ItemConfig] = Field(default_factory=list, max_length=48)


class DeckConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    page: list[PageConfig] = Field(min_length=1, max_length=8)


@dataclass(frozen=True)
class Deck:
    config: DeckConfig
    bindings: Mapping[str, BoundAction]

    def find(self, ii: str) -> tuple[ItemConfig, BoundAction | None] | None:
        for p in self.config.page:
            for i in p.item:
                if i.id == ii:
                    return i, self.bindings.get(ii)
        return None

    def public(self) -> dict[str, Any]:
        return {
            "pages": [
                {
                    "id": p.id,
                    "title": p.title,
                    "cols": p.cols,
                    "rows": p.rows,
                    "items": [i.public() for i in p.item],
                }
                for p in self.config.page
            ]
        }


def format_errors(e: ValidationError, px: str = "") -> list[str]:
    return [
        f"{px}{'.'.join(str(x) for x in er['loc']) or 'value'}: {er['msg']}"
        for er in e.errors(include_url=False, include_input=False)
    ]


def check_layout(p: PageConfig, es: list[str]) -> None:
    used: dict[tuple[int, int], str] = {}
    for i in p.item:
        if i.row + i.h > p.rows or i.col + i.w > p.cols:
            es.append(f"page {p.id} item {i.id}: outside the {p.cols}x{p.rows} grid")
            continue
        cs = {(r, c) for r in range(i.row, i.row + i.h) for c in range(i.col, i.col + i.w)}
        hit = sorted(cs & used.keys())
        if hit:
            es.append(f"page {p.id} item {i.id}: overlaps item {used[hit[0]]}")
            continue
        used.update(dict.fromkeys(cs, i.id))


def check_state(i: ItemConfig, px: str, es: list[str]) -> None:
    if i.state is None:
        if i.kind == "tile":
            es.append(f"{px}: tile items need a state key")
        return
    st = STATE_TYPES.get(i.state)
    if st is None:
        es.append(f"{px}: unknown state key {i.state!r}")
    elif st not in STATE_FOR_KIND[i.kind]:
        es.append(f"{px}: state {i.state!r} cannot drive a {i.kind}")


def bind_item(i: ItemConfig, px: str, es: list[str]) -> BoundAction | None:
    if i.kind == "tile":
        if i.action is not None or i.args:
            es.append(f"{px}: tile items cannot have an action")
        return None
    if i.action is None:
        es.append(f"{px}: {i.kind} items need an action")
        return None

    sp: ActionSpec | None = REGISTRY.get(i.action)
    if sp is None:
        es.append(f"{px}: unknown action {i.action!r}")
        return None
    if sp.kind != i.kind:
        es.append(f"{px}: action {i.action} is a {sp.kind} action, not a {i.kind}")
        return None
    try:
        return BoundAction(sp, sp.args_model.model_validate(i.args, strict=True))
    except ValidationError as e:
        es.extend(format_errors(e, f"{px} args."))
        return None


def compile_deck(dc: DeckConfig) -> Deck:
    es: list[str] = []
    bs: dict[str, BoundAction] = {}
    pids: set[str] = set()
    iids: set[str] = set()

    for p in dc.page:
        if p.id in pids:
            es.append(f"page {p.id}: duplicate page id")
        pids.add(p.id)
        check_layout(p, es)
        for i in p.item:
            px = f"page {p.id} item {i.id}"
            if i.id in iids:
                es.append(f"{px}: duplicate item id")
            iids.add(i.id)
            check_state(i, px, es)
            ba = bind_item(i, px, es)
            if ba is not None:
                bs[i.id] = ba

    if es:
        raise ConfigError(es)
    return Deck(dc, bs)


def parse_deck(tx: str) -> Deck:
    try:
        rw = tomllib.loads(tx)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError([f"invalid TOML: {e}"]) from e
    try:
        dc = DeckConfig.model_validate(rw, strict=True)
    except ValidationError as e:
        raise ConfigError(format_errors(e)) from e
    return compile_deck(dc)


def load_deck(p: Path) -> Deck:
    try:
        da = p.read_bytes()
    except OSError as e:
        raise ConfigError([f"cannot read {p.name}: {e.strerror}"]) from e
    if len(da) > MAX_CONFIG_BYTES:
        raise ConfigError([f"{p.name} is larger than {MAX_CONFIG_BYTES} bytes"])
    try:
        return parse_deck(da.decode("utf-8"))
    except UnicodeDecodeError as e:
        raise ConfigError([f"{p.name} is not valid UTF-8"]) from e


def example_path() -> Path:
    rs = resources.files("deckterity") / EXAMPLE_FILE
    if rs.is_file():
        return Path(str(rs))
    return Path(__file__).resolve().parents[2] / EXAMPLE_FILE


def ensure_deck_file(home: Path) -> Path:
    p = home / DECK_FILE
    if not p.exists():
        home.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(example_path(), p)
        log.info("config_created", path=p.name)
    return p


class DeckEventHandler(FileSystemEventHandler):
    def __init__(self, tg: Path, fn: Callable[[], None]) -> None:
        self._target = tg
        self._notify = fn

    def on_any_event(self, ev: FileSystemEvent) -> None:
        if ev.is_directory or ev.event_type not in RELOAD_EVENTS:
            return
        ps = {str(ev.src_path), str(getattr(ev, "dest_path", "") or "")}
        if any(x and Path(x).name == self._target.name for x in ps):
            self._notify()


class DeckWatcher:
    def __init__(self, p: Path, fn: Callable[[Deck], None], db: float = 0.3) -> None:
        self._path = p
        self._on_deck = fn
        self._debounce = db
        self._loop: asyncio.AbstractEventLoop | None = None
        self._pending: asyncio.TimerHandle | None = None
        self._observer: Any = None

    def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._observer = Observer()
        self._observer.schedule(
            DeckEventHandler(self._path, self._from_thread), str(self._path.parent)
        )
        self._observer.start()

    def stop(self) -> None:
        if self._pending is not None:
            self._pending.cancel()
        if self._observer is not None:
            self._observer.stop()
            self._observer.join()
            self._observer = None

    def _from_thread(self) -> None:
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._schedule)

    def _schedule(self) -> None:
        if self._pending is not None:
            self._pending.cancel()
        if self._loop is not None:
            self._pending = self._loop.call_later(self._debounce, self.reload)

    def reload(self) -> None:
        self._pending = None
        try:
            dk = load_deck(self._path)
        except ConfigError as e:
            log.error("config_invalid", errors=e.errors)
            return
        log.info("config_reloaded", pages=len(dk.config.page))
        self._on_deck(dk)
