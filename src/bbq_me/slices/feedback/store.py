"""Feedback: SQL <-> data objects (imperative shell)."""

from bbq_me.platform.db import Connection, load_queries
from bbq_me.slices.feedback.core import Comment

_q = load_queries(__file__)


async def insert(conn: Connection, comment: Comment) -> None:
    await conn.execute(_q.insert_comment, **comment.model_dump())


async def get(conn: Connection, session_id: str, comment_id: str) -> Comment | None:
    row = await conn.fetch_one(_q.comment, id=comment_id, session_id=session_id)
    return Comment.model_validate(row) if row else None


async def all_comments(conn: Connection, session_id: str) -> list[Comment]:
    return [Comment.model_validate(r) for r in await conn.fetch_all(_q.comments, session_id=session_id)]


async def for_target(conn: Connection, session_id: str, target: str) -> list[Comment]:
    rows = await conn.fetch_all(_q.comments_for_target, session_id=session_id, target=target)
    return [Comment.model_validate(r) for r in rows]


async def with_prefix(conn: Connection, session_id: str, prefix: str) -> list[Comment]:
    rows = await conn.fetch_all(_q.comments_with_prefix, session_id=session_id, prefix=prefix)
    return [Comment.model_validate(r) for r in rows]


async def unread(conn: Connection, session_id: str) -> list[Comment]:
    return [Comment.model_validate(r) for r in await conn.fetch_all(_q.unread, session_id=session_id)]


async def mark_read(conn: Connection, comment_id: str, read_at: str) -> None:
    await conn.execute(_q.mark_read, id=comment_id, read_at=read_at)


async def set_resolved(conn: Connection, comment: Comment) -> None:
    await conn.execute(_q.set_resolved, id=comment.id, resolved_at=comment.resolved_at)
