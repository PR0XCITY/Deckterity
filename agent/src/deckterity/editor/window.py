from __future__ import annotations

import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any

from deckterity.config import load_deck
from deckterity.editor.catalog import (
    ARG_FIELDS,
    CHOICES,
    CHOICES_BY_KEY,
    ICONS,
    Choice,
    InstalledApps,
    choice_for,
)
from deckterity.editor.model import (
    DeckDraft,
    DraftError,
    ItemDraft,
    ItemEdit,
    PageDraft,
    save_draft,
)
from deckterity.editor.pair_view import PairView
from deckterity.editor.pairing import EditorPairing
from deckterity.scripts import list_scripts

BG = "#0f1115"
PANEL = "#171a21"
CARD = "#222632"
CELL = "#191c24"
ACCENT = "#7c9cff"
TEXT = "#e8eaf0"
MUTED = "#868c9c"
DANGER = "#ff7a7a"
FONT = "Segoe UI"
PAD = 14
GAP = 10
RADIUS = 18
TITLE = "Deckterity deck editor"
MIN_CANVAS = 10
PAIR_POLL_MS = 200
PAIR_JOIN_S = 3.0

ARG_LABELS = {
    "path": "App",
    "app_id": "Store app",
    "combo": "Shortcut (e.g. ctrl+shift+m)",
    "url": "Website (https://â€¦)",
    "scene": "OBS scene name",
    "process": "App process (e.g. spotify.exe)",
    "script": "Script",
}


def choice_title(c: Choice) -> str:
    return f"{c.group}  Â·  {c.title}"


def rounded_points(x0: float, y0: float, x1: float, y1: float, r: float) -> list[float]:
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    return [
        x0 + r,
        y0,
        x1 - r,
        y0,
        x1,
        y0,
        x1,
        y0 + r,
        x1,
        y1 - r,
        x1,
        y1,
        x1 - r,
        y1,
        x0 + r,
        y1,
        x0,
        y1,
        x0,
        y1 - r,
        x0,
        y0 + r,
        x0,
        y0,
    ]


def apply_theme(rt: tk.Tk) -> None:
    st = ttk.Style(rt)
    st.theme_use("clam")
    rt.configure(bg=BG)
    st.configure(".", background=BG, foreground=TEXT, font=(FONT, 10), borderwidth=0)
    st.configure("TFrame", background=BG)
    st.configure("Panel.TFrame", background=PANEL)
    st.configure("TLabel", background=BG, foreground=TEXT)
    st.configure("Panel.TLabel", background=PANEL, foreground=TEXT)
    st.configure("Muted.TLabel", background=PANEL, foreground=MUTED, font=(FONT, 9))
    st.configure("Title.TLabel", background=BG, foreground=TEXT, font=(FONT, 16, "bold"))
    st.configure("Head.TLabel", background=PANEL, foreground=TEXT, font=(FONT, 12, "bold"))
    st.configure("Status.TLabel", background=BG, foreground=MUTED)
    st.configure("TButton", background=CARD, foreground=TEXT, padding=(12, 7), relief="flat")
    st.map("TButton", background=[("active", "#2c3140"), ("disabled", PANEL)])
    st.configure("Accent.TButton", background=ACCENT, foreground="#0b0d12", font=(FONT, 10, "bold"))
    st.map("Accent.TButton", background=[("active", "#9bb3ff")])
    st.configure("Danger.TButton", background=CARD, foreground=DANGER)
    st.map("Danger.TButton", background=[("active", "#3a2a2e")])
    for nm in ("TEntry", "TCombobox", "TSpinbox"):
        st.configure(
            nm,
            fieldbackground=CARD,
            background=CARD,
            foreground=TEXT,
            insertcolor=TEXT,
            arrowcolor=MUTED,
            padding=6,
        )
    st.map("TCombobox", fieldbackground=[("readonly", CARD)], foreground=[("readonly", TEXT)])
    rt.option_add("*TCombobox*Listbox.background", CARD)
    rt.option_add("*TCombobox*Listbox.foreground", TEXT)
    rt.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    rt.option_add("*TCombobox*Listbox.font", (FONT, 10))


