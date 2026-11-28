"""Feedback: use cases (imperative shell)."""

import asyncio
import secrets

from bbq_me.kernel import NotFound
from bbq_me.platform.events import ChangeFeed, UnitOfWork, now
from bbq_me.slices.feedback import core, store
from bbq_me.slices.feedback.core import Comment, NewComment, Thread


def new_id() -> str:
    return f"c_{secrets.token_hex(4)}"


async def add(uow: UnitOfWork, session_id: str, new: NewComment, actor: str | None = None) -> Comment:
    async with uow() as tx:
        comment, event = core.add(session_id, new_id(), new, now(), actor)
        await store.insert(tx.conn, comment)
        await tx.emit(event)
    return comment


async def reply(uow: UnitOfWork, session_id: str, parent_id: str, body: str) -> Comment:
    async with uow() as tx:
        parent = await store.get(tx.conn, session_id, parent_id)
        if parent is None:
            raise NotFound(f"no comment {parent_id}")
        comment, event = core.reply(parent, new_id(), body, now())
        await store.insert(tx.conn, comment)
        await tx.emit(event)
    return comment


async def resolve(
    uow: UnitOfWork, session_id: str, comment_id: str, resolved: bool, actor: str | None = None
) -> Comment:
    async with uow() as tx:
        comment = await store.get(tx.conn, session_id, comment_id)
        if comment is None:
            raise NotFound(f"no comment {comment_id}")
        updated, event = core.resolve(comment, resolved, now(), actor)
        await store.set_resolved(tx.conn, updated)
        await tx.emit(event)
    return updated


async def take_unread(uow: UnitOfWork, session_id: str, peek: bool = False) -> list[Comment]:
    """The user's comments the agent has not seen yet; marks them read unless `peek`."""
    async with uow() as tx:
        comments = await store.unread(tx.conn, session_id)
        if not peek:
            read_at = now()
            for comment in comments:
                await store.mark_read(tx.conn, comment.id, read_at)
    return comments


async def wait_for_unread(
    uow: UnitOfWork, feed: ChangeFeed, session_id: str, timeout: float, peek: bool = False
) -> list[Comment]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    after = await feed.last_id()
    while True:
        comments = await take_unread(uow, session_id, peek)
        remaining = deadline - loop.time()
        if comments or remaining <= 0:
            return comments
        event = await feed.wait(after, remaining, session_id, ["feedback"])
        if event is not None:
            after = event.id


async def threads(
    uow: UnitOfWork, session_id: str, target: str | None = None, prefix: str | None = None
) -> list[Thread]:
    async with uow() as tx:
        if target:
            comments = await store.for_target(tx.conn, session_id, target)
        elif prefix:
            comments = await store.with_prefix(tx.conn, session_id, prefix)
        else:
            comments = await store.all_comments(tx.conn, session_id)
    return core.threads(comments)
