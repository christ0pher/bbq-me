"""SQLite adapter (aiosqlite).

One connection, one transaction at a time: the server is the only writer of a
project's database, and a lock is all the concurrency control SQLite needs.
WAL mode keeps the file readable for `sqlite3` while the server runs.
"""

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import aiosqlite

from bbq_me.platform.db.port import Dialect, Row
from bbq_me.platform.db.queries import Query


class SqliteConnection:
    dialect: Dialect = "sqlite"

    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn
        self.pending_notifications: list[tuple[str, str]] = []

    async def fetch_all(self, query: Query, **params: Any) -> list[Row]:
        async with self._conn.execute(query.sqlite, params) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def fetch_one(self, query: Query, **params: Any) -> Row | None:
        async with self._conn.execute(query.sqlite, params) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row is not None else None

    async def fetch_value(self, query: Query, **params: Any) -> Any:
        async with self._conn.execute(query.sqlite, params) as cursor:
            row = await cursor.fetchone()
            return row[0] if row is not None else None

    async def execute(self, query: Query, **params: Any) -> None:
        await self._conn.execute(query.sqlite, params)


class SqliteDatabase:
    dialect: Dialect = "sqlite"

    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn
        self._lock = asyncio.Lock()
        self._listeners: dict[str, set[asyncio.Queue[str]]] = defaultdict(set)

    @classmethod
    async def open(cls, path: Path | str) -> SqliteDatabase:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(path, isolation_level=None)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA journal_mode = WAL")
        await conn.execute("PRAGMA foreign_keys = ON")
        await conn.execute("PRAGMA busy_timeout = 5000")
        return cls(conn)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[SqliteConnection]:
        async with self._lock:
            connection = SqliteConnection(self._conn)
            # A request cancelled while awaiting BEGIN (a closed tab, an aborted wait) never reaches
            # its ROLLBACK, but aiosqlite's thread still ran the BEGIN: end that orphan first, or the
            # connection stays in a transaction and every later request fails.
            if self._conn.in_transaction:
                await self._conn.execute("ROLLBACK")
            await self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield connection
            except BaseException:
                await self._conn.execute("ROLLBACK")
                raise
            await self._conn.execute("COMMIT")
        for channel, payload in connection.pending_notifications:
            for queue in self._listeners[channel]:
                queue.put_nowait(payload)

    @asynccontextmanager
    async def listen(self, channel: str) -> AsyncIterator[AsyncIterator[str]]:
        queue: asyncio.Queue[str] = asyncio.Queue()
        self._listeners[channel].add(queue)

        async def messages() -> AsyncIterator[str]:
            while True:
                yield await queue.get()

        try:
            yield messages()
        finally:
            self._listeners[channel].discard(queue)

    async def run_script(self, sql: str) -> None:
        """Run several statements (a migration) atomically.

        `executescript` commits any open transaction first, so the script brings
        its own BEGIN/COMMIT instead of running inside `transaction()`.
        """
        async with self._lock:
            try:
                await self._conn.executescript(f"BEGIN IMMEDIATE;\n{sql}\n;\nCOMMIT;")
            except BaseException:
                if self._conn.in_transaction:
                    await self._conn.execute("ROLLBACK")
                raise

    async def notify(self, conn: SqliteConnection, channel: str, payload: str) -> None:
        conn.pending_notifications.append((channel, payload))

    async def close(self) -> None:
        await self._conn.close()
