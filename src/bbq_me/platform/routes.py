"""Platform endpoints: login, language, the event streams. No business logic."""

import json
import os
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response

from bbq_me.platform import discovery, i18n
from bbq_me.platform.events import StoredEvent
from bbq_me.platform.web import (
    LANG_COOKIE,
    auth_cookie,
    get_platform,
    render,
    require_api_token,
    require_ui_auth,
    sse_message,
    sse_response,
    ui_event,
)

router = APIRouter()


@router.get("/")
async def index() -> Response:
    return RedirectResponse("/ui/sessions", status_code=303)


@router.get("/login")
async def login(request: Request, token: str, next: str = "/ui/sessions") -> Response:
    """The one-time URL `bbq-me serve`/`open` launches: sets the UI cookie."""
    platform = get_platform(request)
    if token != platform.token:
        return PlainTextResponse("Wrong token. Run `bbq-me open`.", status_code=401)
    target = next if next.startswith("/") and not next.startswith("//") else "/ui/sessions"
    response = RedirectResponse(target, status_code=303)
    response.set_cookie(auth_cookie(request), token, httponly=True, samesite="strict", max_age=60 * 60 * 24 * 30)
    return response


@router.post("/ui/lang")
async def set_language(lang: Annotated[str, Form()], next: Annotated[str, Form()] = "/") -> Response:
    target = next if next.startswith("/") and not next.startswith("//") else "/"
    response = RedirectResponse(target, status_code=303)
    if lang in i18n.LANGUAGES:
        response.set_cookie(LANG_COOKIE, lang, samesite="strict", max_age=60 * 60 * 24 * 365)
    return response


@router.get("/ui/servers", dependencies=[Depends(require_ui_auth)])
async def servers(request: Request) -> Response:
    """The user's other running servers (one per repository), each through its own login (ADR 0011).

    The links carry those servers' tokens; this page is only served to the logged-in user
    of this machine, who can read the registry files anyway."""
    others = [
        {"name": Path(info.root).name, "port": info.port, "login": f"{info.url}/login?token={quote(info.token)}"}
        for info in discovery.running()
        if info.pid != os.getpid()
    ]
    return render(request, "platform/servers.html", servers=others)


@router.get("/ui/events", dependencies=[Depends(require_ui_auth)])
async def ui_events(request: Request, session: str | None = None, after: int | None = None) -> Response:
    """SSE for htmx: `<topic>-changed` events of one session (or all sessions).

    Pages pass `after` = the newest event id when they were rendered, so nothing
    that happens between rendering and connecting is missed.
    """
    return sse_response(request, session, None, ui_event, after_id=after, tab=True)


@router.post("/ui/presence", dependencies=[Depends(require_ui_auth)])
async def presence(request: Request, session: str, tab: str, state: Literal["hidden", "visible", "left"]) -> Response:
    """A session's page about itself (app.js, [data-presence]): a hidden tab has no event stream,
    so it says that it is still there, and when it leaves (ADR 0013)."""
    get_platform(request).presence.note(session, tab[:64], state)
    return Response(status_code=204)


def _cli_event(event: StoredEvent) -> str:
    data = {"id": event.id, "kind": event.kind, "session_id": event.session_id, "payload": event.payload}
    return sse_message(event.kind, json.dumps(data), event.id)


@router.get("/api/events", dependencies=[Depends(require_api_token)])
async def api_events(
    request: Request,
    session: str | None = None,
    topics: Annotated[list[str] | None, Query()] = None,
    after: int | None = None,
) -> Response:
    """SSE for `bbq-me watch`: full events as JSON."""
    return sse_response(request, session, topics, _cli_event, after_id=after)
