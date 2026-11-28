"""Grilling: HTTP (imperative shell)."""

from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from pydantic import BaseModel

from bbq_me.platform.events import EventBus
from bbq_me.platform.slice import Slice
from bbq_me.platform.web import (
    Platform,
    get_platform,
    markdown_blocks,
    read_document,
    render,
    require_api_token,
    require_ui_auth,
    respond,
    unwatched_note,
    wait_timeout,
    while_watched,
)
from bbq_me.slices.grill import core, service
from bbq_me.slices.grill.core import AnswerInput, RoundDraft

api = APIRouter(dependencies=[Depends(require_api_token)])
ui = APIRouter(prefix="/sessions/{session_id}/grill", dependencies=[Depends(require_ui_auth)])

type P = Annotated[Platform, Depends(get_platform)]


class Done(BaseModel):
    adr_path: str


class Revised(BaseModel):
    adr_path: str | None = None


def _data(view: service.GrillView, answers: list[core.Answer] | None = None) -> dict[str, object]:
    numbers = view.numbers
    shown = (
        view.questions if answers is None else [q for q in view.questions if q.id in {a.question_id for a in answers}]
    )
    return {
        "questions": [
            {**q.model_dump(), "number": numbers[q.id], "answer": a.model_dump() if (a := view.sent(q)) else None}
            for q in shown
        ],
        "open": [numbers[q.id] for q in view.open],
    }


# --- API ---------------------------------------------------------------------


@api.get("/grill/grammar")
async def grammar() -> Response:
    return PlainTextResponse(core.GRAMMAR, media_type="text/markdown")


@api.post("/sessions/{session_id}/grill/rounds")
async def ask(request: Request, session_id: str, platform: P, after: str | None = None) -> Response:
    draft = await read_document(request, RoundDraft, core.parse_round)
    new, view = await service.ask(platform.uow, session_id, draft, after)
    ui_url = f"{request.base_url}ui/sessions/{session_id}"
    markdown = core.render_asked(new, view.questions, view.answers, ui_url) + unwatched_note(request, session_id)
    return respond(request, markdown, _data(view), status=201)


@api.get("/sessions/{session_id}/grill")
async def status(request: Request, session_id: str, platform: P) -> Response:
    view = await service.view(platform.uow, session_id)
    data = {"grill": view.grill.model_dump(), **_data(view)}
    return respond(request, core.render_status(view.grill, view.questions, view.answers), data)


@api.get("/sessions/{session_id}/grill/answers")
async def answers(request: Request, session_id: str, platform: P) -> Response:
    view = await service.view(platform.uow, session_id)
    sent = {k: a for k, a in view.answers.items() if a.sent}
    return respond(request, core.render_transcript(view.questions, sent), _data(view))


@api.get("/sessions/{session_id}/grill/wait")
async def wait(request: Request, session_id: str, platform: P, timeout: float | None = None) -> Response:
    seconds = wait_timeout(timeout)
    result = await while_watched(
        request, session_id, service.wait_for_answers(platform.uow, platform.feed, session_id, seconds)
    )
    if result is not None and not result[1] and result[0].grill.adr_path:
        # Nothing open, nothing new: the ADR is written, so the agent waits for the user's review.
        return await _review(request, session_id, platform, seconds)
    if result is None:
        current = await service.view(platform.uow, session_id)
        markdown = (
            f"No new answer yet ({len(current.open)} of {len(current.questions)} questions open). "
            "Run `bbq-me grill wait` again to keep waiting.\n"
        ) + unwatched_note(request, session_id)
        return respond(request, markdown, {"status": "timeout", **_data(current, [])}, status=408)
    view, new = result
    sent = {k: a for k, a in view.answers.items() if a.sent}
    if not new:
        return respond(request, core.render_idle(view.questions, sent), {"status": "idle", **_data(view, [])})
    markdown = core.render_new_answers(new, view.questions, sent, me=platform.settings.person.actor)
    return respond(request, markdown, {"status": "answered", **_data(view, new)})


async def _review(request: Request, session_id: str, platform: Platform, seconds: float) -> Response:
    outcome, grill, comments = await while_watched(
        request, session_id, service.wait_for_review(platform.uow, platform.feed, session_id, seconds)
    )
    data = {"status": outcome, "adr_path": grill.adr_path, "comments": comments}
    markdown = core.render_review(outcome, grill.adr_path, comments)
    if outcome == "timeout":
        markdown += unwatched_note(request, session_id)
    return respond(request, markdown, data, status=408 if outcome == "timeout" else 200)


@api.post("/sessions/{session_id}/grill/done")
async def done(request: Request, session_id: str, body: Done, platform: P) -> Response:
    grill = await service.complete(platform.uow, session_id, body.adr_path)
    markdown = core.render_completed(grill, platform.settings.adr_dir) + unwatched_note(request, session_id)
    return respond(request, markdown, grill)


@api.post("/sessions/{session_id}/grill/adr")
async def revise(request: Request, session_id: str, body: Revised, platform: P) -> Response:
    """The agent rewrote the ADR (after comments): the UI shows the new text, changed lines marked."""
    grill, revision = await service.revise(platform.uow, session_id, body.adr_path)
    data = {"adr_path": grill.adr_path, "revision": revision.revision}
    return respond(
        request, core.render_revised(grill, revision) + unwatched_note(request, session_id), data, status=201
    )


