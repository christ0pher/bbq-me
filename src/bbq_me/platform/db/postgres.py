"""Postgres adapter (asyncpg).

Same contract as the SQLite adapter. Notifications use LISTEN/NOTIFY, so several
server instances on one database see each other's changes (ADR 0003).
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import asyncpg

from bbq_me.platform.db.port import Dialect, Row
from bbq_me.platform.db.queries import Query


def _args(query: Query, params: dict[str, Any]) -> list[Any]:
    missing = [name for name in query.postgres_params if name not in params]
    if missing:
        raise KeyError(f"query {query.name!r} is missing parameters {missing}")
    return [params[name] for name in query.postgres_params]


class PostgresConnection:
    dialect: Dialect = "postgres"

    def __init__(self, conn: asyncpg.Connection) -> None:
        self._conn = conn

    async def fetch_all(self, query: Query, **params: Any) -> list[Row]:
        return [dict(row) for row in await self._conn.fetch(query.postgres, *_args(query, params))]

    async def fetch_one(self, query: Query, **params: Any) -> Row | None:
        row = await self._conn.fetchrow(query.postgres, *_args(query, params))
        return dict(row) if row is not None else None

    async def fetch_value(self, query: Query, **params: Any) -> Any:
        return await self._conn.fetchval(query.postgres, *_args(query, params))

    async def execute(self, query: Query, **params: Any) -> None:
        await self._conn.execute(query.postgres, *_args(query, params))

    async def notify(self, channel: str, payload: str) -> None:
        await self._conn.execute("SELECT pg_notify($1, $2)", channel, payload)


class PostgresDatabase:
    dialect: Dialect = "postgres"

    def __init__(self, pool: asyncpg.Pool, dsn: str, server_settings: dict[str, str]) -> None:
        self._pool = pool
        self._dsn = dsn
        self._server_settings = server_settings

    @classmethod
    async def open(cls, dsn: str, schema: str | None = None) -> PostgresDatabase:
        """`schema` sets the search_path (tests give every test its own schema)."""
        server_settings = {"search_path": schema} if schema else {}
        pool = await asyncpg.create_pool(dsn, min_size=1, max_size=10, server_settings=server_settings)
        return cls(pool, dsn, server_settings)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[PostgresConnection]:
        async with self._pool.acquire() as conn, conn.transaction():
            yield PostgresConnection(conn)

    @asynccontextmanager
    async def listen(self, channel: str) -> AsyncIterator[AsyncIterator[str]]:
        # A dedicated connection: a pooled one would be handed to other work.
        conn: asyncpg.Connection = await asyncpg.connect(self._dsn, server_settings=self._server_settings)
        queue: asyncio.Queue[str] = asyncio.Queue()

        def on_notify(_conn: object, _pid: int, _channel: str, payload: str) -> None:
            queue.put_nowait(payload)

        await conn.add_listener(channel, on_notify)

        async def messages() -> AsyncIterator[str]:
            while True:
                yield await queue.get()

        try:
            yield messages()
        finally:
            await conn.close()

    async def run_script(self, sql: str) -> None:
        """Run several statements (a migration) atomically."""
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(sql)

    async def notify(self, conn: PostgresConnection, channel: str, payload: str) -> None:
        await conn.notify(channel, payload)

    async def close(self) -> None:
        await self._pool.close()