class EditorApp:
    def __init__(self, rt: tk.Tk, dp: Path, sd: Path, ia: InstalledApps, pa: EditorPairing) -> None:
        self.root = rt
        self.pairing = pa
        self.deck_path = dp
        self.scripts = sd
        self.apps = ia.exe
        self.store = ia.store
        self.draft = DeckDraft.from_config(load_deck(dp).config)
        self.page_id = self.draft.pages[0].id
        self.selected: str | None = None
        self.target: tuple[int, int] | None = None
        self.dragging: str | None = None
        self.dirty = False
        self.geometry: tuple[float, float, float, float] = (0, 0, 1, 1)

        self.choice_var = tk.StringVar()
        self.label_var = tk.StringVar()
        self.icon_var = tk.StringVar()
        self.arg_var = tk.StringVar()
        self.w_var = tk.IntVar(value=1)
        self.h_var = tk.IntVar(value=1)
        self.page_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Pick a cell to add something, or an item to edit it.")

        rt.title(TITLE)
        rt.geometry("1120x680")
        rt.minsize(900, 560)
        apply_theme(rt)
        self.build()
        self.refresh_pages()
        self.show_form(None)
        rt.protocol("WM_DELETE_WINDOW", self.on_close)
        rt.after(PAIR_POLL_MS, self.poll_pairing)

    def build(self) -> None:
        tp = ttk.Frame(self.root, padding=(PAD, PAD, PAD, 0))
        tp.pack(fill="x")
        ttk.Label(tp, text="Deckterity", style="Title.TLabel").pack(side="left")
        self.page_box = ttk.Combobox(tp, textvariable=self.page_var, state="readonly", width=22)
        self.page_box.pack(side="left", padx=(24, 6))
        self.page_box.bind("<<ComboboxSelected>>", self.on_page_selected)
        ttk.Button(tp, text="New page", command=self.on_add_page).pack(side="left", padx=3)
        ttk.Button(tp, text="Rename", command=self.on_rename_page).pack(side="left", padx=3)
        ttk.Button(tp, text="Move earlier", command=self.on_page_earlier).pack(side="left", padx=3)
        ttk.Button(tp, text="Move later", command=self.on_page_later).pack(side="left", padx=3)
        ttk.Button(tp, text="Grid size", command=self.on_resize_page).pack(side="left", padx=3)
        ttk.Button(
            tp, text="Delete page", style="Danger.TButton", command=self.on_remove_page
        ).pack(side="left", padx=3)
        ttk.Button(tp, text="Save", style="Accent.TButton", command=self.on_save).pack(side="right")
        ttk.Button(tp, text="Pair a phone", command=self.on_pair).pack(side="right", padx=6)

        md = ttk.Frame(self.root, padding=PAD)
        md.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(md, bg=BG, highlightthickness=0, cursor="hand2")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", self.on_resize)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)

        self.form = ttk.Frame(md, style="Panel.TFrame", padding=PAD, width=340)
        self.form.pack(side="right", fill="y", padx=(PAD, 0))
        self.form.pack_propagate(False)

        ttk.Label(
            self.root,
            textvariable=self.status_var,
            style="Status.TLabel",
            padding=(PAD, 0, PAD, PAD),
        ).pack(fill="x")

    def page(self) -> PageDraft:
        return self.draft.page(self.page_id)

    def refresh_pages(self) -> None:
        ts = [p.title for p in self.draft.pages]
        self.page_box.configure(values=ts)
        self.page_var.set(self.page().title)
        self.redraw()

    def redraw(self) -> None:
        cv = self.canvas
        cv.delete("all")
        p = self.page()
        wd, ht = cv.winfo_width(), cv.winfo_height()
        if wd < MIN_CANVAS or ht < MIN_CANVAS:
            return
        cl = min((wd - GAP) / p.cols, (ht - GAP) / p.rows)
        x0 = (wd - cl * p.cols) / 2
        y0 = (ht - cl * p.rows) / 2
        self.geometry = (x0, y0, cl, cl)

        for r in range(p.rows):
            for c in range(p.cols):
                bx = self.cell_box(r, c, 1, 1)
                hi = self.target == (r, c) and self.selected is None
                cv.create_polygon(
                    rounded_points(*bx, RADIUS),
                    smooth=True,
                    fill=CELL,
                    outline=ACCENT if hi else "#262a35",
                    width=2 if hi else 1,
                )
                cv.create_text(
                    (bx[0] + bx[2]) / 2,
                    (bx[1] + bx[3]) / 2,
                    text="+",
                    fill="#3a3f4d",
                    font=(FONT, 18),
                )

        for it in p.items:
            self.draw_item(it)

    def cell_box(self, r: int, c: int, w: int, h: int) -> tuple[float, float, float, float]:
        x0, y0, cw, ch = self.geometry
        return (
            x0 + c * cw + GAP / 2,
            y0 + r * ch + GAP / 2,
            x0 + (c + w) * cw - GAP / 2,
            y0 + (r + h) * ch - GAP / 2,
        )

    def draw_item(self, it: ItemDraft) -> None:
        cv = self.canvas
        bx = self.cell_box(it.row, it.col, it.w, it.h)
        se = it.id == self.selected
        cv.create_polygon(
            rounded_points(*bx, RADIUS),
            smooth=True,
            fill=CARD,
            outline=ACCENT if se else CARD,
            width=2,
        )
        cx, cy = (bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2
        cv.create_text(
            cx, cy - 10, text=it.label, fill=TEXT, font=(FONT, 11, "bold"), width=bx[2] - bx[0] - 16
        )
        ch = choice_for(it.action, it.state)
        cv.create_text(cx, cy + 14, text=ch.title if ch else it.kind, fill=MUTED, font=(FONT, 8))

    def cell_at(self, x: float, y: float) -> tuple[int, int] | None:
        x0, y0, cw, ch = self.geometry
        c, r = int((x - x0) // cw), int((y - y0) // ch)
        p = self.page()
        if 0 <= r < p.rows and 0 <= c < p.cols:
            return r, c
        return None

    def item_at(self, cl: tuple[int, int]) -> ItemDraft | None:
        for it in self.page().items:
            if cl in it.cells():
                return it
        return None

    def on_resize(self, ev: tk.Event[Any]) -> None:
        self.redraw()

    def on_press(self, ev: tk.Event[Any]) -> None:
        cl = self.cell_at(ev.x, ev.y)
        if cl is None:
            return
        it = self.item_at(cl)
        self.dragging = it.id if it else None
        if it is None:
            self.selected = None
            self.target = cl
            self.show_form(None)
        else:
            self.selected = it.id
            self.target = None
            self.show_form(it)
        self.redraw()

    def on_release(self, ev: tk.Event[Any]) -> None:
        dg, self.dragging = self.dragging, None
        cl = self.cell_at(ev.x, ev.y)
        if dg is None or cl is None:
            return
        it = self.draft.item(self.page_id, dg)
        if (it.row, it.col) == cl:
            return
        ot = self.item_at(cl)
        try:
            if ot is not None and ot.id != dg:
                self.draft.swap_items(self.page_id, dg, ot.id)
                self.changed(f"Swapped {it.label} and {ot.label}.")
                return
            self.draft.move_item(self.page_id, dg, cl)
        except DraftError as e:
            self.status(str(e))
            return
        self.changed(f"Moved {it.label}.")

    def clear_form(self) -> None:
        for ch in self.form.winfo_children():
            ch.destroy()

    def show_form(self, it: ItemDraft | None) -> None:
        self.clear_form()
        fm = self.form
        ttk.Label(fm, text="Edit item" if it else "Add to deck", style="Head.TLabel").pack(
            anchor="w"
        )
        if it is None and self.target is None:
            ttk.Label(
                fm,
                text="Click an empty cell to add a button there.",
                style="Muted.TLabel",
                wraplength=300,
            ).pack(anchor="w", pady=(6, 0))
            return

        ch = choice_for(it.action, it.state) if it else CHOICES[0]
        self.choice_var.set(choice_title(ch) if ch else "")
        self.label_var.set(it.label if it else (ch.title if ch else ""))
        self.icon_var.set((it.icon or "") if it else (ch.icon if ch else ""))
        self.w_var.set(it.w if it else 1)
        self.h_var.set(it.h if it else 1)
        self.arg_var.set(self.arg_text(ch, it))

        self.field("What it does")
        cb = ttk.Combobox(
            fm,
            textvariable=self.choice_var,
            state="readonly",
            values=[choice_title(c) for c in CHOICES],
        )
        cb.pack(fill="x")
        cb.bind("<<ComboboxSelected>>", self.on_choice)
        self.field("Label")
        ttk.Entry(fm, textvariable=self.label_var).pack(fill="x")
        self.field("Icon")
        ttk.Combobox(fm, textvariable=self.icon_var, state="readonly", values=list(ICONS)).pack(
            fill="x"
        )

        self.arg_frame = ttk.Frame(fm, style="Panel.TFrame")
        self.arg_frame.pack(fill="x")
        self.show_arg(ch)

        if it is not None:
            self.field("Size (columns x rows)")
            sz = ttk.Frame(fm, style="Panel.TFrame")
            sz.pack(fill="x")
            ttk.Spinbox(sz, from_=1, to=8, textvariable=self.w_var, width=5).pack(side="left")
            ttk.Spinbox(sz, from_=1, to=8, textvariable=self.h_var, width=5).pack(
                side="left", padx=8
            )

        bt = ttk.Frame(fm, style="Panel.TFrame")
        bt.pack(fill="x", side="bottom")
        if it is None:
            ttk.Button(bt, text="Add to deck", style="Accent.TButton", command=self.on_add).pack(
                fill="x"
            )
        else:
            ttk.Button(
                bt, text="Apply changes", style="Accent.TButton", command=self.on_update
            ).pack(fill="x")
            ttk.Button(bt, text="Remove", style="Danger.TButton", command=self.on_remove).pack(
                fill="x", pady=(8, 0)
            )

    def field(self, tx: str, pr: tk.Misc | None = None) -> None:
        ttk.Label(pr or self.form, text=tx, style="Muted.TLabel").pack(anchor="w", pady=(12, 4))

    def arg_text(self, ch: Choice | None, it: ItemDraft | None) -> str:
        if ch is None or ch.arg is None or it is None:
            return ""
        v = it.args.get(ARG_FIELDS[ch.arg], "")
        nm = {"path": self.apps, "app_id": self.store}.get(ch.arg, {})
        for k, pt in nm.items():
            if pt == v:
                return k
        return str(v)

    def selected_choice(self) -> Choice | None:
        for c in CHOICES:
            if choice_title(c) == self.choice_var.get():
                return c
        return None

    def on_choice(self, ev: tk.Event[Any]) -> None:
        ch = self.selected_choice()
        if ch is None:
            return
        self.label_var.set(ch.title)
        self.icon_var.set(ch.icon)
        self.arg_var.set("")
        self.show_arg(ch)

    def show_arg(self, ch: Choice | None) -> None:
        for w in self.arg_frame.winfo_children():
            w.destroy()
        if ch is None or ch.arg is None:
            return
        af = self.arg_frame
        self.field(ARG_LABELS[ch.arg], af)
        if ch.arg == "path":
            ns = sorted({*self.apps, *self.store}, key=str.lower)
            ttk.Combobox(af, textvariable=self.arg_var, values=ns).pack(fill="x")
            ttk.Button(af, text="Browse for an .exeâ€¦", command=self.on_browse).pack(
                fill="x", pady=(6, 0)
            )
        elif ch.arg == "app_id":
            ttk.Combobox(
                af, textvariable=self.arg_var, values=sorted(self.store, key=str.lower)
            ).pack(fill="x")
        elif ch.arg == "script":
            ttk.Combobox(
                af, textvariable=self.arg_var, state="readonly", values=list_scripts(self.scripts)
            ).pack(fill="x")
            ttk.Button(af, text="Open scripts folder", command=self.on_open_scripts).pack(
                fill="x", pady=(6, 0)
            )
            ttk.Label(af, text="Put .ps1, .bat or .cmd files there.", style="Muted.TLabel").pack(
                anchor="w"
            )
        else:
            ttk.Entry(af, textvariable=self.arg_var).pack(fill="x")

    def arg_values(self, ch: Choice) -> dict[str, Any]:
        if ch.arg is None:
            return {}
        v = self.arg_var.get().strip()
        if ch.arg == "path":
            v = self.apps.get(v, v)
        elif ch.arg == "app_id":
            v = self.store.get(v, v)
        return {ARG_FIELDS[ch.arg]: v}

    def effective_choice(self, ch: Choice) -> Choice:
        v = self.arg_var.get().strip()
        if ch.arg == "path" and v in self.store and v not in self.apps:
            return CHOICES_BY_KEY["app.open_store"]
        return ch

    def edit(self, ch: Choice) -> ItemEdit:
        return ItemEdit(self.label_var.get(), self.arg_values(ch), self.icon_var.get() or None)

    def on_browse(self) -> None:
        pt = filedialog.askopenfilename(title="Choose an app", filetypes=[("Programs", "*.exe")])
        if pt:
            self.arg_var.set(str(Path(pt)))

    def on_open_scripts(self) -> None:
        self.scripts.mkdir(parents=True, exist_ok=True)
        os.startfile(self.scripts)  # noqa: S606

    def on_add(self) -> None:
        sc = self.selected_choice()
        if sc is None:
            return
        ch = self.effective_choice(sc)
        try:
            it = self.draft.add_item(self.page_id, ch, self.edit(ch), self.target)
        except DraftError as e:
            self.status(str(e))
            return
        if not self.check_item(it):
            self.draft.remove_item(self.page_id, it.id)
            return
        self.selected, self.target = it.id, None
        self.show_form(it)
        self.changed(f"Added {it.label}. Save to send it to your phone.")

    def on_update(self) -> None:
        sc = self.selected_choice()
        if sc is None or self.selected is None:
            return
        ch = self.effective_choice(sc)
        try:
            it = self.draft.update_item(self.page_id, self.selected, ch, self.edit(ch))
            sz = (self.w_var.get(), self.h_var.get())
            self.draft.move_item(self.page_id, it.id, (it.row, it.col), sz)
        except (DraftError, tk.TclError) as e:
            self.status(str(e))
            return
        if self.check_item(it):
            self.changed(f"Updated {it.label}.")

    def on_remove(self) -> None:
        if self.selected is None:
            return
        self.draft.remove_item(self.page_id, self.selected)
        self.selected = None
        self.show_form(None)
        self.changed("Removed.")

    def check_item(self, it: ItemDraft) -> bool:
        es = [e for e in self.draft.validate() if f"item {it.id}" in e]
        if es:
            self.status(es[0].split(": ", 1)[-1])
            return False
        return True

    def on_page_selected(self, ev: tk.Event[Any]) -> None:
        for p in self.draft.pages:
            if p.title == self.page_var.get():
                self.page_id = p.id
        self.selected, self.target = None, None
        self.show_form(None)
        self.redraw()

    def on_add_page(self) -> None:
        ti = simpledialog.askstring("New page", "Page name:", parent=self.root)
        if not ti:
            return
        try:
            p = self.draft.add_page(ti)
        except DraftError as e:
            self.status(str(e))
            return
        self.page_id = p.id
        self.refresh_pages()
        self.changed(f"Added page {p.title}.")

    def on_rename_page(self) -> None:
        p = self.page()
        ti = simpledialog.askstring(
            "Rename page", "Page name:", initialvalue=p.title, parent=self.root
        )
        if ti and ti.strip():
            p.title = ti.strip()[:40]
            self.refresh_pages()
            self.changed("Renamed page.")

    def on_page_earlier(self) -> None:
        self.move_page(-1)

    def on_page_later(self) -> None:
        self.move_page(1)

    def move_page(self, dl: int) -> None:
        try:
            nx = self.draft.move_page(self.page_id, dl)
        except DraftError as e:
            self.status(str(e))
            return
        self.refresh_pages()
        self.changed(f"Moved {self.page().title} to position {nx + 1}.")

    def on_resize_page(self) -> None:
        p = self.page()
        tx = simpledialog.askstring(
            "Grid size",
            "Columns x rows (e.g. 5x3):",
            initialvalue=f"{p.cols}x{p.rows}",
            parent=self.root,
        )
        if not tx:
            return
        try:
            cs, rs = (int(v) for v in tx.lower().split("x"))
            self.draft.resize_page(p.id, cs, rs)
        except (ValueError, DraftError) as e:
            self.status(str(e) if isinstance(e, DraftError) else "Use the form 5x3.")
            return
        self.refresh_pages()
        self.changed("Resized page.")

    def on_remove_page(self) -> None:
        p = self.page()
        if not messagebox.askyesno(
            "Delete page", f"Delete the page {p.title} and its items?", parent=self.root
        ):
            return
        try:
            self.draft.remove_page(p.id)
        except DraftError as e:
            self.status(str(e))
            return
        self.page_id = self.draft.pages[0].id
        self.selected = None
        self.show_form(None)
        self.refresh_pages()
        self.changed("Deleted page.")

    def on_save(self) -> bool:
        es = save_draft(self.draft, self.deck_path)
        if es:
            messagebox.showerror("Cannot save", "\n".join(es[:8]), parent=self.root)
            return False
        self.dirty = False
        self.root.title(TITLE)
        self.status("Saved. Your phone updates automatically while Deckterity is running.")
        return True

    def on_close(self) -> None:
        if self.dirty:
            an = messagebox.askyesnocancel(
                "Unsaved changes", "Save your changes first?", parent=self.root
            )
            if an is None or (an and not self.on_save()):
                return
        self.root.destroy()

    def on_pair(self) -> None:
        if not self.pairing.start():
            self.status("A pairing window is already open.")
            return
        self.status("Getting the pairing code ready…")

    def poll_pairing(self) -> None:
        pw = self.pairing.next_window()
        if pw is not None:
            PairView(self.root, pw)
            self.status("Scan the code with your phone.")
        er = self.pairing.next_error()
        if er is not None:
            messagebox.showerror(
                "Cannot pair",
                "Pairing could not start. Close any other pairing window and try again.",
                parent=self.root,
            )
            self.status("Pairing could not start.")
        r = self.pairing.next_result()
        if r is not None:
            self.status(f"Paired {r.name}.")
        self.root.after(PAIR_POLL_MS, self.poll_pairing)

    def changed(self, ms: str) -> None:
        self.dirty = True
        self.root.title(f"{TITLE} *")
        self.status(ms)
        self.redraw()

    def status(self, ms: str) -> None:
        self.status_var.set(ms)


def run_editor(dp: Path, sd: Path, ia: InstalledApps, pa: EditorPairing) -> None:
    rt = tk.Tk()
    EditorApp(rt, dp, sd, ia, pa)
    rt.mainloop()
    pa.join(PAIR_JOIN_S)
