"""Execution: SQL <-> data objects (imperative shell)."""

import json
from typing import Any

from bbq_me.platform.db import Connection, load_queries
from bbq_me.slices.execution.core import ExecSession, ExecStep, LinkedCommit

_q = load_queries(__file__)


def _session(row: dict[str, Any]) -> ExecSession:
    return ExecSession.model_validate({**row, "changing": json.loads(row["changing"])})


async def exec_session(conn: Connection, session_id: str) -> ExecSession | None:
    row = await conn.fetch_one(_q.exec_session, session_id=session_id)
    return _session(row) if row else None


async def executing(conn: Connection) -> list[ExecSession]:
    return [_session(r) for r in await conn.fetch_all(_q.executing_sessions)]


async def save_session(conn: Connection, session: ExecSession) -> None:
    data = session.model_dump()
    await conn.execute(_q.upsert_exec_session, **{**data, "changing": json.dumps(data["changing"])})


def _step(row: dict[str, Any]) -> ExecStep:
    return ExecStep.model_validate(
        {
            **row,
            "depends": json.loads(row["depends"]),
            "impacts": json.loads(row["impacts"]),
            "gate": bool(row["gate"]),
        }
    )


async def steps(conn: Connection, session_id: str) -> list[ExecStep]:
    return [_step(r) for r in await conn.fetch_all(_q.steps, session_id=session_id)]


async def save_step(conn: Connection, step: ExecStep) -> None:
    data = step.model_dump()
    await conn.execute(
        _q.upsert_step,
        **{
            **data,
            "depends": json.dumps(data["depends"]),
            "impacts": json.dumps(data["impacts"]),
            "gate": int(data["gate"]),
        },
    )


async def commits(conn: Connection, session_id: str) -> list[LinkedCommit]:
    return [
        LinkedCommit.model_validate({**r, "files": json.loads(r["files"] or "[]")})
        for r in await conn.fetch_all(_q.commits, session_id=session_id)
    ]


async def insert_commit(conn: Connection, commit: LinkedCommit) -> None:
    data = commit.model_dump()
    await conn.execute(_q.insert_commit, **{**data, "files": json.dumps(data["files"])})


async def commits_without_files(conn: Connection) -> list[dict[str, Any]]:
    """Commits linked before ADR 0012 (session_id, sha, diff, repo_path, home)."""
    return await conn.fetch_all(_q.commits_without_files)


async def set_files(conn: Connection, session_id: str, sha: str, files: tuple[str, ...]) -> None:
    await conn.execute(_q.set_commit_files, session_id=session_id, sha=sha, files=json.dumps(list(files)))


async def set_diff(conn: Connection, session_id: str, sha: str, diff: str) -> None:
    await conn.execute(_q.set_commit_diff, session_id=session_id, sha=sha, diff=diff)


async def stored_diff(conn: Connection, session_id: str, sha: str) -> str | None:
    """The diff stored when the commit was linked; None for commits linked before ADR 0011."""
    return await conn.fetch_value(_q.commit_diff, session_id=session_id, sha=sha)


async def line_comments(conn: Connection, session_id: str) -> dict[str, list[str]]:
    """sha -> markers (path:side:line) with open comment threads."""
    result: dict[str, list[str]] = {}
    for row in await conn.fetch_all(_q.line_comments, session_id=session_id):
        result.setdefault(row["sha"], []).append(row["marker"])
    return result


async def add_line_comment(conn: Connection, session_id: str, sha: str, marker: str, delta: int) -> None:
    await conn.execute(_q.add_line_comment, session_id=session_id, sha=sha, marker=marker, delta=delta)
