"""Grilling: use cases (imperative shell)."""

import asyncio
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from bbq_me.kernel import NotFound, Refused
from bbq_me.platform.events import ChangeFeed, StoredEvent, Tx, UnitOfWork, now
from bbq_me.slices.grill import core, store
from bbq_me.slices.grill.core import AdrRevision, Answer, AnswerInput, GrillSession, Question, Round, RoundDraft


@dataclass(frozen=True)
class GrillView:
    grill: GrillSession
    rounds: list[Round]
    questions: list[Question]  # in order
    answers: dict[str, Answer]  # drafts and sent answers

    @property
    def numbers(self) -> dict[str, str]:
        return core.numbers(self.questions)

    @property
    def open(self) -> list[Question]:
        return core.open_questions(self.questions, self.answers)

    @property
    def queue(self) -> list[Question]:
        return core.queue(self.questions, self.answers)

    @property
    def answered(self) -> list[Question]:
        return core.answered(self.questions, self.answers, grilling=self.grill.phase == "grill")

    @property
    def fresh(self) -> set[str]:
        return core.arrived_since_last_answer(self.questions, self.answers, self.rounds)

    def sent(self, question: Question) -> Answer | None:
        answer = self.answers.get(question.id)
        return answer if answer is not None and answer.sent else None

    def round_of(self, question: Question) -> Round | None:
        return next((r for r in self.rounds if r.number == question.round), None)

    def first_of_round(self, question: Question) -> bool:
        return question.position == 1


async def _view(tx: Tx, session_id: str) -> GrillView:
    grill = await store.grill_session(tx.conn, session_id)
    if grill is None:
        raise NotFound(f"no session {session_id}")
    return GrillView(
        grill=grill,
        rounds=await store.rounds(tx.conn, session_id),
        questions=await store.questions(tx.conn, session_id),
        answers=await store.answers(tx.conn, session_id),
    )


async def view(uow: UnitOfWork, session_id: str) -> GrillView:
    async with uow() as tx:
        return await _view(tx, session_id)


async def ask(
    uow: UnitOfWork, session_id: str, draft: RoundDraft, after: str | None = None
) -> tuple[list[Question], GrillView]:
    async with uow() as tx:
        current = await _view(tx, session_id)
        ids = [f"q_{secrets.token_hex(5)}" for _ in draft.questions]
        round_, questions, event = core.ask(
            current.grill, session_id, current.rounds, current.questions, draft, ids, now(), after, current.answers
        )
        await store.insert_round(tx.conn, round_)
        for question in questions:
            await store.insert_question(tx.conn, question)
        await tx.emit(event)
        return questions, await _view(tx, session_id)


async def _question(tx: Tx, session_id: str, question_id: str) -> Question:
    question = await store.question(tx.conn, session_id, question_id)
    if question is None:
        raise NotFound(f"no question {question_id}")
    return question


async def save_draft(uow: UnitOfWork, session_id: str, question_id: str, given: AnswerInput) -> None:
    """What the user picked or typed so far; no event (the agent only sees sent answers)."""
    async with uow() as tx:
        question = await _question(tx, session_id, question_id)
        current = await _view(tx, session_id)
        previous = current.answers.get(question_id)
        if previous is not None and previous.sent:
            return  # editing a sent answer: it changes only when sent again
        await store.save_answer(tx.conn, core.draft_answer(current.grill, question, given, now()))


async def _send(tx: Tx, current: GrillView, question: Question, given: AnswerInput, actor: str | None) -> GrillView:
    answer, event = core.send(current.grill, question, current.questions, current.answers, given, now(), actor)
    await store.save_answer(tx.conn, answer)
    await tx.emit(event)
    return GrillView(current.grill, current.rounds, current.questions, {**current.answers, question.id: answer})


async def send(
    uow: UnitOfWork,
    session_id: str,
    question_id: str,
    given: AnswerInput,
    recommended: bool = False,
    actor: str | None = None,
) -> None:
    """`actor` sends one answer to the agent."""
    async with uow() as tx:
        question = await _question(tx, session_id, question_id)
        current = await _view(tx, session_id)
        await _send(tx, current, question, core.recommendation(question) if recommended else given, actor)


async def accept_recommendations(uow: UnitOfWork, session_id: str, actor: str | None = None) -> None:
    """Send the recommended answer for every open question that has one."""
    async with uow() as tx:
        current = await _view(tx, session_id)
        for question, given in core.accept_recommendations(current.questions, current.answers):
            current = await _send(tx, current, question, given, actor)


