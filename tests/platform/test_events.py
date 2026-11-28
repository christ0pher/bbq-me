import asyncio

import pytest

from bbq_me.app import migration_sources, open_database
from bbq_me.kernel import Event
from bbq_me.platform.db.migrate import migrate
from bbq_me.platform.events import ChangeFeed, EventBus, StoredEvent, Tx, UnitOfWork


@pytest.fixture
async def platform_parts(database_url: str):
    db = await open_database(database_url)
    await migrate(db, migration_sources([]))
    bus = EventBus()
    feed = ChangeFeed(db, poll_interval=5.0)
    await feed.start()
    yield db, bus, UnitOfWork(db, bus), feed
    await feed.stop()
    await db.close()


async def test_migrations_are_idempotent(database_url: str):
    db = await open_database(database_url)
    try:
        assert await migrate(db, migration_sources([])) == [
            "platform/0001_create_events",
            "platform/0002_event_actor",
        ]
        assert await migrate(db, migration_sources([])) == []
    finally:
        await db.close()


async def test_handlers_run_in_the_same_transaction_and_can_emit(platform_parts):
    _db, bus, uow, feed = platform_parts
    seen: list[str] = []

    async def first(tx: Tx, event: StoredEvent) -> None:
        seen.append(event.kind)
        await tx.emit(Event(kind="b.followed", session_id=event.session_id))

    async def second(tx: Tx, event: StoredEvent) -> None:
        seen.append(event.kind)

    bus.subscribe("a.happened", first)
    bus.subscribe("b.followed", second)
    async with uow() as tx:
        await tx.emit(Event(kind="a.happened", session_id="s1", payload={"x": 1}))

    events = await feed.events_after(0)
    assert seen == ["a.happened", "b.followed"]
    assert [(e.kind, e.payload) for e in events] == [("a.happened", {"x": 1}), ("b.followed", {})]


async def test_an_event_keeps_its_actor(platform_parts):
    _db, _bus, uow, feed = platform_parts
    async with uow() as tx:
        stored = await tx.emit(
            Event(kind="a.happened", session_id="s1", actor="Alice <alice@example.com>"),
            Event(kind="b.followed", session_id="s1"),
        )

    assert [e.actor for e in stored] == ["Alice <alice@example.com>", None]
    assert [e.actor for e in await feed.events_after(0)] == ["Alice <alice@example.com>", None]


async def test_a_failing_handler_rolls_back_the_whole_transaction(platform_parts):
    _db, bus, uow, feed = platform_parts

    async def broken(tx: Tx, event: StoredEvent) -> None:
        raise RuntimeError("boom")

    bus.subscribe("a.happened", broken)
    with pytest.raises(RuntimeError):
        async with uow() as tx:
            await tx.emit(Event(kind="a.happened"))
    assert await feed.events_after(0) == []


async def test_feed_wakes_waiters_on_commit_not_by_polling(platform_parts):
    _db, _bus, uow, feed = platform_parts
    after = await feed.last_id()

    async def emit_later() -> None:
        await asyncio.sleep(0.2)
        async with uow() as tx:
            await tx.emit(Event(kind="other.thing", session_id="s2"))
            await tx.emit(Event(kind="plan.changed", session_id="s1"))

    task = asyncio.create_task(emit_later())
    loop = asyncio.get_running_loop()
    started = loop.time()
    event = await feed.wait(after, timeout=4.0, session_id="s1", topics=["plan"])
    await task
    assert event is not None and event.kind == "plan.changed"
    assert loop.time() - started < 2.0  # poll interval is 5s: this was a notification


async def test_feed_wait_times_out(platform_parts):
    *_, feed = platform_parts
    assert await feed.wait(await feed.last_id(), timeout=0.2) is None
