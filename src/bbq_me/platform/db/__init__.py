"""Database port: pure SQL, rows in, rows out. No ORM (ADR 0003).

Slices write their SQL in `queries.sql` files (see `queries.load`) and map rows
to their own frozen Pydantic models in their `store.py`.
"""

from bbq_me.platform.db.port import Connection, Database, Dialect, Row
from bbq_me.platform.db.queries import Queries, Query, load_queries

__all__ = ["Connection", "Database", "Dialect", "Queries", "Query", "Row", "load_queries"]