# --- UI ----------------------------------------------------------------------


async def _region(
    request: Request, session_id: str, platform: Platform, focus: str | None, scroll: bool = False
) -> Response:
    view = await service.view(platform.uow, session_id)
    current = core.focus(view.questions, view.answers, focus, grilling=view.grill.phase == "grill")
    return render(
        request,
        "grill/region.html",
        session_id=session_id,
        view=view,
        focus=current,
        source_count=core.source_count,
        scroll=scroll,  # bring the question into view after the user sent an answer or picked one
    )


def _sources(text: str) -> list[tuple[int, str]]:
    return [(block.line, block.source) for block in markdown_blocks(core.front_matter(text)[1])]


def _document(text: str, state: service.AdrState) -> dict[str, Any]:
    """The ADR as lines to read and comment on: each block with its comments and change mark."""
    meta, body = core.front_matter(text)
    blocks = markdown_blocks(body)
    sources = [(block.line, block.source) for block in blocks]
    comments = core.place_comments(sources, state.commented)
    earlier = [(r.content, [source for _, source in _sources(r.content)]) for r in reversed(state.revisions)]
    revised = core.revised_lines(text, sources, earlier)
    latest = state.revisions[-1] if state.revisions else None
    return {
        "meta": meta,
        "rows": [
            {"block": block, "comments": comments.get(block.line, []), "changed": block.line in (revised or ())}
            for block in blocks
        ],
        "outline": [block for block in blocks if block.kind in ("h2", "h3")],
        "commented": len(state.commented),
        "changed": len(revised or ()),
        # rewritten since it was registered, by `grill revise` (the page shows stored revisions only)
        "rewritten": revised is not None,
        "revised_at": latest.created_at if latest and revised is not None and latest.content == text else None,
    }


@ui.get("/adr")
async def adr(request: Request, session_id: str, platform: P) -> Response:
    """The decision record the grilling ended with (its own tab), as a document to read and comment on."""
    view = await service.view(platform.uow, session_id)
    state = await service.adr_state(platform.uow, session_id)
    text = service.adr_text(view.grill, state)
    document = _document(text, state) if text is not None else None
    return render(request, "grill/adr.html", session_id=session_id, view=view, doc=document)


@ui.post("/adr/approve")
async def approve_adr(request: Request, session_id: str, platform: P) -> Response:
    """The user approved the decision record: the plan phase starts."""
    await service.approve_adr(platform.uow, session_id, platform.settings.person.actor)
    return await adr(request, session_id, platform)


@ui.get("/adr/comment")
async def comment_on_line(request: Request, session_id: str, line: int, platform: P) -> Response:
    """A line of the ADR was picked: hand over to the feedback slice's form (hypermedia, no import)."""
    view = await service.view(platform.uow, session_id)
    text = service.adr_text(view.grill, await service.adr_state(platform.uow, session_id))
    target, quote = core.comment_target(_sources(text or ""), line)
    query = {"target": target, "label": f"{view.grill.adr_path}:{line}", "quote": quote}
    return RedirectResponse(f"/ui/sessions/{session_id}/feedback/new?{urlencode(query)}", status_code=303)


@ui.get("")
async def region(
    request: Request, session_id: str, platform: P, focus: str | None = None, scroll: bool = False
) -> Response:
    """The questions; `focus` (the question the user is on) survives live refreshes."""
    return await _region(request, session_id, platform, focus, scroll)


def _given(choice: list[str] | None, text: str, delegated: bool) -> AnswerInput:
    return AnswerInput(choices=tuple(choice or ()), text=text, delegated=delegated)


@ui.post("/questions/{question_id}")
async def save_draft(
    request: Request,
    session_id: str,
    question_id: str,
    platform: P,
    choice: Annotated[list[str] | None, Form()] = None,
    text: Annotated[str, Form()] = "",
    delegated: Annotated[bool, Form()] = False,
) -> Response:
    await service.save_draft(platform.uow, session_id, question_id, _given(choice, text, delegated))
    return Response(status_code=204)


@ui.post("/questions/{question_id}/send")
async def send(
    request: Request,
    session_id: str,
    question_id: str,
    platform: P,
    choice: Annotated[list[str] | None, Form()] = None,
    text: Annotated[str, Form()] = "",
    delegated: Annotated[bool, Form()] = False,
    recommended: Annotated[bool, Form()] = False,
) -> Response:
    """Send one answer; the head of the queue becomes the question in focus."""
    await service.send(
        platform.uow,
        session_id,
        question_id,
        _given(choice, text, delegated),
        recommended,
        actor=platform.settings.person.actor,
    )
    return await _region(request, session_id, platform, f"after:{question_id}", scroll=True)


@ui.post("/accept")
async def accept(request: Request, session_id: str, platform: P) -> Response:
    await service.accept_recommendations(platform.uow, session_id, platform.settings.person.actor)
    return await _region(request, session_id, platform, "")


def subscribe(bus: EventBus) -> None:
    for kind in ("session.started", "session.updated", "session.phase_changed"):
        bus.subscribe(kind, service.on_session_event)
    for kind in ("feedback.comment_added", "feedback.comment_resolved", "feedback.comment_reopened"):
        bus.subscribe(kind, service.on_feedback_event)


SLICE = Slice(name="grill", directory=Path(__file__).parent, api=api, ui=ui, subscribe=subscribe)
