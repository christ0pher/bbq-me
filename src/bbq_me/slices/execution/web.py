"""Execution: HTTP (imperative shell)."""

import contextlib
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field

from bbq_me.platform.events import EventBus
from bbq_me.platform.slice import Slice
from bbq_me.platform.web import (
    Platform,
    get_platform,
    render,
    require_api_token,
    require_ui_auth,
    respond,
    unwatched_note,
    wait_timeout,
    while_watched,
)
from bbq_me.slices.execution import core, service

api = APIRouter(prefix="/sessions/{session_id}/exec", dependencies=[Depends(require_api_token)])
ui = APIRouter(prefix="/sessions/{session_id}/execution", dependencies=[Depends(require_ui_auth)])

type P = Annotated[Platform, Depends(get_platform)]


class Link(BaseModel):
    key: str
    refs: list[str] = Field(min_length=1)


class StatusChange(BaseModel):
    key: str
    status: Literal["in_progress", "done", "blocked", "pending"]
    note: str = ""


class Finish(BaseModel):
    force: bool = False


async def _status(request: Request, session_id: str, platform: Platform, status: int = 200) -> Response:
    view = await service.view(platform.uow, session_id)
    data = {
        "steps": [s.model_dump() for s in view.steps],
        "commits": [c.model_dump() for c in view.commits],
        "files": {key: [f.model_dump() for f in files] for key, files in view.files.items()},
        "progress": view.progress.model_dump(),
    }
    markdown = core.render_status(view.session, view.steps, view.commits, platform.settings.person.actor)
    if view.session.paused_at and view.session.phase == "execute":  # the user's turn: do they see it?
        markdown += unwatched_note(request, session_id)
    return respond(request, markdown, data, status=status)


# --- API ---------------------------------------------------------------------


@api.get("")
async def status(request: Request, session_id: str, platform: P) -> Response:
    return await _status(request, session_id, platform)


@api.get("/next")
async def next_step(request: Request, session_id: str, platform: P) -> Response:
    view = await service.next_step(platform.uow, session_id, platform.settings.person.actor)
    step = core.next_step(view.steps)
    return respond(request, core.render_next(view.steps), step.model_dump() if step else {})


@api.post("/commits")
async def link(request: Request, session_id: str, body: Link, platform: P) -> Response:
    await service.link(platform.uow, session_id, body.key, body.refs)
    await service.read_worktree(platform.uow, session_id)  # what was uncommitted a moment ago is in the commit now
    return await _status(request, session_id, platform, status=201)


@api.post("/steps")
async def change_status(request: Request, session_id: str, body: StatusChange, platform: P) -> Response:
    await service.set_status(platform.uow, session_id, body.key, body.status, body.note)
    return await _status(request, session_id, platform)


@api.post("/scan")
async def scan(request: Request, session_id: str, platform: P) -> Response:
    linked = await service.scan(platform.uow, session_id)
    await service.read_worktree(platform.uow, session_id)
    view = await service.view(platform.uow, session_id)
    head = f"Linked {len(linked)} commit(s) from Plan-Step trailers.\n\n"
    return respond(
        request,
        head + core.render_status(view.session, view.steps, view.commits, platform.settings.person.actor),
        [c.model_dump() for c in linked],
    )


@api.get("/wait")
async def wait(request: Request, session_id: str, platform: P, timeout: float | None = None) -> Response:
    """Block while the user has paused the execution."""
    current = await while_watched(
        request, session_id, service.wait_for_resume(platform.uow, platform.feed, session_id, wait_timeout(timeout))
    )
    if current is None:
        markdown = "Still paused (the user has not resumed). Run `bbq-me exec wait` again to keep waiting.\n"
        markdown += unwatched_note(request, session_id)
        return respond(request, markdown, {"status": "paused"}, status=408)
    markdown = (
        "The execution runs (the user resumed or never paused). Read new comments first: "
        "`bbq-me feedback`.\n\n" + core.render_next(current.steps)
    )
    return respond(request, markdown, {"status": "running"})


