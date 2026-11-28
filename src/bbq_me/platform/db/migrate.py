"""Plain-SQL migrations, one directory per slice.

`<slice>/migrations/0001_create_sessions.sql` (optionally with a
`0001_create_sessions.postgres.sql` replacing it on Postgres). Versions are
counted per slice, so slices never coordinate numbers with each other.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from bbq_me.platform.db.port import Database
from bbq_me.platform.db.queries import build

_QUERIES = build(
    {
        "create_table": """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                slice TEXT NOT NULL,
                version INTEGER NOT NULL,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL,
                PRIMARY KEY (slice, version)
            )""",
        "applied": "SELECT version FROM schema_migrations WHERE slice = :slice",
    },
    {},
)


@dataclass(frozen=True)
class Migration:
    slice: str
    version: int
    name: str
    sqlite: str
    postgres: str


def discover(slice_name: str, directory: Path) -> list[Migration]:
    migrations = []
    for path in sorted(directory.glob("[0-9][0-9][0-9][0-9]_*.sql")):
        if path.name.endswith(".postgres.sql"):
            continue
        override = path.with_name(path.name.removesuffix(".sql") + ".postgres.sql")
        sql = path.read_text()
        migrations.append(
            Migration(
                slice=slice_name,
                version=int(path.name[:4]),
                name=path.stem,
                sqlite=sql,
                postgres=override.read_text() if override.exists() else sql,
            )
        )
    versions = [m.version for m in migrations]
    if len(set(versions)) != len(versions):
        raise ValueError(f"duplicate migration versions in {directory}")
    return migrations


def _literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


async def migrate(db: Database, sources: dict[str, Path]) -> list[str]:
    """Apply every pending migration of every slice; returns the applied names.

    Each migration and its `schema_migrations` row are one atomic script.
    """
    applied_now: list[str] = []
    async with db.transaction() as conn:
        await conn.execute(_QUERIES.create_table)
    for slice_name, directory in sources.items():
        async with db.transaction() as conn:
            done = {row["version"] for row in await conn.fetch_all(_QUERIES.applied, slice=slice_name)}
        for migration in discover(slice_name, directory):
            if migration.version in done:
                continue
            sql = migration.sqlite if db.dialect == "sqlite" else migration.postgres
            # Literals, not parameters: a script takes none. Values come from file names.
            record = (
                "INSERT INTO schema_migrations (slice, version, name, applied_at) VALUES ("  # noqa: S608
                f"{_literal(slice_name)}, {migration.version}, {_literal(migration.name)}, "
                f"{_literal(datetime.now(UTC).isoformat())})"
            )
            await db.run_script(f"{sql.rstrip().rstrip(';')};\n{record};")
            applied_now.append(f"{slice_name}/{migration.name}")
    return applied_now
