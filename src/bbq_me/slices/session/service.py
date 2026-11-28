"""Sessions: use cases (imperative shell). Load -> decide (core) -> save + emit, in one transaction."""

import asyncio
import secrets
from collections.abc import Callable
from pathlib import Path

from bbq_me.kernel import NotFound
from bbq_me.platform.events import StoredEvent, Tx, UnitOfWork, now
from bbq_me.slices.session import core, store
from bbq_me.slices.session.core import Session, StartSession, UpdateSession


def new_id() -> str:
    return f"s_{secrets.token_hex(4)}"


async def _load(tx: Tx, session_id: str) -> Session:
    session = await store.get(tx.conn, session_id)
    if session is None:
        raise NotFound(f"no session {session_id}")
    return session


async def start(uow: UnitOfWork, command: StartSession, owner: str | None = None, home: str | None = None) -> Session:
    async with uow() as tx:
        session, event = core.start(command, new_id(), now(), owner, home)
        await store.insert(tx.conn, session)
        await tx.emit(event)
    return session


async def update(uow: UnitOfWork, session_id: str, command: UpdateSession) -> Session:
    async with uow() as tx:
        session, event = core.update(await _load(tx, session_id), command, now())
        await store.save(tx.conn, session)
        await tx.emit(event)
    return session


async def close(uow: UnitOfWork, session_id: str) -> Session:
    async with uow() as tx:
        session, event = core.close(await _load(tx, session_id), now())
        await store.save(tx.conn, session)
        await tx.emit(event)
    return session


async def backfill(uow: UnitOfWork, remote_of: Callable[[Path], str | None], owner: str, home: str) -> int:
    """Give sessions from before ADR 0011 their project, owner and home; how many changed.

    Only this server's database is touched, so its person and home are the right
    ones; the remote comes from the session's repository when it is still there.
    """
    async with uow() as tx:
        incomplete = await store.incomplete(tx.conn)
    remotes = {s.repo_path: await asyncio.to_thread(remote_of, Path(s.repo_path)) for s in incomplete}
    changed = 0
    async with uow() as tx:
        for session in incomplete:
            filled = core.backfill(session, remotes[session.repo_path], owner, home)
            if filled is not None:
                await store.set_project_owner_home(tx.conn, filled)
                changed += 1
    return changed


async def get(uow: UnitOfWork, session_id: str) -> Session:
    async with uow() as tx:
        return await _load(tx, session_id)


async def current(uow: UnitOfWork, owner: str, project: str | None = None) -> Session:
    """The latest open session `owner` started (in `project`): never a colleague's (ADR 0011)."""
    async with uow() as tx:
        session = await store.current(tx.conn, owner, project)
    if session is None:
        raise NotFound("no open session of yours" + (f" in {project}" if project else ""))
    return session


async def recent(uow: UnitOfWork) -> list[Session]:
    async with uow() as tx:
        return await store.recent(tx.conn)


async def on_phase_event(tx: Tx, event: StoredEvent) -> None:
    """Handler for other slices' phase-ending events (same transaction)."""
    if event.session_id is None:
        return
    session = await store.get(tx.conn, event.session_id)
    if session is None:
        return
    decision = core.on_event(session, event.kind, now())
    if decision is not None:
        moved, phase_event = decision
        await store.save(tx.conn, moved)
        await tx.emit(phase_event)


async def on_waiting_event(tx: Tx, event: StoredEvent) -> None:
    """Handler for grill/plan events that hand the turn to the user or back to the agent."""
    if event.session_id is None:
        return
    session = await store.get(tx.conn, event.session_id)
    changed = core.waiting_after(session, event.kind, event.payload, event.actor) if session else None
    if changed is not None:
        # No event of its own: the UI already refreshes on the grill-/plan-changed event that caused it.
        await store.set_waiting_for(tx.conn, changed)


async def on_comment_event(tx: Tx, event: StoredEvent) -> None:
    """Counts open comment threads per session (feedback events, same transaction)."""
    delta = core.COMMENT_DELTA.get(event.kind)
    if event.session_id is not None and delta:
        await store.add_open_comments(tx.conn, event.session_id, delta)
