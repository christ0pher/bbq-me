"""Grilling: SQL <-> data objects (imperative shell)."""

import json
from typing import Any

from bbq_me.platform.db import Connection, load_queries
from bbq_me.slices.grill.core import AdrRevision, Answer, GrillSession, Question, Round

_q = load_queries(__file__)


async def grill_session(conn: Connection, session_id: str) -> GrillSession | None:
    row = await conn.fetch_one(_q.grill_session, session_id=session_id)
    return GrillSession.model_validate(row) if row else None


async def save_grill_session(conn: Connection, grill: GrillSession) -> None:
    await conn.execute(_q.upsert_grill_session, **grill.model_dump())


async def rounds(conn: Connection, session_id: str) -> list[Round]:
    return [Round.model_validate(row) for row in await conn.fetch_all(_q.rounds, session_id=session_id)]


async def insert_round(conn: Connection, round_: Round) -> None:
    await conn.execute(_q.insert_round, **round_.model_dump())


def _question(row: dict[str, Any]) -> Question:
    return Question.model_validate(
        {**row, "choices": json.loads(row["choices"]), "recommended": json.loads(row["recommended"])}
    )


async def insert_question(conn: Connection, question: Question) -> None:
    data = question.model_dump()
    await conn.execute(
        _q.insert_question,
        **{**data, "choices": json.dumps(data["choices"]), "recommended": json.dumps(data["recommended"])},
    )


async def questions(conn: Connection, session_id: str) -> list[Question]:
    return [_question(row) for row in await conn.fetch_all(_q.questions, session_id=session_id)]


async def question(conn: Connection, session_id: str, question_id: str) -> Question | None:
    row = await conn.fetch_one(_q.question, id=question_id, session_id=session_id)
    return _question(row) if row else None


async def answers(conn: Connection, session_id: str) -> dict[str, Answer]:
    rows = await conn.fetch_all(_q.answers, session_id=session_id)
    return {
        row["question_id"]: Answer.model_validate(
            {**row, "choices": json.loads(row["choices"]), "delegated": bool(row["delegated"])}
        )
        for row in rows
    }


async def save_answer(conn: Connection, answer: Answer) -> None:
    await conn.execute(
        _q.upsert_answer,
        question_id=answer.question_id,
        choices=json.dumps(list(answer.choices)),
        text=answer.text,
        delegated=int(answer.delegated),
        answered_at=answer.answered_at,
        sent_at=answer.sent_at,
        read_at=answer.read_at,
        changes=answer.changes,
        answered_by=answer.answered_by,
    )


async def mark_read(conn: Connection, question_id: str, read_at: str) -> None:
    await conn.execute(_q.mark_read, question_id=question_id, read_at=read_at)


async def adr_revisions(conn: Connection, session_id: str) -> list[AdrRevision]:
    return [AdrRevision.model_validate(row) for row in await conn.fetch_all(_q.adr_revisions, session_id=session_id)]


async def insert_adr_revision(conn: Connection, revision: AdrRevision) -> None:
    await conn.execute(_q.insert_adr_revision, **revision.model_dump())


async def adr_comments(conn: Connection, session_id: str) -> list[str]:
    """Markers (`<line>:<anchor>`) of the ADR lines with open comment threads."""
    return [row["marker"] for row in await conn.fetch_all(_q.adr_comments, session_id=session_id)]


async def add_adr_comment(conn: Connection, session_id: str, marker: str, delta: int) -> None:
    await conn.execute(_q.add_adr_comment, session_id=session_id, marker=marker, delta=delta)
