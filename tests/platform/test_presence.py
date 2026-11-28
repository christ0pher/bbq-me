"""Presence: whether a browser tab shows a session (ADR 0013)."""

import asyncio

import pytest

from bbq_me.platform.presence import Presence


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_a_session_is_watched_while_a_tab_holds_its_stream_and_a_moment_longer():
    clock = Clock()
    presence = Presence(grace=10, hidden_ttl=180, clock=clock)
    assert not presence.watched("s_1")  # nobody opened it yet
    with presence.stream("s_1"):
        assert presence.watched("s_1") and not presence.watched("s_2")
        with presence.stream("s_1"):  # a second tab
            pass
        assert presence.watched("s_1")
    clock.now += 9
    assert presence.watched("s_1")  # a reload, a trip to another page and back
    clock.now += 2
    assert not presence.watched("s_1")


def test_a_hidden_tab_is_still_there_while_it_says_so():
    clock = Clock()
    presence = Presence(grace=10, hidden_ttl=180, clock=clock)
    with presence.stream("s_1"):
        pass
    presence.note("s_1", "tab-a", "hidden")  # another tab in front: htmx paused the stream
    clock.now += 170
    assert presence.watched("s_1")
    presence.note("s_1", "tab-a", "hidden")  # its ping, once a minute
    clock.now += 170
    assert presence.watched("s_1")
    clock.now += 20
    assert not presence.watched("s_1")  # no word for too long: discarded, crashed

    presence.note("s_1", "tab-a", "hidden")
    presence.note("s_1", "tab-a", "left")  # closed while in the background
    assert presence.watched("s_1")  # within the grace
    clock.now += 11
    assert not presence.watched("s_1")

    presence.note("s_1", "tab-a", "hidden")
    presence.note("s_1", "tab-a", "visible")  # back in front: the stream reconnects in a moment
    assert presence.watched("s_1")


async def closes(presence: Presence, session_id: str, within: float) -> bool:
    try:
        await asyncio.wait_for(presence.closed(session_id), within)
    except TimeoutError:
        return False
    return True


async def test_closed_returns_when_the_last_tab_is_gone():
    presence = Presence(grace=0.05, hidden_ttl=0.3)
    assert not await closes(presence, "s_1", 0.15)  # never opened: nothing to tell

    waiter = asyncio.create_task(closes(presence, "s_1", 2))
    await asyncio.sleep(0)
    with presence.stream("s_1"), presence.stream("s_1"):
        await asyncio.sleep(0.1)
        assert not waiter.done()  # open: no end
    assert await waiter  # both tabs gone, and stayed gone for the grace


async def test_a_reload_or_a_tab_in_the_background_is_not_closed():
    presence = Presence(grace=0.2, hidden_ttl=0.5)
    waiter = asyncio.create_task(closes(presence, "s_1", 0.45))
    await asyncio.sleep(0)
    with presence.stream("s_1"):
        pass
    await asyncio.sleep(0.05)
    with presence.stream("s_1"):  # the reloaded page connects within the grace
        await asyncio.sleep(0.3)
        presence.note("s_1", "tab-a", "hidden")  # then goes to the background: the stream ends
    await asyncio.sleep(0.25)  # longer than the grace, but the hidden tab said it is there
    assert not await waiter

    gone = asyncio.create_task(closes(presence, "s_1", 2))
    await asyncio.sleep(0)
    presence.note("s_1", "tab-a", "left")
    assert await gone


@pytest.mark.parametrize("state", ["visible", "left"])
async def test_waiters_are_forgotten(state: str):
    presence = Presence(grace=0.01)
    presence.note("s_1", "tab-a", "hidden")
    presence.note("s_1", "tab-a", state)
    assert await closes(presence, "s_1", 0.01) is False  # the sign came before the wait began
    assert presence._waiters == {}
