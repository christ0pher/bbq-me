from pathlib import Path

from bbq_me.platform.db.sqlite import SqliteDatabase


async def test_a_transaction_left_open_by_a_cancelled_request_does_not_block_the_next(tmp_path: Path):
    """A request cancelled while awaiting BEGIN leaves the connection inside a transaction
    (aiosqlite's thread ran the BEGIN, the request never reached its ROLLBACK)."""
    db = await SqliteDatabase.open(tmp_path / "test.db")
    try:
        await db._conn.execute("BEGIN IMMEDIATE")  # the orphan
        await db._conn.execute("CREATE TABLE lost (x INTEGER)")
        async with db.transaction() as conn:
            await conn._conn.execute("CREATE TABLE t (x INTEGER)")
        async with db.transaction() as conn:
            await conn._conn.execute("INSERT INTO t VALUES (1)")
        async with db._conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'") as cursor:
            tables = {row[0] for row in await cursor.fetchall()}
        assert tables == {"t"}  # the orphan's work is rolled back, the next transactions run
    finally:
        await db.close()
