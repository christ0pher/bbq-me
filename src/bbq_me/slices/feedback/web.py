"""Feedback: HTTP (imperative shell)."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response
from pydantic import BaseModel

from bbq_me.platform.slice import Slice
from bbq_me.platform.web import (
    Platform,
    get_platform,
    render,
    require_api_token,
    require_ui_auth,
    respond,
    wait_timeout,
)
from bbq_me.slices.feedback import core, service
from bbq_me.slices.feedback.core import NewComment

api = APIRouter(prefix="/sessions/{session_id}/feedback", dependencies=[Depends(require_api_token)])
ui = APIRouter(prefix="/sessions/{session_id}/feedback", dependencies=[Depends(require_ui_auth)])

type P = Annotated[Platform, Depends(get_platform)]


class Reply(BaseModel):
    body: str


# --- API ---------------------------------------------------------------------


@api.get("")
async def unread(
    request: Request,
    session_id: str,
    platform: P,
    peek: bool = False,
    wait: bool = False,
    timeout: float | None = None,
) -> Response:
    if wait:
        comments = await service.wait_for_unread(platform.uow, platform.feed, session_id, wait_timeout(timeout), peek)
        if not comments:
            return respond(request, "No new comments yet.\n", {"status": "timeout", "comments": []}, status=408)
    else:
        comments = await service.take_unread(platform.uow, session_id, peek)
    me = platform.settings.person.actor
    return respond(request, core.render_unread(comments, me), [c.model_dump() for c in comments])


@api.get("/all")
async def all_threads(request: Request, session_id: str, platform: P) -> Response:
    threads = await service.threads(platform.uow, session_id)
    return respond(request, core.render_all(threads, platform.settings.person.actor), [t.model_dump() for t in threads])


@api.post("/{comment_id}/reply")
async def reply(request: Request, session_id: str, comment_id: str, body: Reply, platform: P) -> Response:
    comment = await service.reply(platform.uow, session_id, comment_id, body.body)
    return respond(request, f"Replied to {comment_id}.\n", comment, status=201)


@api.post("/{comment_id}/resolve")
async def resolve_api(request: Request, session_id: str, comment_id: str, platform: P) -> Response:
    comment = await service.resolve(platform.uow, session_id, comment_id, True, "agent")
    return respond(request, f"Resolved {comment_id}.\n", comment)


# --- UI ----------------------------------------------------------------------


@ui.get("")
async def region(request: Request, session_id: str, platform: P) -> Response:
    threads = await service.threads(platform.uow, session_id)
    return render(request, "feedback/region.html", session_id=session_id, threads=threads)


@ui.get("/thread")
async def thread(
    request: Request,
    session_id: str,
    platform: P,
    target: str | None = None,
    prefix: str | None = None,
    quote: bool = True,
) -> Response:
    """Comments on one target, or on every target starting with `prefix` (e.g. all lines of a commit).
    `quote=false`: the quoted text is right beside the thread (a line of the ADR), do not repeat it."""
    threads = await service.threads(platform.uow, session_id, target, prefix)
    return render(
        request,
        "feedback/thread.html",
        session_id=session_id,
        threads=threads,
        compact=target is not None,
        quote=quote,
    )


@ui.get("/new")
async def new_form(
    request: Request, session_id: str, target: str, label: str = "", quote: str | None = None
) -> Response:
    return render(request, "feedback/form.html", session_id=session_id, target=target, label=label, quote=quote)


@ui.post("")
async def create(
    request: Request,
    session_id: str,
    platform: P,
    target: Annotated[str, Form()],
    body: Annotated[str, Form()],
    label: Annotated[str, Form()] = "",
    quote: Annotated[str | None, Form()] = None,
) -> Response:
    new = NewComment(target=target, label=label, quote=quote, body=body)
    await service.add(platform.uow, session_id, new, platform.settings.person.actor)
    # app.js closes the dialog on this event; the regions refresh through SSE.
    return render(request, "feedback/saved.html", headers={"HX-Trigger": "comment-saved"})


@ui.post("/{comment_id}/resolve")
async def resolve_ui(
    request: Request, session_id: str, comment_id: str, platform: P, resolved: Annotated[bool, Form()] = True
) -> Response:
    await service.resolve(platform.uow, session_id, comment_id, resolved, platform.settings.person.actor)
    return Response(status_code=204)


SLICE = Slice(name="feedback", directory=Path(__file__).parent, api=api, ui=ui)
