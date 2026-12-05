import base64
import gc
import io
import threading
from typing import TYPE_CHECKING, TextIO

import qrcode
from qrcode.image.pure import PyPNGImage

from deckterity.log import get_logger

if TYPE_CHECKING:
    import tkinter

POLL_MS = 200
WINDOW_JOIN_S = 2.0
PNG_BOX = 8

log = get_logger(__name__)


def build_qr(uri: str) -> qrcode.QRCode:
    q = qrcode.QRCode(border=2, box_size=PNG_BOX, image_factory=PyPNGImage)
    q.add_data(uri)
    q.make(fit=True)
    return q


def render_ascii(uri: str, ou: TextIO) -> None:
    build_qr(uri).print_ascii(out=ou, invert=True)


def render_png(uri: str) -> bytes:
    b = io.BytesIO()
    build_qr(uri).make_image().save(b)
    return b.getvalue()


def show_window(png: bytes, ti: str, ev: threading.Event) -> threading.Thread:
    th = threading.Thread(target=run_window, args=(png, ti, ev), daemon=True)
    th.start()
    return th


def close_window(
    th: threading.Thread | None, ev: threading.Event, tm: float = WINDOW_JOIN_S
) -> None:
    ev.set()
    if th is not None:
        th.join(tm)


def run_window(png: bytes, ti: str, ev: threading.Event) -> None:
    show_until_set(png, ti, ev)
    gc.collect()


def show_until_set(png: bytes, ti: str, ev: threading.Event) -> None:
    import tkinter  # noqa: PLC0415

    try:
        rt = tkinter.Tk()
    except tkinter.TclError:
        log.info("qr_window_unavailable")
        return

    rt.title(ti)
    im = tkinter.PhotoImage(data=base64.b64encode(png).decode("ascii"))
    tkinter.Label(rt, image=im).pack()
    QrWindowPoller(rt, ev).poll()
    rt.mainloop()


class QrWindowPoller:
    def __init__(self, rt: "tkinter.Tk", ev: threading.Event) -> None:
        self._root = rt
        self._event = ev

    def poll(self) -> None:
        if self._event.is_set():
            self._root.destroy()
            return
        self._root.after(POLL_MS, self.poll)
