"""Planning: HTTP (imperative shell)."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import PlainTextResponse, Response

from bbq_me.kernel import NotFound
from bbq_me.platform.events import EventBus
from bbq_me.platform.slice import Slice
from bbq_me.platform.web import (
    Platform,
    get_platform,
    read_document,
    render,
    require_api_token,
    require_ui_auth,
    respond,
    unwatched_note,
    wait_timeout,
    while_watched,
)
from bbq_me.slices.plan import core, service
from bbq_me.slices.plan.core import PlanDraft

api = APIRouter(dependencies=[Depends(require_api_token)])
ui = APIRouter(prefix="/sessions/{session_id}/plan", dependencies=[Depends(require_ui_auth)])

type P = Annotated[Platform, Depends(get_platform)]


# --- API ---------------------------------------------------------------------


@api.get("/plan/grammar")
async def grammar() -> Response:
    return PlainTextResponse(core.GRAMMAR, media_type="text/markdown")


@api.post("/sessions/{session_id}/plan")
async def submit(request: Request, session_id: str, platform: P) -> Response:
    draft = await read_document(request, PlanDraft, core.parse_plan)
    revision, before = await service.submit(platform.uow, session_id, draft)
    ui_url = f"{request.base_url}ui/sessions/{session_id}"
    markdown = core.render_submitted(revision, before, ui_url) + unwatched_note(request, session_id)
    return respond(request, markdown, revision, status=201)


@api.get("/sessions/{session_id}/plan")
async def show(request: Request, session_id: str, platform: P, revision: int | None = None) -> Response:
    view = await service.view(platform.uow, session_id, revision)
    if view.revision is None:
        raise NotFound("no plan yet; submit one with `bbq-me plan submit plan.md`")
    return respond(request, core.render_markdown(view.revision), view.revision)


@api.get("/sessions/{session_id}/plan/diff")
async def diff(
    request: Request, session_id: str, platform: P, old: int | None = None, new: int | None = None
) -> Response:
    view = await service.view(platform.uow, session_id)
    if view.latest is None:
        raise NotFound("no plan yet")
    new_number = new or view.latest.number
    old_number = old or new_number - 1
    if old_number < 1:
        return respond(request, "There is only one revision.\n", {"revisions": 1})
    changes = await service.diff(platform.uow, session_id, old_number, new_number)
    return respond(request, core.render_diff(changes), changes)


@api.get("/sessions/{session_id}/plan/wait")
async def wait(request: Request, session_id: str, platform: P, timeout: float | None = None) -> Response:
    outcome, events = await while_watched(
        request, session_id, service.wait_for_user(platform.uow, platform.feed, session_id, wait_timeout(timeout))
    )
    latest = (await service.view(platform.uow, session_id)).latest
    summaries = [str(e.payload.get("summary", e.kind)) for e in events]
    actors = [e.actor for e in events]
    markdown = core.render_wait(outcome, summaries, latest, platform.settings.person.actor, actors)
    if outcome == "timeout":
        markdown += unwatched_note(request, session_id)
    data = {"status": outcome, "events": [e.model_dump() for e in events]}
    return respond(request, markdown, data, status=408 if outcome == "timeout" else 200)


# --- UI ----------------------------------------------------------------------


async def _region(request: Request, session_id: str, platform: Platform, revision: int | None = None) -> Response:
    view = await service.view(platform.uow, session_id, revision)
    return render(
        request,
        "plan/region.html",
        session_id=session_id,
        view=view,
        mermaid=core.mermaid(view.revision) if view.revision else None,
        files=core.files_overview(view.revision) if view.revision else [],
        node_id=core.node_id,
        positions={st.key: i for i, st in enumerate(view.revision.steps, start=1)} if view.revision else {},
        titles={st.key: st.title for st in view.revision.steps} if view.revision else {},
        dependents=core.dependents(view.revision) if view.revision else {},
        suggested_order=core.suggested_order(view.revision.steps) if view.revision and view.problems else None,
        gates=core.gates(view.revision.steps) if view.revision else [],
    )


@ui.get("")
async def region(request: Request, session_id: str, platform: P, revision: int | None = None) -> Response:
    return await _region(request, session_id, platform, revision)


@ui.post("/order")
async def reorder(request: Request, session_id: str, platform: P, order: Annotated[list[str], Form()]) -> Response:
    await service.reorder(platform.uow, session_id, order, platform.settings.person.actor)
    return await _region(request, session_id, platform)


@ui.post("/steps/{key}/skip")
async def skip(
    request: Request, session_id: str, key: str, platform: P, skipped: Annotated[bool, Form()] = True
) -> Response:
    await service.set_skipped(platform.uow, session_id, key, skipped, platform.settings.person.actor)
    return await _region(request, session_id, platform)


@ui.post("/steps/{key}/gate")
async def gate(
    request: Request, session_id: str, key: str, platform: P, gate: Annotated[bool, Form()] = True
) -> Response:
    await service.set_gates(platform.uow, session_id, [key], gate, platform.settings.person.actor)
    return await _region(request, session_id, platform)


@ui.post("/gates")
async def gates(request: Request, session_id: str, platform: P, key: Annotated[list[str], Form()]) -> Response:
    """Review gates after several steps at once (the complexity warning offers its flagged steps)."""
    await service.set_gates(platform.uow, session_id, key, True, platform.settings.person.actor)
    return await _region(request, session_id, platform)


@ui.post("/approve")
async def approve(request: Request, session_id: str, platform: P, revision: Annotated[int, Form()]) -> Response:
    await service.approve(platform.uow, session_id, revision, platform.settings.person.actor)
    return await _region(request, session_id, platform)


def subscribe(bus: EventBus) -> None:
    for kind in ("session.started", "session.updated", "session.phase_changed"):
        bus.subscribe(kind, service.on_session_event)
    for kind in ("feedback.comment_added", "feedback.comment_resolved", "feedback.comment_reopened"):
        bus.subscribe(kind, service.on_feedback_event)


SLICE = Slice(name="plan", directory=Path(__file__).parent, api=api, ui=ui, subscribe=subscribe)
