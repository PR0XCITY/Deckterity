from __future__ import annotations

import base64
import gc
import tkinter
from tkinter import ttk

from deckterity.log import get_logger
from deckterity.pair_window import AskEvent, DoneEvent, PairWindow
from deckterity.qr import render_png

POLL_MS = 150
CLOSE_AFTER_MS = 2500
WRAP_PX = 300

log = get_logger(__name__)


def run_pair_view(pw: PairWindow) -> None:
    try:
        rt = tkinter.Tk()
    except tkinter.TclError:
        log.info("pair_window_unavailable")
        pw.closed()
        return
    PairView(rt, pw)
    rt.mainloop()
    gc.collect()


class PairView:
    def __init__(self, rt: tkinter.Tk, pw: PairWindow) -> None:
        self._root = rt
        self._window = pw
        self._done = False

        rt.title(f"Deckterity - pair a phone with {pw.pc}")
        rt.resizable(False, False)
        rt.protocol("WM_DELETE_WINDOW", self.close)

        fr = ttk.Frame(rt, padding=16)
        fr.pack()
        self._image = tkinter.PhotoImage(data=base64.b64encode(render_png(pw.uri)).decode("ascii"))
        ttk.Label(fr, image=self._image).pack()
        self._message = ttk.Label(
            fr,
            text="Scan this code with the Deckterity app on your phone.",
            wraplength=WRAP_PX,
            justify="center",
            padding=(0, 12, 0, 8),
        )
        self._message.pack()

        self._buttons = ttk.Frame(fr)
        ttk.Button(self._buttons, text="Approve", command=self.approve).pack(side="left", padx=4)
        ttk.Button(self._buttons, text="Deny", command=self.deny).pack(side="left", padx=4)

        rt.attributes("-topmost", True)
        rt.lift()
        rt.focus_force()
        rt.after(POLL_MS, self.poll)

    def poll(self) -> None:
        ev = self._window.next_event()
        if isinstance(ev, AskEvent):
            self.ask(ev)
        elif isinstance(ev, DoneEvent):
            self.done(ev)
            return
        self._root.after(POLL_MS, self.poll)

    def ask(self, ev: AskEvent) -> None:
        self._message.configure(
            text=f"Pair {ev.name}?\n\nOnly approve if the phone shows this code:\n{ev.sas}"
        )
        self._buttons.pack()
        self._root.bell()

    def done(self, ev: DoneEvent) -> None:
        self._done = True
        self._buttons.pack_forget()
        if ev.result is None:
            self._root.destroy()
            return
        self._message.configure(text=f"Paired {ev.result.name}. You can close this window.")
        self._root.after(CLOSE_AFTER_MS, self._root.destroy)

    def approve(self) -> None:
        self._buttons.pack_forget()
        self._message.configure(text="Approved. Finishing on the phone...")
        self._window.answer(True)

    def deny(self) -> None:
        self._window.answer(False)
        self.close()

    def close(self) -> None:
        if not self._done:
            self._window.closed()
        self._root.destroy()
