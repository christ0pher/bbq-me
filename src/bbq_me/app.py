"""Composition root: the only module that knows every slice (ADR 0002).

It opens the database, applies migrations, wires event subscriptions and mounts
each slice's routers. Slices themselves never import each other.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from bbq_me import __version__
from bbq_me.kernel import NotFound, Refused
from bbq_me.platform.config import Settings
from bbq_me.platform.db import Database
from bbq_me.platform.db.migrate import migrate
from bbq_me.platform.events import ChangeFeed, EventBus, UnitOfWork
from bbq_me.platform.routes import router as platform_router
from bbq_me.platform.slice import Slice
from bbq_me.platform.web import (
    PLATFORM_DIR,
    ApiError,
    Platform,
    TabClosed,
    api_error_response,
    build_templates,
    respond,
    tab_closed_response,
)
from bbq_me.slices.execution.web import SLICE as EXECUTION
from bbq_me.slices.feedback.web import SLICE as FEEDBACK
from bbq_me.slices.grill.web import SLICE as GRILL
from bbq_me.slices.plan.web import SLICE as PLAN
from bbq_me.slices.session.web import SLICE as SESSION

SLICES: list[Slice] = [SESSION, GRILL, PLAN, EXECUTION, FEEDBACK]


async def open_database(url: str) -> Database:
    if url.startswith("sqlite:///"):
        from bbq_me.platform.db.sqlite import SqliteDatabase

        return await SqliteDatabase.open(url.removeprefix("sqlite:///"))
    if url.startswith(("postgres://", "postgresql://")):
        from bbq_me.platform.db.postgres import PostgresDatabase

        return await PostgresDatabase.open(url)
    raise ValueError(f"unsupported database URL {url!r} (sqlite:///path or postgresql://...)")


def migration_sources(slices: list[Slice]) -> dict[str, Path]:
    return {"platform": PLATFORM_DIR / "migrations", **{s.name: s.migrations for s in slices}}


async def start_platform(settings: Settings, token: str, slices: list[Slice] = SLICES) -> Platform:
    db = await open_database(settings.database)
    await migrate(db, migration_sources(slices))
    bus = EventBus()
    for slice_ in slices:
        if slice_.subscribe:
            slice_.subscribe(bus)
    feed = ChangeFeed(db)
    await feed.start()
    return Platform(
        settings=settings,
        db=db,
        bus=bus,
        uow=UnitOfWork(db, bus),
        feed=feed,
        templates=build_templates({s.name: s.templates for s in slices}),
        token=token,
    )


def create_app(settings: Settings, token: str, slices: list[Slice] = SLICES) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        platform = await start_platform(settings, token, slices)
        app.state.platform = platform
        tasks = [asyncio.create_task(task(platform)) for s in slices for task in s.background]
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await platform.feed.stop()
            await platform.db.close()

    app = FastAPI(title="bbq-me", version=__version__, lifespan=lifespan, docs_url="/api/docs", redoc_url=None)
    app.mount("/static", StaticFiles(directory=PLATFORM_DIR / "static"), name="static")
    app.include_router(platform_router)
    for slice_ in slices:
        if slice_.api:
            app.include_router(slice_.api, prefix="/api")
        if slice_.ui:
            app.include_router(slice_.ui, prefix="/ui")

    @app.get("/api/status")
    async def status(request: Request) -> Response:
        markdown = (
            f"# bbq-me {__version__}\n\n"
            f"- project: `{settings.root}`\n"
            f"- ADR directory: `{settings.adr_dir}`\n"
            f"- database: {request.app.state.platform.db.dialect}\n"
        )
        data = {"version": __version__, "root": str(settings.root), "adr_dir": settings.adr_dir}
        return respond(request, markdown, data)

    def is_api(request: Request) -> bool:
        return request.url.path.startswith("/api/")

    def ui_error(request: Request, status: int, message: str) -> Response:
        html = f'<div role="alert" class="alert alert-error"><span>{_escape(message)}</span></div>'
        if request.headers.get("hx-request"):
            return HTMLResponse(html, status_code=status)
        return HTMLResponse(f'<!doctype html><title>bbq-me</title><main style="padding:2rem">{html}</main>', status)

    def error(request: Request, status: int, message: str) -> Response:
        if is_api(request):
            return api_error_response(request, ApiError(status, message))
        return ui_error(request, status, message)

    @app.exception_handler(ApiError)
    async def on_api_error(request: Request, exc: ApiError) -> Response:
        return api_error_response(request, exc) if is_api(request) else ui_error(request, exc.status, exc.message)

    @app.exception_handler(TabClosed)
    async def on_tab_closed(request: Request, exc: TabClosed) -> Response:
        return tab_closed_response(request, exc)

    @app.exception_handler(NotFound)
    async def on_not_found(request: Request, exc: NotFound) -> Response:
        return error(request, 404, str(exc))

    @app.exception_handler(Refused)
    async def on_refused(request: Request, exc: Refused) -> Response:
        return error(request, 409, str(exc))

    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(request: Request, exc: StarletteHTTPException) -> Response:
        return error(request, exc.status_code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def on_request_invalid(request: Request, exc: RequestValidationError) -> Response:
        return error(request, 422, _validation_message(exc.errors()))

    @app.exception_handler(ValidationError)
    async def on_invalid(request: Request, exc: ValidationError) -> Response:
        return error(request, 422, _validation_message(exc.errors()))

    return app


def _validation_message(errors: object) -> str:
    parts = []
    for err in errors if isinstance(errors, list) else []:
        location = ".".join(str(p) for p in err.get("loc", ()) if p != "body")
        parts.append(f"{location}: {err.get('msg')}" if location else str(err.get("msg")))
    return "; ".join(parts) or "invalid request"


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
