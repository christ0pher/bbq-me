"""Planning: SQL <-> data objects (imperative shell)."""

import json
from typing import Any

from bbq_me.platform.db import Connection, load_queries
from bbq_me.slices.plan.core import PlanSession, Revision, Step

_q = load_queries(__file__)


async def plan_session(conn: Connection, session_id: str) -> PlanSession | None:
    row = await conn.fetch_one(_q.plan_session, session_id=session_id)
    return PlanSession.model_validate(row) if row else None


async def save_plan_session(conn: Connection, plan: PlanSession) -> None:
    await conn.execute(_q.upsert_plan_session, **plan.model_dump())


def _step(row: dict[str, Any]) -> Step:
    return Step.model_validate(
        {
            **row,
            "depends": json.loads(row["depends"]),
            "impacts": json.loads(row["impacts"]),
            "sections": json.loads(row["sections"]),
            "skipped": bool(row["skipped"]),
            "gate": bool(row["gate"]),
        }
    )


async def _with_steps(conn: Connection, row: dict[str, Any] | None) -> Revision | None:
    if row is None:
        return None
    steps = await conn.fetch_all(_q.steps, session_id=row["session_id"], revision=row["number"])
    return Revision.model_validate({**row, "steps": [_step(s) for s in steps]})


async def latest(conn: Connection, session_id: str) -> Revision | None:
    return await _with_steps(conn, await conn.fetch_one(_q.latest_revision, session_id=session_id))


async def revision(conn: Connection, session_id: str, number: int) -> Revision | None:
    return await _with_steps(conn, await conn.fetch_one(_q.revision, session_id=session_id, number=number))


async def revision_list(conn: Connection, session_id: str) -> list[dict[str, Any]]:
    """Revision headers without steps (for the revision picker)."""
    return await conn.fetch_all(_q.revisions, session_id=session_id)


async def save(conn: Connection, rev: Revision) -> None:
    """Insert or replace a revision with all its steps."""
    data = rev.model_dump(exclude={"steps"})
    await conn.execute(_q.upsert_revision, **data)
    await conn.execute(_q.delete_steps, session_id=rev.session_id, revision=rev.number)
    for position, step in enumerate(rev.steps, start=1):
        s = step.model_dump()
        await conn.execute(
            _q.insert_step,
            session_id=rev.session_id,
            revision=rev.number,
            position=position,
            key=s["key"],
            title=s["title"],
            summary=s["summary"],
            depends=json.dumps(s["depends"]),
            risk=s["risk"],
            effort=s["effort"],
            lines=s["lines"],
            impacts=json.dumps(s["impacts"]),
            sections=json.dumps(s["sections"]),
            skipped=int(s["skipped"]),
            gate=int(s["gate"]),
        )


async def comment_counts(conn: Connection, session_id: str) -> dict[str, int]:
    rows = await conn.fetch_all(_q.comment_counts, session_id=session_id)
    return {row["step_key"]: row["open_threads"] for row in rows}


async def add_comment_count(conn: Connection, session_id: str, step_key: str, delta: int) -> None:
    await conn.execute(_q.add_comment_count, session_id=session_id, step_key=step_key, delta=delta)
