"""Sessions: HTTP (imperative shell). /api for the CLI, /ui for the browser."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse, Response

from bbq_me.platform.config import git_remote
from bbq_me.platform.events import EventBus
from bbq_me.platform.presence import HIDDEN_PING_SECONDS
from bbq_me.platform.slice import Slice
from bbq_me.platform.web import Platform, get_platform, render, require_api_token, require_ui_auth, respond
from bbq_me.slices.session import core, service
from bbq_me.slices.session.core import COMMENT_DELTA, PHASES, TRANSITIONS, WAITING, StartSession, UpdateSession

api = APIRouter(prefix="/sessions", dependencies=[Depends(require_api_token)])
ui = APIRouter(prefix="/sessions", dependencies=[Depends(require_ui_auth)])

type P = Annotated[Platform, Depends(get_platform)]


def _who(platform: Platform) -> tuple[str, str]:
    """The owner and home of a session started through this server (ADR 0011)."""
    return platform.settings.person.actor, platform.settings.home


def _with_remote(command: StartSession) -> StartSession:
    """The UI (and an older CLI) send no remote; the server reads it when the repository is here."""
    if command.remote is not None:
        return command
    return command.model_copy(update={"remote": git_remote(Path(command.repo_path))})


def _ui_url(request: Request, session_id: str) -> str:
    return str(request.url_for("session_page", session_id=session_id))


# --- API ---------------------------------------------------------------------


@api.post("")
async def start_session(request: Request, command: StartSession, platform: P) -> Response:
    session = await service.start(platform.uow, _with_remote(command), *_who(platform))
    return respond(request, core.render_started(session, _ui_url(request, session.id)), session, status=201)


@api.get("")
async def list_sessions(request: Request, platform: P) -> Response:
    sessions = await service.recent(platform.uow)
    return respond(request, core.render_list(sessions), [s.model_dump() for s in sessions])


@api.get("/current")
async def current_session(
    request: Request, platform: P, repo: str | None = None, remote: str | None = None
) -> Response:
    """The latest open session of this server's person; with `repo` (and its `remote`) in that project."""
    project = core.project_of(remote, repo) if repo else None
    session = await service.current(platform.uow, platform.settings.person.actor, project)
    return respond(request, core.render(session), session)


@api.get("/{session_id}")
async def show_session(request: Request, session_id: str, platform: P) -> Response:
    """The session, and whether a browser tab shows it right now (ADR 0013)."""
    session = await service.get(platform.uow, session_id)
    watched = platform.presence.watched(session_id)
    markdown = core.render(session, watched=watched, ui_url=_ui_url(request, session_id))
    return respond(request, markdown, {**session.model_dump(), "watched": watched})


@api.patch("/{session_id}")
async def update_session(request: Request, session_id: str, command: UpdateSession, platform: P) -> Response:
    session = await service.update(platform.uow, session_id, command)
    return respond(request, core.render(session), session)


@api.post("/{session_id}/close")
async def close_session(request: Request, session_id: str, platform: P) -> Response:
    session = await service.close(platform.uow, session_id)
    return respond(request, core.render(session), session)


# --- UI ----------------------------------------------------------------------


@ui.get("")
async def sessions_page(request: Request, platform: P) -> Response:
    sessions = await service.recent(platform.uow)
    return render(
        request,
        "session/list.html",
        sessions=sessions,
        default_repo=str(platform.settings.root),
        last_event_id=await platform.feed.last_id(),
    )


@ui.post("")
async def create_from_ui(
    request: Request,
    platform: P,
    title: Annotated[str, Form()],
    repo_path: Annotated[str, Form()],
    skip_grill: Annotated[bool, Form()] = False,
) -> Response:
    command = StartSession(title=title, repo_path=repo_path, skip_grill=skip_grill)
    session = await service.start(platform.uow, _with_remote(command), *_who(platform))
    return RedirectResponse(_ui_url(request, session.id), status_code=303)


@ui.get("/{session_id}", name="session_page")
async def session_page(request: Request, session_id: str, platform: P) -> Response:
    session = await service.get(platform.uow, session_id)
    return render(
        request,
        "session/page.html",
        session=session,
        phases=PHASES,
        last_event_id=await platform.feed.last_id(),
        presence_every=HIDDEN_PING_SECONDS,
    )


@ui.get("/{session_id}/header")
async def session_header(request: Request, session_id: str, platform: P) -> Response:
    session = await service.get(platform.uow, session_id)
    return render(request, "session/header.html", session=session, phases=PHASES)


def subscribe(bus: EventBus) -> None:
    for kind in TRANSITIONS:
        bus.subscribe(kind, service.on_phase_event)
    for kind in WAITING:
        bus.subscribe(kind, service.on_waiting_event)
    for kind in COMMENT_DELTA:
        bus.subscribe(kind, service.on_comment_event)


async def _backfill(platform: Platform) -> None:
    """Once per start: sessions from before ADR 0011 get their project, owner and home."""
    await service.backfill(platform.uow, git_remote, *_who(platform))


SLICE = Slice(
    name="session", directory=Path(__file__).parent, api=api, ui=ui, subscribe=subscribe, background=[_backfill]
)
