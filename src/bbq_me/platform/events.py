"""Events: the only way slices affect each other (ADR 0002, ADR 0003).

A slice's shell opens a unit of work, changes its own tables and emits events:

    async with uow() as tx:
        ...                                   # own SQL through tx.conn
        await tx.emit(Event(kind="grill.completed", session_id=sid, payload={...}))

`emit` writes the event to the outbox table and runs every handler subscribed to
that kind *in the same transaction* (ADR 0002, decision 34): a phase change
commits together with the grill completion that caused it, or not at all.

Payloads are plain JSON objects. They are the contract between slices; the
consuming slice validates them into its own model, so no slice imports another
slice's types. The contracts are listed in docs/events.md.
"""

import asyncio
import json
import logging
from collections import defaultdict
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from typing import Any

from bbq_me.kernel import Event
from bbq_me.platform.db import Connection, Database, load_queries

CHANNEL = "bbq_me_events"
_MAX_DEPTH = 8
_queries = load_queries(__file__)
log = logging.getLogger(__name__)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class StoredEvent(Event):
    id: int
    created_at: str


type Handler = Callable[["Tx", StoredEvent], Awaitable[None]]


class EventBus:
    """Event kind -> handlers. Slices subscribe at startup, in the composition root."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, kind: str, handler: Handler) -> None:
        self._handlers[kind].append(handler)

    def handlers(self, kind: str) -> list[Handler]:
        return list(self._handlers[kind])


class Tx:
    """An open transaction plus the ability to emit events into it."""

    def __init__(self, db: Database, conn: Connection, bus: EventBus) -> None:
        self.db = db
        self.conn = conn
        self._bus = bus
        self._depth = 0

    async def emit(self, *events: Event) -> list[StoredEvent]:
        stored_events = []
        for event in events:
            created_at = now()
            event_id = await self.conn.fetch_value(
                _queries.insert_event,
                kind=event.kind,
                topic=event.topic,
                session_id=event.session_id,
                payload=json.dumps(event.payload, sort_keys=True),
                actor=event.actor,
                created_at=created_at,
            )
            stored = StoredEvent(**event.model_dump(), id=event_id, created_at=created_at)
            await self.db.notify(self.conn, CHANNEL, str(event_id))
            stored_events.append(stored)
            await self._dispatch(stored)
        return stored_events

    async def _dispatch(self, event: StoredEvent) -> None:
        if self._depth >= _MAX_DEPTH:
            raise RuntimeError(f"event handlers nested deeper than {_MAX_DEPTH} levels at {event.kind}")
        self._depth += 1
        try:
            for handler in self._bus.handlers(event.kind):
                await handler(self, event)
        finally:
            self._depth -= 1


class UnitOfWork:
    def __init__(self, db: Database, bus: EventBus) -> None:
        self.db = db
        self.bus = bus

    @asynccontextmanager
    async def __call__(self) -> AsyncIterator[Tx]:
        async with self.db.transaction() as conn:
            yield Tx(self.db, conn, self.bus)


def _row_to_event(row: dict[str, Any]) -> StoredEvent:
    return StoredEvent(
        id=row["id"],
        kind=row["kind"],
        session_id=row["session_id"],
        payload=json.loads(row["payload"]),
        actor=row["actor"],
        created_at=row["created_at"],
    )


class ChangeFeed:
    """Committed events, for SSE streams and blocking CLI waits.

    One listener per process follows the database's notifications and wakes
    every waiter. Waiters also re-read the outbox every `poll_interval` seconds,
    which covers writers the notifications do not reach (another process on the
    same SQLite file).
    """

    def __init__(self, db: Database, poll_interval: float = 2.0) -> None:
        self._db = db
        self._poll_interval = poll_interval
        self._changed = asyncio.Condition()
        self._version = 0  # bumped on every notification
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        ready = asyncio.Event()
        self._task = asyncio.create_task(self._listen(ready))
        await ready.wait()

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task

    async def _listen(self, ready: asyncio.Event) -> None:
        async with self._db.listen(CHANNEL) as messages:
            ready.set()
            async for _ in messages:
                async with self._changed:
                    self._version += 1
                    self._changed.notify_all()

    async def last_id(self) -> int:
        async with self._db.transaction() as conn:
            return int(await conn.fetch_value(_queries.last_event_id))

    async def events_after(self, after_id: int, session_id: str | None = None, limit: int = 500) -> list[StoredEvent]:
        async with self._db.transaction() as conn:
            rows = await conn.fetch_all(_queries.events_after, after_id=after_id, session_id=session_id, limit=limit)
        return [_row_to_event(row) for row in rows]

    async def _wait_for_change(self, seen_version: int, timeout: float) -> None:
        """Until a notification newer than `seen_version` arrives, at most `timeout` seconds."""
        async with self._changed:
            with suppress(TimeoutError):
                await asyncio.wait_for(self._changed.wait_for(lambda: self._version != seen_version), timeout)

    async def stream(
        self, after_id: int, session_id: str | None = None, topics: Iterable[str] | None = None
    ) -> AsyncIterator[StoredEvent]:
        """Every matching event after `after_id`, forever."""
        wanted = set(topics) if topics else None
        while True:
            # Read the version before querying: a commit between the query and
            # the wait then ends the wait at once instead of being missed.
            seen_version = self._version
            events = await self.events_after(after_id, session_id)
            for event in events:
                after_id = event.id
                if wanted is None or event.topic in wanted:
                    yield event
            if not events:
                await self._wait_for_change(seen_version, self._poll_interval)

    async def wait(
        self,
        after_id: int,
        timeout: float,
        session_id: str | None = None,
        topics: Iterable[str] | None = None,
    ) -> StoredEvent | None:
        """The first matching event after `after_id`, or None after `timeout` seconds."""
        stream = self.stream(after_id, session_id, topics)
        try:
            return await asyncio.wait_for(anext(stream), timeout)
        except TimeoutError:
            return None
        finally:
            await stream.aclose()
