"""Sessions: SQL <-> data objects (imperative shell)."""

from bbq_me.platform.db import Connection, load_queries
from bbq_me.slices.session.core import Session

_q = load_queries(__file__)


async def get(conn: Connection, session_id: str) -> Session | None:
    row = await conn.fetch_one(_q.session_by_id, id=session_id)
    return Session.model_validate(row) if row else None


async def current(conn: Connection, owner: str, project: str | None = None) -> Session | None:
    row = await conn.fetch_one(_q.current_session, owner=owner, project=project)
    return Session.model_validate(row) if row else None


async def recent(conn: Connection, limit: int = 100) -> list[Session]:
    return [Session.model_validate(row) for row in await conn.fetch_all(_q.list_sessions, limit=limit)]


async def insert(conn: Connection, session: Session) -> None:
    await conn.execute(_q.insert_session, **session.model_dump(exclude={"waiting_for", "waiting_by", "open_comments"}))


async def save(conn: Connection, session: Session) -> None:
    await conn.execute(
        _q.update_session,
        id=session.id,
        title=session.title,
        repo_path=session.repo_path,
        branch=session.branch,
        phase=session.phase,
        updated_at=session.updated_at,
    )


async def incomplete(conn: Connection) -> list[Session]:
    """Sessions from before ADR 0011 that still lack their project, owner or home."""
    return [Session.model_validate(row) for row in await conn.fetch_all(_q.incomplete_sessions)]


async def set_project_owner_home(conn: Connection, session: Session) -> None:
    await conn.execute(
        _q.set_project_owner_home, id=session.id, project=session.project, owner=session.owner, home=session.home
    )


async def set_waiting_for(conn: Connection, session: Session) -> None:
    await conn.execute(
        _q.set_waiting_for, id=session.id, waiting_for=session.waiting_for, waiting_by=session.waiting_by
    )


async def add_open_comments(conn: Connection, session_id: str, delta: int) -> None:
    await conn.execute(_q.add_open_comments, id=session_id, delta=delta)
