"""Execution: use cases (imperative shell)."""

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cached_property

from bbq_me.kernel import NotFound, Refused
from bbq_me.platform.events import ChangeFeed, StoredEvent, Tx, UnitOfWork, now
from bbq_me.slices.execution import core, git, store
from bbq_me.slices.execution.core import ExecSession, ExecStep, LinkedCommit, Progress, Status, StepFile

log = logging.getLogger(__name__)
SCAN_INTERVAL_SECONDS = 5.0


@dataclass(frozen=True)
class ExecView:
    session: ExecSession
    steps: list[ExecStep]
    commits: list[LinkedCommit]
    line_comments: dict[str, list[str]]

    def commits_of(self, key: str) -> list[LinkedCommit]:
        return [c for c in self.commits if c.step_key == key]

    @cached_property
    def files(self) -> dict[str, list[StepFile]]:
        """Per step: the files the plan names with how far each is, then what else its commits changed."""
        return core.files_by_step(self.session, self.steps, self.commits)

    @cached_property
    def progress(self) -> Progress:
        return core.progress(self.session, self.steps, self.commits)


async def _session(tx: Tx, session_id: str) -> ExecSession:
    session = await store.exec_session(tx.conn, session_id)
    if session is None:
        raise NotFound(f"no session {session_id}")
    return session


async def view(uow: UnitOfWork, session_id: str) -> ExecView:
    async with uow() as tx:
        return ExecView(
            session=await _session(tx, session_id),
            steps=await store.steps(tx.conn, session_id),
            commits=await store.commits(tx.conn, session_id),
            line_comments=await store.line_comments(tx.conn, session_id),
        )


async def link(
    uow: UnitOfWork, session_id: str, key: str, refs: list[str], linked_by: str = "cli"
) -> list[LinkedCommit]:
    """Link commits (any git refs) to a step. Git is read before the transaction opens."""
    async with uow() as tx:
        session = await _session(tx, session_id)
    infos = [await git.commit_info(session.repo_path, ref) for ref in refs]
    diffs = {info.sha: await git.commit_diff(session.repo_path, info.sha) for info in infos}
    linked = []
    async with uow() as tx:
        session = await _session(tx, session_id)
        for info in infos:
            steps = await store.steps(tx.conn, session_id)
            existing = {c.sha: c for c in await store.commits(tx.conn, session_id)}
            new, changed, events = core.link(session, session_id, steps, existing, key, info, linked_by, now())  # type: ignore[arg-type]
            if new is not None:
                await store.insert_commit(tx.conn, new)
                await store.set_diff(tx.conn, session_id, new.sha, diffs[new.sha])
                linked.append(new)
            if changed is not None:
                await store.save_step(tx.conn, changed)
            await tx.emit(*events)
    return linked


async def set_status(uow: UnitOfWork, session_id: str, key: str, status: Status, note: str = "") -> ExecStep:
    async with uow() as tx:
        changed, events, session = core.set_status(
            await _session(tx, session_id), session_id, await store.steps(tx.conn, session_id), key, status, note, now()
        )
        await store.save_step(tx.conn, changed)
        if session is not None:  # e.g. the step was a review gate: the user looks before the agent goes on
            await store.save_session(tx.conn, session)
        await tx.emit(*events)
    return changed


async def next_step(uow: UnitOfWork, session_id: str, me: str | None = None) -> ExecView:
    """The view for `exec next`; refused while the user has paused the execution."""
    current = await view(uow, session_id)
    core.require_running(current.session, session_id, me)
    return current


async def pause(uow: UnitOfWork, session_id: str, actor: str | None = None) -> None:
    async with uow() as tx:
        result = core.pause(await _session(tx, session_id), session_id, now(), actor)
        if result is not None:
            await store.save_session(tx.conn, result[0])
            await tx.emit(result[1])


async def resume(uow: UnitOfWork, session_id: str, actor: str | None = None) -> None:
    async with uow() as tx:
        result = core.resume(await _session(tx, session_id), session_id, actor)
        if result is not None:
            await store.save_session(tx.conn, result[0])
            await tx.emit(result[1])


