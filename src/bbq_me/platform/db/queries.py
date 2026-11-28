"""Named SQL queries loaded from `.sql` files.

A slice keeps its SQL in `queries.sql` next to its `store.py`:

    -- name: session_by_id
    SELECT id, title FROM sessions WHERE id = :id;

    -- name: insert_session
    INSERT INTO sessions (id, title) VALUES (:id, :title);

Parameters are written `:name` in every dialect. SQLite takes them as they are;
for Postgres they are rewritten to `$1, $2, ...` (casts like `::text` are left
alone). Where the dialects really differ, `queries.postgres.sql` in the same
directory redefines single queries by name.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

type _Dialect = Literal["sqlite", "postgres"]

_NAME = re.compile(r"^--\s*name:\s*([a-z_][a-z0-9_]*)\s*$", re.MULTILINE)
# Strings, quoted identifiers, comments, `::` casts and `:param` placeholders, in
# that order, so a colon inside a string or a cast is never taken for a parameter.
_TOKENS = re.compile(r"""('(?:[^']|'')*')|("(?:[^"]|"")*")|(--[^\n]*)|(::)|(?<![:\w]):([A-Za-z_][A-Za-z0-9_]*)""")


@dataclass(frozen=True)
class Query:
    name: str
    sqlite: str
    postgres: str
    # Parameter names in the order of Postgres' `$n` placeholders.
    postgres_params: tuple[str, ...] = field(default=())

    def sql(self, dialect: _Dialect) -> str:
        return self.sqlite if dialect == "sqlite" else self.postgres


class Queries:
    """The named queries of one `.sql` file, as attributes: `queries.session_by_id`."""

    def __init__(self, queries: dict[str, Query]) -> None:
        self._queries = queries

    def __getattr__(self, name: str) -> Query:
        try:
            return self._queries[name]
        except KeyError:
            raise AttributeError(f"no query named {name!r}") from None

    def __contains__(self, name: str) -> bool:
        return name in self._queries

    def names(self) -> list[str]:
        return sorted(self._queries)


def to_postgres(sql: str) -> tuple[str, tuple[str, ...]]:
    """Rewrite `:name` placeholders to `$n`; the same name reuses its number."""
    order: list[str] = []

    def replace(match: re.Match[str]) -> str:
        param = match.group(5)
        if param is None:
            return match.group(0)
        if param not in order:
            order.append(param)
        return f"${order.index(param) + 1}"

    return _TOKENS.sub(replace, sql), tuple(order)


def parse(text: str) -> dict[str, str]:
    """`-- name: x` blocks of a `.sql` file, by name."""
    parts = _NAME.split(text)
    if parts[0].strip() and not all(line.strip().startswith("--") for line in parts[0].strip().splitlines()):
        raise ValueError("SQL before the first `-- name:` line")
    result: dict[str, str] = {}
    for name, body in zip(parts[1::2], parts[2::2], strict=True):
        if name in result:
            raise ValueError(f"query {name!r} defined twice")
        sql = body.strip().rstrip(";").strip()
        if not sql:
            raise ValueError(f"query {name!r} is empty")
        result[name] = sql
    return result


def build(common: dict[str, str], postgres_overrides: dict[str, str]) -> Queries:
    unknown = set(postgres_overrides) - set(common)
    if unknown:
        raise ValueError(f"postgres overrides for unknown queries: {sorted(unknown)}")
    queries = {}
    for name, sql in common.items():
        postgres, params = to_postgres(postgres_overrides.get(name, sql))
        queries[name] = Query(name=name, sqlite=sql, postgres=postgres, postgres_params=params)
    return Queries(queries)


def load_queries(module_file: str, filename: str = "queries.sql") -> Queries:
    """Load `filename` (and its `.postgres.sql` override file) next to `module_file`."""
    directory = Path(module_file).parent
    common = parse((directory / filename).read_text())
    override_path = directory / filename.replace(".sql", ".postgres.sql")
    overrides = parse(override_path.read_text()) if override_path.exists() else {}
    return build(common, overrides)
