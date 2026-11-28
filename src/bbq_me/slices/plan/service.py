"""Planning: use cases (imperative shell)."""

import asyncio
from dataclasses import dataclass, field
from typing import Any, Literal

from bbq_me.kernel import NotFound
from bbq_me.platform.events import ChangeFeed, StoredEvent, Tx, UnitOfWork, now
from bbq_me.slices.plan import core, store
from bbq_me.slices.plan.core import PlanDraft, PlanSession, Revision, RevisionDiff


@dataclass(frozen=True)
class PlanView:
    plan: PlanSession
    revision: Revision | None  # the one being looked at
    latest: Revision | None
    revisions: list[dict[str, Any]]
    comment_counts: dict[str, int]
    changes: RevisionDiff | None  # revision vs. the one before it
    problems: list[core.Problem] = field(default_factory=list)
    complexity: core.PlanComplexity = field(default_factory=core.PlanComplexity)

    @property
    def editable(self) -> bool:
        return (
            self.plan.phase == "plan"
            and self.revision is not None
            and self.latest is not None
            and self.revision.number == self.latest.number
        )


async def _plan(tx: Tx, session_id: str) -> PlanSession:
    plan = await store.plan_session(tx.conn, session_id)
    if plan is None:
        raise NotFound(f"no session {session_id}")
    return plan


async def view(uow: UnitOfWork, session_id: str, number: int | None = None) -> PlanView:
    async with uow() as tx:
        plan = await _plan(tx, session_id)
        latest = await store.latest(tx.conn, session_id)
        revision = latest if number is None else await store.revision(tx.conn, session_id, number)
        if number is not None and revision is None:
            raise NotFound(f"no plan revision {number}")
        previous = (
            await store.revision(tx.conn, session_id, revision.number - 1)
            if revision is not None and revision.number > 1
            else None
        )
        return PlanView(
            plan=plan,
            revision=revision,
            latest=latest,
            revisions=await store.revision_list(tx.conn, session_id),
            comment_counts=await store.comment_counts(tx.conn, session_id),
            changes=core.diff(previous, revision) if previous and revision else None,
            problems=core.problems(revision.steps) if revision else [],
            complexity=core.plan_complexity(revision.steps) if revision else core.PlanComplexity(),
        )


async def submit(uow: UnitOfWork, session_id: str, draft: PlanDraft) -> tuple[Revision, Revision | None]:
    async with uow() as tx:
        latest = await store.latest(tx.conn, session_id)
        revision, event = core.submit(await store.plan_session(tx.conn, session_id), session_id, latest, draft, now())
        await store.save(tx.conn, revision)
        await tx.emit(event)
    return revision, latest


async def reorder(uow: UnitOfWork, session_id: str, order: list[str], actor: str | None = None) -> None:
    async with uow() as tx:
        decision = core.reorder(
            await store.plan_session(tx.conn, session_id), await store.latest(tx.conn, session_id), order, now(), actor
        )
        if decision is not None:
            revision, event = decision
            await store.save(tx.conn, revision)
            await tx.emit(event)


async def set_skipped(uow: UnitOfWork, session_id: str, key: str, skipped: bool, actor: str | None = None) -> None:
    async with uow() as tx:
        plan, latest = await store.plan_session(tx.conn, session_id), await store.latest(tx.conn, session_id)
        revision, event = core.set_skipped(plan, latest, key, skipped, now(), actor)
        await store.save(tx.conn, revision)
        await tx.emit(event)


async def set_gates(uow: UnitOfWork, session_id: str, keys: list[str], gate: bool, actor: str | None = None) -> None:
    async with uow() as tx:
        decision = core.set_gates(
            await store.plan_session(tx.conn, session_id), await store.latest(tx.conn, session_id), keys, gate, actor
        )
        if decision is not None:
            revision, event = decision
            await store.save(tx.conn, revision)
            await tx.emit(event)


async def approve(uow: UnitOfWork, session_id: str, number: int, actor: str | None = None) -> Revision:
    async with uow() as tx:
        approved, event = core.approve(
            await store.plan_session(tx.conn, session_id), await store.latest(tx.conn, session_id), number, now(), actor
        )
        await store.save(tx.conn, approved)
        await tx.emit(event)  # the session slice moves the session to `execute` in this transaction
    return approved


async def diff(uow: UnitOfWork, session_id: str, old: int, new: int) -> RevisionDiff:
    async with uow() as tx:
        a = await store.revision(tx.conn, session_id, old)
        b = await store.revision(tx.conn, session_id, new)
    if a is None or b is None:
        raise NotFound(f"no revision {old if a is None else new}")
    return core.diff(a, b)


type Outcome = Literal["approved", "changed", "commented", "timeout"]


async def wait_for_user(
    uow: UnitOfWork, feed: ChangeFeed, session_id: str, timeout: float
) -> tuple[Outcome, list[StoredEvent]]:
    """Block until the user approves, changes the plan or comments on it."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    after = await feed.last_id()
    current = await view(uow, session_id)
    if current.latest is not None and current.latest.approved_at:
        return "approved", []
    while (remaining := deadline - loop.time()) > 0:
        event = await feed.wait(after, remaining, session_id, ["plan", "feedback"])
        if event is None:
            break
        after = event.id
        if event.kind == "plan.approved":
            return "approved", [event]
        if event.kind == "plan.revised" and event.payload.get("source") == "user":
            return "changed", [event, *await _settle(feed, after, session_id)]
        if event.kind == "feedback.comment_added" and str(event.payload.get("target", "")).startswith(("plan", "adr")):
            return "commented", [event, *await _settle(feed, after, session_id)]
    return "timeout", []


async def _settle(feed: ChangeFeed, after: int, session_id: str, quiet: float = 1.5) -> list[StoredEvent]:
    """Collect follow-up user events for a moment, so one drag-and-drop session is one answer."""
    collected = []
    while (event := await feed.wait(after, quiet, session_id, ["plan", "feedback"])) is not None:
        after = event.id
        collected.append(event)
    return collected


async def on_session_event(tx: Tx, event: StoredEvent) -> None:
    if event.session_id is None:
        return
    projected = core.project(await store.plan_session(tx.conn, event.session_id), event.kind, event.payload)
    if projected is not None:
        await store.save_plan_session(tx.conn, projected)


async def on_feedback_event(tx: Tx, event: StoredEvent) -> None:
    delta = core.comment_delta(event.kind, event.payload)
    if delta is not None and event.session_id is not None:
        await store.add_comment_count(tx.conn, event.session_id, *delta)
