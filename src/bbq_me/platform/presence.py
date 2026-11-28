"""Presence: does a browser tab show this session right now? (ADR 0013)

Plumbing, in memory, per server: it knows the tabs of the browser that talks to
this server, which is the browser of the person the agent works for.

A tab is there in one of two ways:

- visible: it holds the session's event stream (`/ui/events?session=...`);
- hidden (another tab in front, a minimised window): htmx pauses the stream, so
  the page says "hidden" when it goes to the background and again once a minute
  (`POST /ui/presence`), and "left" when it is closed or goes elsewhere.

A session counts as watched while a stream is open or a hidden tab said so less
than `hidden_ttl` seconds ago, and for `grace` seconds after the last sign of
either: a reload or a short trip to another page is not a closed tab.
"""

import asyncio
import time
from collections import defaultdict
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress
from typing import Literal

type TabState = Literal["hidden", "visible", "left"]

GRACE_SECONDS = 10.0
HIDDEN_PING_SECONDS = 60.0  # how often a hidden tab says it is still there (the page reads it from its markup)
HIDDEN_TTL_SECONDS = 3 * HIDDEN_PING_SECONDS  # browsers throttle timers of background tabs


class Presence:
    def __init__(
        self,
        grace: float = GRACE_SECONDS,
        hidden_ttl: float = HIDDEN_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.grace = grace
        self.hidden_ttl = hidden_ttl
        self._clock = clock
        self._streams: dict[str, int] = defaultdict(int)
        self._hidden: dict[str, dict[str, float]] = defaultdict(dict)  # session -> tab -> said so until
        self._seen: dict[str, float] = {}  # session -> the last sign of a tab
        self._waiters: dict[str, set[asyncio.Event]] = defaultdict(set)

    def _sign(self, session_id: str) -> None:
        self._seen[session_id] = self._clock()
        for waiter in self._waiters.get(session_id, ()):
            waiter.set()

    @contextmanager
    def stream(self, session_id: str) -> Generator[None]:
        """Around a tab's event stream. Leaving it must not await: the request may be cancelled."""
        self._streams[session_id] += 1
        self._sign(session_id)
        try:
            yield
        finally:
            self._streams[session_id] -= 1
            self._sign(session_id)

    def note(self, session_id: str, tab: str, state: TabState) -> None:
        """What a page said about itself: hidden (still there), visible again, or left."""
        if state == "hidden":
            self._hidden[session_id][tab] = self._clock() + self.hidden_ttl
        else:
            self._hidden[session_id].pop(tab, None)
        self._sign(session_id)

    def _hidden_until(self, session_id: str) -> float | None:
        """When the last hidden tab's word runs out; None when no hidden tab is known."""
        now = self._clock()
        alive = {tab: until for tab, until in self._hidden[session_id].items() if until > now}
        self._hidden[session_id] = alive
        return max(alive.values(), default=None)

    def watched(self, session_id: str) -> bool:
        if self._streams[session_id] > 0 or self._hidden_until(session_id) is not None:
            return True
        seen = self._seen.get(session_id)
        return seen is not None and self._clock() - seen < self.grace

    async def closed(self, session_id: str) -> None:
        """Returns once the last tab that showed the session is gone (and stayed gone for `grace`).

        Only a tab going away ends it: a session nobody has opened yet stays quiet, so a wait
        that starts without a tab does not end at once, again and again.
        """
        signal = asyncio.Event()
        self._waiters[session_id].add(signal)
        try:
            while True:
                await signal.wait()
                signal.clear()
                while self._streams[session_id] == 0:
                    # Nothing more happens: presence runs out with the last hidden tab's word, or the grace.
                    until = max(self._hidden_until(session_id) or 0.0, self._seen[session_id] + self.grace)
                    remaining = until - self._clock()
                    if remaining <= 0:
                        return
                    with suppress(TimeoutError):
                        await asyncio.wait_for(signal.wait(), remaining)
                        signal.clear()
        finally:
            self._waiters[session_id].discard(signal)
            if not self._waiters[session_id]:
                del self._waiters[session_id]
