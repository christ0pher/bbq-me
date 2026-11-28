"""The database port both adapters implement."""

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from typing import Any, Literal, Protocol

from bbq_me.platform.db.queries import Query

type Dialect = Literal["sqlite", "postgres"]
type Row = dict[str, Any]


class Connection(Protocol):
    """One connection inside an open transaction."""

    dialect: Dialect

    async def fetch_all(self, query: Query, **params: Any) -> list[Row]: ...

    async def fetch_one(self, query: Query, **params: Any) -> Row | None: ...

    async def fetch_value(self, query: Query, **params: Any) -> Any: ...

    async def execute(self, query: Query, **params: Any) -> None: ...


class Database(Protocol):
    dialect: Dialect

    def transaction(self) -> AbstractAsyncContextManager[Connection]:
        """A transaction: committed when the block exits normally, rolled back on error."""
        ...

    def listen(self, channel: str) -> AbstractAsyncContextManager[AsyncIterator[str]]:
        """Notifications sent with `notify` on `channel`, after their transaction committed."""
        ...

    async def notify(self, conn: Connection, channel: str, payload: str) -> None:
        """Queue a notification; it is delivered when `conn`'s transaction commits."""
        ...

    async def run_script(self, sql: str) -> None:
        """Run several parameterless statements (a migration) in one transaction."""
        ...

    async def close(self) -> None: ...
