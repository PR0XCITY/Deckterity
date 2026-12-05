import threading

from deckterity.qr import close_window, render_png, show_window


def test_window_thread_is_joined_on_close() -> None:
    ev = threading.Event()
    th = show_window(render_png("deckterity://pair?v=1"), "test", ev)
    close_window(th, ev, 5.0)
    assert ev.is_set()
    assert not th.is_alive()


def test_close_without_window() -> None:
    ev = threading.Event()
    close_window(None, ev)
    assert ev.is_set()