@api.post("/finish")
async def finish(request: Request, session_id: str, body: Finish, platform: P) -> Response:
    await service.finish(platform.uow, session_id, body.force)
    return respond(request, "Execution finished; the session is done. Thank you!\n", {"status": "done"})


# --- UI ----------------------------------------------------------------------


@ui.get("")
async def region(
    request: Request, session_id: str, platform: P, focus: str | None = None, scroll: bool = False
) -> Response:
    """One step in full, the others as a list; `focus` (a step the user picked) survives live refreshes."""
    view = await service.view(platform.uow, session_id)
    step, picked = core.focus(view.session, view.steps, view.commits, focus)
    return render(
        request,
        "execution/region.html",
        session_id=session_id,
        view=view,
        activity=core.activity(view.steps),
        focus=step,
        picked=picked,  # False: the view follows the agent from step to step
        scroll=scroll,
    )


@ui.post("/pause")
async def pause(request: Request, session_id: str, platform: P, focus: Annotated[str, Form()] = "") -> Response:
    await service.pause(platform.uow, session_id, platform.settings.person.actor)
    return await region(request, session_id, platform, focus)


@ui.post("/resume")
async def resume(request: Request, session_id: str, platform: P, focus: Annotated[str, Form()] = "") -> Response:
    await service.resume(platform.uow, session_id, platform.settings.person.actor)
    return await region(request, session_id, platform, focus)


@ui.get("/commits/{sha}")
async def commit_diff(request: Request, session_id: str, sha: str, platform: P) -> Response:
    view = await service.view(platform.uow, session_id)
    diff = await service.diff_of(platform.uow, session_id, sha, platform.settings.home)
    return render(
        request,
        "execution/diff.html",
        session_id=session_id,
        sha=sha,
        diff=diff,
        commented="|".join(view.line_comments.get(sha, [])),
    )


@ui.get("/commits/{sha}/wide")
async def commit_wide(request: Request, session_id: str, sha: str, platform: P) -> Response:
    """The commit's changes for the wide dialog: the same diff with the whole window to itself."""
    view = await service.view(platform.uow, session_id)
    diff = await service.diff_of(platform.uow, session_id, sha, platform.settings.home)
    linked = next(c for c in view.commits if c.sha == sha)  # `diff_of` refused a commit that is not linked
    return render(
        request,
        "execution/wide.html",
        session_id=session_id,
        sha=sha,
        commit=linked,
        step=next((s for s in view.steps if s.key == linked.step_key), None),
        diff=diff,
        commented="|".join(view.line_comments.get(sha, [])),
    )


@ui.get("/commits/{sha}/comment")
async def comment_on_line(
    request: Request, session_id: str, sha: str, file: str, line: int, side: Literal["old", "new"], platform: P
) -> Response:
    """A diff line was clicked: hand over to the feedback slice's form (hypermedia, no import)."""
    diff = await service.diff_of(platform.uow, session_id, sha, platform.settings.home)
    quote = core.diff_line(diff, file, side, line) if diff is not None else None
    query = {"target": f"exec:line:{sha}:{side}:{line}:{file}", "label": f"{file}:{line} ({sha[:8]})"}
    if quote is not None:
        query["quote"] = quote
    return RedirectResponse(f"/ui/sessions/{session_id}/feedback/new?{urlencode(query)}", status_code=303)


def subscribe(bus: EventBus) -> None:
    for kind in ("session.started", "session.updated", "session.phase_changed"):
        bus.subscribe(kind, service.on_session_event)
    bus.subscribe("plan.approved", service.on_plan_approved)
    for kind in ("feedback.comment_added", "feedback.comment_resolved", "feedback.comment_reopened"):
        bus.subscribe(kind, service.on_feedback_event)


async def _scanner(platform: Platform) -> None:
    with contextlib.suppress(Exception):  # older commits without their files are no reason not to scan
        await service.backfill_files(platform.uow, platform.settings.home)
    await service.scan_forever(platform.uow, platform.settings.home)


SLICE = Slice(
    name="execution", directory=Path(__file__).parent, api=api, ui=ui, subscribe=subscribe, background=[_scanner]
)
