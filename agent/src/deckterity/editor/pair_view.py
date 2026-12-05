from __future__ import annotations

import base64
import tkinter as tk
from tkinter import ttk

from deckterity.pair_window import AskEvent, DoneEvent, PairWindow
from deckterity.qr import render_png

POLL_MS = 150
CLOSE_AFTER_MS = 2500
WRAP_PX = 320


class PairView:
    def __init__(self, pr: tk.Misc, pw: PairWindow) -> None:
        self._window = pw
        self._done = False
        self._top = tk.Toplevel(pr)

        tp = self._top
        tp.title("Pair a phone")
        tp.resizable(False, False)
        tp.transient(pr.winfo_toplevel())
        tp.protocol("WM_DELETE_WINDOW", self.close)
        tp.bind("<Destroy>", self.on_destroy)

        fr = ttk.Frame(tp, padding=20)
        fr.pack(fill="both", expand=True)
        ttk.Label(fr, text=f"Pair a phone with {pw.pc}", style="Title.TLabel").pack(pady=(0, 12))
        self._image = tk.PhotoImage(data=base64.b64encode(render_png(pw.uri)).decode("ascii"))
        ttk.Label(fr, image=self._image).pack()
        self._message = ttk.Label(
            fr,
            text="Open Deckterity on your phone and scan this code.",
            wraplength=WRAP_PX,
            justify="center",
            padding=(0, 14, 0, 10),
        )
        self._message.pack()

        self._buttons = ttk.Frame(fr)
        ttk.Button(
            self._buttons, text="Approve", style="Accent.TButton", command=self.approve
        ).pack(side="left", padx=4)
        ttk.Button(self._buttons, text="Deny", style="Danger.TButton", command=self.deny).pack(
            side="left", padx=4
        )

        tp.lift()
        tp.focus_force()
        tp.after(POLL_MS, self.poll)

    def poll(self) -> None:
        ev = self._window.next_event()
        if isinstance(ev, AskEvent):
            self.ask(ev)
        elif isinstance(ev, DoneEvent):
            self.done(ev)
            return
        self._top.after(POLL_MS, self.poll)

    def ask(self, ev: AskEvent) -> None:
        self._message.configure(
            text=f"Pair {ev.name}?\n\nOnly approve if the phone shows this code:\n\n{ev.sas}"
        )
        self._buttons.pack()
        self._top.bell()
        self._top.lift()

    def done(self, ev: DoneEvent) -> None:
        self._done = True
        self._buttons.pack_forget()
        if ev.result is None:
            self._top.destroy()
            return
        self._message.configure(text=f"Paired {ev.result.name}.")
        self._top.after(CLOSE_AFTER_MS, self._top.destroy)

    def approve(self) -> None:
        self._buttons.pack_forget()
        self._message.configure(text="Approved. Finishing on the phoneâ€¦")
        self._window.answer(True)

    def deny(self) -> None:
        self._window.answer(False)
        self.close()

    def close(self) -> None:
        self._top.destroy()

    def on_destroy(self, ev: tk.Event[tk.Misc]) -> None:
        if ev.widget is self._top and not self._done:
            self._done = True
            self._window.closed()
