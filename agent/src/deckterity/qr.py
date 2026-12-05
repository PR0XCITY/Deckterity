import base64
import io
import threading
from typing import TextIO

import qrcode
from qrcode.image.pure import PyPNGImage

from deckterity.log import get_logger

POLL_MS = 200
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


def show_window(png: bytes, ti: str, ev: threading.Event) -> None:
    threading.Thread(target=run_window, args=(png, ti, ev), daemon=True).start()


def run_window(png: bytes, ti: str, ev: threading.Event) -> None:
    import tkinter  # noqa: PLC0415

    try:
        rt = tkinter.Tk()
    except tkinter.TclError:
        log.info("qr_window_unavailable")
        return

    rt.title(ti)
    im = tkinter.PhotoImage(data=base64.b64encode(png).decode("ascii"))
    tkinter.Label(rt, image=im).pack()

    def poll() -> None:
        if ev.is_set():
            rt.destroy()
            return
        rt.after(POLL_MS, poll)

    poll()
    rt.mainloop()