async def wait_for_answers(
    uow: UnitOfWork, feed: ChangeFeed, session_id: str, timeout: float
) -> tuple[GrillView, list[Answer]] | None:
    """Block until the user sent answers the agent has not read; hand them over (marked read).

    Returns (view, new answers), or None on timeout. Returns at once (with no answers) when
    nothing is open and nothing is unread: there is nothing to wait for.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    after = await feed.last_id()
    while True:
        async with uow() as tx:
            current = await _view(tx, session_id)
            unread = [a for a in current.answers.values() if a.sent and a.read_at is None]
            if unread or not current.open:
                stamp = now()
                for answer in unread:
                    await store.mark_read(tx.conn, answer.question_id, stamp)
                return current, unread
        remaining = deadline - loop.time()
        if remaining <= 0:
            return None
        event = await feed.wait(after, remaining, session_id, ["grill"])
        if event is not None:
            after = event.id


async def complete(uow: UnitOfWork, session_id: str, adr_path: str) -> GrillSession:
    async with uow() as tx:
        current = await _view(tx, session_id)
        grill = core.require_grill_phase(current.grill, session_id)
        content = _read(grill.repo_path, adr_path)
        when = now()
        done, event = core.complete(
            grill, session_id, current.questions, current.answers, current.rounds, adr_path, when
        )
        await store.save_grill_session(tx.conn, done)
        # The text as registered: what a later rewrite is compared with.
        first = len(await store.adr_revisions(tx.conn, session_id)) + 1
        await store.insert_adr_revision(
            tx.conn, AdrRevision(session_id=session_id, revision=first, content=content, created_at=when)
        )
        await tx.emit(event)
    return done


async def approve_adr(uow: UnitOfWork, session_id: str, actor: str | None = None) -> None:
    """`actor` approved the decision record: the session moves on to the plan."""
    async with uow() as tx:
        await tx.emit(core.approve_adr(await store.grill_session(tx.conn, session_id), session_id, actor))


type Review = Literal["approved", "commented", "timeout"]


def _on_adr(event: StoredEvent) -> bool:
    return event.kind == "feedback.comment_added" and str(event.payload.get("target", "")).startswith("adr")


async def wait_for_review(
    uow: UnitOfWork, feed: ChangeFeed, session_id: str, timeout: float
) -> tuple[Review, GrillSession, int]:
    """Block until the user approves the ADR or comments on it: (outcome, grill, new comments)."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    after = await feed.last_id()
    current = await view(uow, session_id)
    if not core.in_review(current.grill):
        return "approved", current.grill, 0
    while (remaining := deadline - loop.time()) > 0:
        event = await feed.wait(after, remaining, session_id, ["grill", "feedback"])
        if event is None:
            break
        after = event.id
        if event.kind == "grill.adr_approved":
            return "approved", current.grill, 0
        if _on_adr(event):
            # A few comments in a row are one answer: collect them for a moment.
            comments = 1
            while (more := await feed.wait(after, 1.5, session_id, ["grill", "feedback"])) is not None:
                after = more.id
                comments += _on_adr(more)
            return "commented", current.grill, comments
    return "timeout", current.grill, 0


def _adr_file(repo_path: str, adr_path: str) -> Path:
    """The ADR's file, inside the repository. Its text is stored and shown to everyone on the
    session, so `../` and absolute paths (links included) do not reach other files of this machine.

    Written the way code scanning knows a checked path (CodeQL, py/path-injection):
    `os.path.realpath`, which follows links, then `startswith`. `Path.resolve` and
    `is_relative_to` would do the same and be reported."""
    root = os.path.realpath(repo_path)
    file = os.path.realpath(os.path.join(root, adr_path))
    if not file.startswith(os.path.join(root, "")):  # the root with its separator: /repo is not /repo2
        raise Refused(
            f"{adr_path} is outside the repository {repo_path}; the ADR lies in the repo (path relative to it)"
        )
    return Path(file)


def _read(repo_path: str, adr_path: str) -> str:
    try:
        return _adr_file(repo_path, adr_path).read_text()
    except (OSError, UnicodeDecodeError) as exc:
        raise Refused(f"no file {adr_path} in {repo_path}; write the ADR first (path relative to the repo)") from exc


def adr_text(grill: GrillSession, state: AdrState) -> str | None:
    """The ADR as the agent last registered it (`grill done`, `grill revise`), from the database.

    The file is read only on those commands (ADR 0011): an edit the agent did not report
    does not show, and a server without the repository shows the ADR all the same. Only a
    session registered before revisions were stored falls back to the file.
    """
    if grill.adr_path is None:
        return None
    if state.revisions:
        return state.revisions[-1].content
    try:
        return _read(grill.repo_path, grill.adr_path)
    except Refused:
        return None


async def revise(uow: UnitOfWork, session_id: str, adr_path: str | None = None) -> tuple[GrillSession, AdrRevision]:
    """The agent rewrote the ADR: record the new text (the UI marks what changed)."""
    async with uow() as tx:
        grill = await store.grill_session(tx.conn, session_id)
        if grill is None:
            raise NotFound(f"no session {session_id}")
        path = (adr_path or "").strip() or grill.adr_path
        content = _read(grill.repo_path, path) if path else ""
        revised, revision, event = core.revise(
            grill, session_id, await store.adr_revisions(tx.conn, session_id), adr_path, content, now()
        )
        await store.save_grill_session(tx.conn, revised)
        await store.insert_adr_revision(tx.conn, revision)
        await tx.emit(event)
    return revised, revision


@dataclass(frozen=True)
class AdrState:
    revisions: list[AdrRevision]  # oldest first
    commented: list[str]  # markers of the lines with open comment threads


async def adr_state(uow: UnitOfWork, session_id: str) -> AdrState:
    async with uow() as tx:
        return AdrState(
            revisions=await store.adr_revisions(tx.conn, session_id),
            commented=await store.adr_comments(tx.conn, session_id),
        )


async def on_feedback_event(tx: Tx, event: StoredEvent) -> None:
    """Which ADR lines have open comment threads (this slice's projection of feedback.*)."""
    marker = core.line_marker(str(event.payload.get("target", "")))
    delta = {"feedback.comment_added": 1, "feedback.comment_resolved": -1, "feedback.comment_reopened": 1}.get(
        event.kind
    )
    if marker is None or event.session_id is None or not delta:
        return
    await store.add_adr_comment(tx.conn, event.session_id, marker, delta)


async def on_session_event(tx: Tx, event: StoredEvent) -> None:
    """Keep this slice's projection of the session (same transaction)."""
    if event.session_id is None:
        return
    current = await store.grill_session(tx.conn, event.session_id)
    projected = core.project(current, event.kind, event.payload)
    if projected is not None:
        await store.save_grill_session(tx.conn, projected)
