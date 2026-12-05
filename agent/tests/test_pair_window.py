import asyncio
import threading

from deckterity.pair_window import AskEvent, DoneEvent, PairWindow
from deckterity.pairing import PairResult


class FakeView:
    def __init__(self) -> None:
        self.opened = threading.Event()
        self.windows: list[PairWindow] = []

    def __call__(self, pw: PairWindow) -> None:
        self.windows.append(pw)
        self.opened.set()


class CancelCounter:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> None:
        self.calls += 1


def shown() -> tuple[PairWindow, FakeView, CancelCounter]:
    vw, cc = FakeView(), CancelCounter()
    pw = PairWindow(vw)
    pw.show("deckterity://pair?x=1", "DESK", cc)
    assert vw.opened.wait(5)
    return pw, vw, cc


async def answered(pw: PairWindow, ok: bool) -> bool:
    ta = asyncio.create_task(pw.approve("Phone", "123 456"))
    await asyncio.sleep(0)
    assert pw.next_event() == AskEvent("Phone", "123 456")
    pw.answer(ok)
    return await ta


async def test_view_gets_invite() -> None:
    pw, vw, _ = shown()
    assert vw.windows == [pw]
    assert pw.uri == "deckterity://pair?x=1"
    assert pw.pc == "DESK"
    assert pw.next_event() is None


async def test_approve_and_deny_from_the_window() -> None:
    pw, _, cc = shown()
    assert await answered(pw, True)
    assert not await answered(pw, False)
    assert cc.calls == 0


async def test_closing_denies_and_cancels() -> None:
    pw, _, cc = shown()
    ta = asyncio.create_task(pw.approve("Phone", "123 456"))
    await asyncio.sleep(0)
    assert pw.next_event() is not None
    pw.closed()
    assert not await ta
    assert cc.calls == 1
    assert not await pw.approve("Other", "000 000")


async def test_closing_after_finish_does_not_cancel() -> None:
    pw, _, cc = shown()
    r = PairResult("dev1", "Phone")
    pw.finish(r)
    assert pw.next_event() == DoneEvent(r)
    pw.closed()
    assert cc.calls == 0


async def test_answer_without_question_is_ignored() -> None:
    pw = PairWindow(FakeView())
    pw.answer(True)
    pw.closed()
    assert pw.next_event() is None