async def wait_for_resume(uow: UnitOfWork, feed: ChangeFeed, session_id: str, timeout: float) -> ExecView | None:
    """Block while the user has the execution paused; the view once it runs, None on timeout."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    after = await feed.last_id()
    while True:
        current = await view(uow, session_id)
        if current.session.paused_at is None:
            return current
        remaining = deadline - loop.time()
        if remaining <= 0:
            return None
        event = await feed.wait(after, remaining, session_id, ["execution"])
        if event is not None:
            after = event.id


async def finish(uow: UnitOfWork, session_id: str, force: bool) -> None:
    async with uow() as tx:
        event = core.finish(
            await _session(tx, session_id),
            session_id,
            await store.steps(tx.conn, session_id),
            len(await store.commits(tx.conn, session_id)),
            force,
        )
        await tx.emit(event)  # the session slice moves the session to `done`


async def scan(uow: UnitOfWork, session_id: str) -> list[LinkedCommit]:
    """Link commits that carry a `Plan-Step: <key>` trailer on the session branch."""
    async with uow() as tx:
        session = await _session(tx, session_id)
        known = {c.sha for c in await store.commits(tx.conn, session_id)}
        keys = {s.key for s in await store.steps(tx.conn, session_id)}
    if session.phase != "execute":
        return []
    # Commit dates have second resolution and clocks drift: look back a little before approval.
    since = (
        (datetime.fromisoformat(session.approved_at) - timedelta(hours=1)).isoformat() if session.approved_at else None
    )
    found = await git.trailer_commits(session.repo_path, session.branch, since)
    linked = []
    for sha, trailer in reversed(found):  # oldest first
        if sha in known:
            continue
        for key in core.trailer_keys(trailer):
            if key not in keys:
                log.info("commit %s names unknown step %r in its Plan-Step trailer", sha[:10], key)
                continue
            try:
                linked += await link(uow, session_id, key, [sha], linked_by="trailer")
            except Refused as exc:
                log.info("trailer link of %s to %s refused: %s", sha[:10], key, exc)
            break  # one step per commit
    return linked


async def read_worktree(uow: UnitOfWork, session_id: str) -> tuple[str, ...]:
    """Read the working tree: which planned files of the step at work have uncommitted changes
    (ADR 0012). Git is read outside the transaction; an event only when the answer changed."""
    async with uow() as tx:
        session = await _session(tx, session_id)
    if session.phase != "execute":
        return session.changing
    dirty = await git.worktree_changes(session.repo_path)
    async with uow() as tx:
        session = await _session(tx, session_id)
        noted = core.note_worktree(session, await store.steps(tx.conn, session_id), dirty)
        if noted is None:
            return session.changing
        await store.save_session(tx.conn, noted[0])
        await tx.emit(noted[1])
    return noted[0].changing


async def backfill_files(uow: UnitOfWork, home: str | None = None) -> int:
    """Once per start: commits linked before ADR 0012 get the paths they change, from their
    stored diff, else from git when this server reads the repository. How many were filled."""
    async with uow() as tx:
        rows = await store.commits_without_files(tx.conn)
    filled = 0
    for row in rows:
        if row["diff"] is not None:
            files = core.diff_files(row["diff"])
        elif home is None or row["home"] in (None, home):
            try:
                files = await git.commit_files(row["repo_path"], row["sha"])
            except Refused:
                continue
        else:
            continue
        async with uow() as tx:
            await store.set_files(tx.conn, row["session_id"], row["sha"], files)
        filled += 1
    return filled


async def diff_of(uow: UnitOfWork, session_id: str, sha: str, home: str | None = None) -> str | None:
    """The commit's diff as stored when it was linked (ADR 0011). A commit linked before that
    is read from git, but only by the server at the session's home; None elsewhere."""
    async with uow() as tx:
        session = await _session(tx, session_id)
        if sha not in {c.sha for c in await store.commits(tx.conn, session_id)}:
            raise NotFound(f"commit {sha[:10]} is not linked to this session")
        stored = await store.stored_diff(tx.conn, session_id, sha)
    if stored is not None:
        return stored
    if home is not None and not core.at_home(session, home):
        return None
    return await git.commit_diff(session.repo_path, sha)


async def scan_forever(uow: UnitOfWork, home: str | None = None, interval: float = SCAN_INTERVAL_SECONDS) -> None:
    """Background task, for every executing session whose repository this server reads (its
    `home`; ADR 0011): pick up trailer commits, and see which planned files are being changed."""
    while True:
        await asyncio.sleep(interval)
        try:
            async with uow() as tx:
                sessions = await store.executing(tx.conn)
            for session in sessions:
                if home is not None and not core.at_home(session, home):
                    continue
                with contextlib.suppress(Refused):
                    await scan(uow, session.session_id)
                    await read_worktree(uow, session.session_id)
        except Exception:
            log.exception("trailer scan failed")


# --- event handlers (same transaction) ----------------------------------------------


async def on_session_event(tx: Tx, event: StoredEvent) -> None:
    if event.session_id is None:
        return
    projected = core.project_session(await store.exec_session(tx.conn, event.session_id), event.kind, event.payload)
    if projected is not None:
        await store.save_session(tx.conn, projected)


async def on_plan_approved(tx: Tx, event: StoredEvent) -> None:
    if event.session_id is None:
        return
    session = await store.exec_session(tx.conn, event.session_id)
    if session is None:
        return
    when = now()
    await store.save_session(
        tx.conn, session.model_copy(update={"plan_revision": event.payload.get("revision"), "approved_at": when})
    )
    for step in core.steps_from_approval(event.session_id, event.payload, when):
        await store.save_step(tx.conn, step)


async def on_feedback_event(tx: Tx, event: StoredEvent) -> None:
    marker = core.line_marker(str(event.payload.get("target", "")))
    if marker is None or event.session_id is None:
        return
    delta = {"feedback.comment_added": 1, "feedback.comment_resolved": -1, "feedback.comment_reopened": 1}.get(
        event.kind
    )
    if delta:
        await store.add_line_comment(tx.conn, event.session_id, marker[0], marker[1], delta)
