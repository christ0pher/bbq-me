"""Web plumbing shared by every slice: platform state, auth, content negotiation,
templates, Markdown rendering and SSE. No business logic lives here."""

import asyncio
import hmac
from collections.abc import AsyncIterator, Callable, Coroutine, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from jinja2 import ChoiceLoader, Environment, FileSystemLoader, PrefixLoader, select_autoescape
from markdown_it import MarkdownIt
from markupsafe import Markup, escape
from mdit_py_plugins.tasklists import tasklists_plugin
from pydantic import BaseModel, ValidationError

from bbq_me.kernel import person_name
from bbq_me.platform import i18n
from bbq_me.platform.config import Settings
from bbq_me.platform.db import Database
from bbq_me.platform.events import ChangeFeed, EventBus, StoredEvent, UnitOfWork
from bbq_me.platform.presence import Presence

PLATFORM_DIR = Path(__file__).resolve().parent
AUTH_COOKIE = "bbq_me_auth"
LANG_COOKIE = "lang"
SSE_KEEPALIVE_SECONDS = 15.0


@dataclass
class Platform:
    """Everything a slice's shell needs from the running server."""

    settings: Settings
    db: Database
    bus: EventBus
    uow: UnitOfWork
    feed: ChangeFeed
    templates: Environment
    token: str
    presence: Presence = field(default_factory=Presence)  # which sessions a browser tab shows (ADR 0013)


def get_platform(request: Request) -> Platform:
    return request.app.state.platform


# --- auth -----------------------------------------------------------------


def token_ok(platform: Platform, candidate: str | None) -> bool:
    """In constant time, and as bytes: `compare_digest` refuses text that is not ASCII."""
    return candidate is not None and hmac.compare_digest(candidate.encode(), platform.token.encode())


def local_path(target: str, default: str) -> str:
    """Where a link or form may send the browser next: a path on this server, else `default`.

    Browsers read `//host`, `///host` and `/\\host` as another site: a backslash is a slash
    to them, so it is one here before anything is checked. They also drop tabs and line
    breaks first (`urlparse` does the same, so `/<tab>/host` shows its host here).

    Written the way code scanning knows a checked redirect (CodeQL, py/url-redirection):
    backslashes replaced, then no `netloc` in what `urlparse` reads. `urlsplit` or a test for
    a backslash would do the same and be reported."""
    path = target.replace("\\", "/")
    if not path.startswith("/") or path.startswith("//"):
        return default
    try:
        parts = urlparse(path)
    except ValueError:  # e.g. a broken IPv6 host
        return default
    if not parts.netloc and not parts.scheme:
        return path
    return default


def require_api_token(request: Request) -> None:
    """Dependency for /api: `Authorization: Bearer <token from .bbq-me/server.json>`."""
    header = request.headers.get("authorization", "")
    scheme, _, candidate = header.partition(" ")
    if scheme.lower() != "bearer" or not token_ok(get_platform(request), candidate):
        raise ApiError(401, "Missing or wrong token. The CLI reads it from .bbq-me/server.json.")


def auth_cookie(request: Request) -> str:
    """The UI cookie's name. Browsers keep cookies per host, not per port: several servers on
    127.0.0.1 would log each other out with one name (ADR 0011)."""
    port = request.url.port
    return f"{AUTH_COOKIE}_{port}" if port else AUTH_COOKIE


def require_ui_auth(request: Request) -> None:
    """Dependency for /ui: the cookie set by the one-time login URL (`bbq-me open`)."""
    cookie = request.cookies.get(auth_cookie(request)) or request.cookies.get(AUTH_COOKIE)
    if not token_ok(get_platform(request), cookie):
        raise HTTPException(status_code=401, detail="Open the UI with `bbq-me open`.")


# --- API responses: Markdown by default, JSON on request ---------------------


class ApiError(Exception):
    def __init__(self, status: int, message: str, data: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.data = data or {}


def wants_json(request: Request) -> bool:
    return "application/json" in request.headers.get("accept", "")


def respond(
    request: Request,
    markdown: str,
    data: BaseModel | dict[str, Any] | list[Any],
    status: int = 200,
    headers: dict[str, str] | None = None,
) -> Response:
    """Markdown (the default, cheap for agents) or JSON (`--json`)."""
    if wants_json(request):
        payload = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
        return JSONResponse(payload, status_code=status, headers=headers)
    return PlainTextResponse(markdown, status_code=status, media_type="text/markdown", headers=headers)


async def read_document[T: BaseModel](request: Request, model: type[T], parse: Callable[[str], T]) -> T:
    """A request body that is Markdown (default, parsed by the slice's core) or JSON (`--json`)."""
    body = (await request.body()).decode()
    if request.headers.get("content-type", "").startswith("application/json"):
        return model.model_validate_json(body)
    try:
        return parse(body)
    except ValidationError as exc:
        raise ApiError(422, "; ".join(str(e["msg"]).removeprefix("Value error, ") for e in exc.errors())) from exc
    except ValueError as exc:
        raise ApiError(422, str(exc)) from exc


def wait_timeout(timeout: float | None, default: float = 600.0) -> float:
    """Server-side wait limit for blocking CLI commands; `0` means the maximum (1 hour)."""
    if timeout is None:
        return default
    return 3600.0 if timeout <= 0 else min(timeout, 3600.0)


# --- is the user looking? (ADR 0013) ------------------------------------------


class TabClosed(Exception):
    """A blocking wait ended because the last browser tab that showed the session went away."""

    def __init__(self, session_id: str) -> None:
        super().__init__(f"no browser tab shows session {session_id} any more")
        self.session_id = session_id


def session_url(request: Request, session_id: str) -> str:
    return f"{request.base_url}ui/sessions/{session_id}"


def _reopen(request: Request, session_id: str) -> str:
    return (
        f"Tell them in the chat, with the link {session_url(request, session_id)} "
        f"(or open it in their browser: `bbq-me --session {session_id} open`)"
    )


def unwatched_note(request: Request, session_id: str) -> str:
    """For replies that hand the turn to the user: a paragraph that says when no browser tab
    shows the session, so the agent says in the chat what waits there. Empty when one does."""
    if get_platform(request).presence.watched(session_id):
        return ""
    return (
        "\n**No browser tab shows this session right now**, so the user does not see what waits for them. "
        f"{_reopen(request, session_id)}.\n"
    )


async def while_watched[T](request: Request, session_id: str, waiting: Coroutine[Any, Any, T]) -> T:
    """Run a blocking CLI wait for the user. It ends with `TabClosed` when the last browser tab
    that showed the session goes away meanwhile: the agent should not wait for someone who no
    longer sees the question. A wait that starts without a tab just waits (`unwatched_note`
    already told the agent)."""
    wait = asyncio.ensure_future(waiting)
    closed = asyncio.ensure_future(get_platform(request).presence.closed(session_id))
    try:
        await asyncio.wait({wait, closed}, return_when=asyncio.FIRST_COMPLETED)
        if wait.done():
            return wait.result()
        raise TabClosed(session_id)
    finally:
        for task in (wait, closed):
            task.cancel()
        await asyncio.gather(wait, closed, return_exceptions=True)


def tab_closed_response(request: Request, error: TabClosed) -> Response:
    """Like a wait that timed out (408, exit code 3): the agent tells the user, then waits again."""
    markdown = (
        "**The user closed the browser tab of this session** (or went elsewhere in it): nothing shows it now, "
        f"so they do not see what waits for them. {_reopen(request, error.session_id)}, "
        "then run the same wait again.\n"
    )
    data = {"status": "tab_closed", "url": session_url(request, error.session_id)}
    return respond(request, markdown, data, status=408)


def api_error_response(request: Request, error: ApiError) -> Response:
    if wants_json(request):
        return JSONResponse({"error": error.message, **error.data}, status_code=error.status)
    return PlainTextResponse(f"**Error:** {error.message}\n", status_code=error.status, media_type="text/markdown")


# --- templates and Markdown --------------------------------------------------


def normalise_diff(text: str, path: str) -> str:
    """Make a diff snippet from a plan or ADR parseable for diff2html (file headers, hunk header)."""
    lines = text.rstrip("\n").splitlines()
    if any(line.startswith(("diff --git", "--- ")) for line in lines):
        return text
    if not any(line.startswith("@@") for line in lines):
        body = [line if line[:1] in (" ", "+", "-") else f" {line}" for line in lines]
        old = sum(1 for line in body if line[:1] in (" ", "-"))
        new = sum(1 for line in body if line[:1] in (" ", "+"))
        lines = [f"@@ -1,{old} +1,{new} @@", *body]
    return "\n".join([f"--- a/{path}", f"+++ b/{path}", *lines]) + "\n"


def _render_fence(self: Any, tokens: Any, idx: int, options: Any, env: Any) -> str:
    """```diff fences become diff2html widgets (app.js draws them); others stay code blocks."""
    token = tokens[idx]
    info = token.info.strip().split(maxsplit=1)
    if info and info[0] == "diff":
        diff = normalise_diff(token.content, info[1] if len(info) > 1 else "snippet")
        return (
            '<div class="js-diff not-prose my-3" data-format="line-by-line">'
            f'<template>{escape(diff)}</template><div class="js-diff-target"></div></div>\n'
        )
    return self.fence(tokens, idx, options, env)


def _render_link_open(self: Any, tokens: Any, idx: int, options: Any, env: Any) -> str:
    """Links to the web open in a new tab: the user keeps their place in bbq-me."""
    token = tokens[idx]
    if str(token.attrGet("href") or "").startswith(("http://", "https://")):
        token.attrSet("target", "_blank")
        token.attrSet("rel", "noopener noreferrer")
    return self.renderToken(tokens, idx, options, env)


_markdown = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table").use(tasklists_plugin)
_markdown.add_render_rule("fence", _render_fence)  # bound as a renderer method
_markdown.add_render_rule("link_open", _render_link_open)


def render_markdown(text: str) -> Markup:
    """Markdown to HTML for the UI. Raw HTML in the source is escaped, not rendered."""
    return Markup(_markdown.render(text))  # noqa: S704 (markdown-it escapes raw HTML: html=False)


def render_markdown_inline(text: str) -> Markup:
    """One line of Markdown (code spans, emphasis) without a wrapping paragraph: titles, labels."""
    return Markup(_markdown.renderInline(text))  # noqa: S704 (html=False, as above)


@dataclass(frozen=True)
class MarkdownBlock:
    """One block of a Markdown document, rendered on its own (see `markdown_blocks`)."""

    line: int  # first source line, 1-based
    kind: str  # h1 … h6, p, li, pre, quote, table, hr
    html: Markup
    source: str  # the block's Markdown
    title: str = ""  # headings: the heading's inline Markdown


_BLOCK_KINDS = {
    "paragraph_open": "p",
    "fence": "pre",
    "code_block": "pre",
    "blockquote_open": "quote",
    "table_open": "table",
    "hr": "hr",
}


def markdown_blocks(text: str) -> list[MarkdownBlock]:
    """A document as its top-level blocks, lists as one block per item: the units a reader
    comments on. Each block knows its source lines, so a comment can name them."""
    env: dict[str, Any] = {}
    tokens = _markdown.parse(text, env)
    lines = text.splitlines()
    blocks: list[MarkdownBlock] = []

    def close_of(start: int) -> int:
        level = tokens[start].level
        return next(i for i in range(start + 1, len(tokens)) if tokens[i].level == level and tokens[i].nesting == -1)

    def add(kind: str, part: list[Any], span: list[int] | None, title: str = "") -> None:
        first, last = span or (0, 0)
        source = "\n".join(lines[first:last]).strip("\n")
        html = Markup(_markdown.renderer.render(part, _markdown.options, env))  # noqa: S704 (html=False)
        blocks.append(MarkdownBlock(line=first + 1, kind=kind, html=html, source=source, title=title))

    index = 0
    while index < len(tokens):
        token = tokens[index]
        end = close_of(index) if token.nesting == 1 else index
        if token.type in ("bullet_list_open", "ordered_list_open"):
            item = index + 1
            while item < end:
                item_end = close_of(item)
                attrs = dict(token.attrs)
                if token.type == "ordered_list_open" and tokens[item].info:
                    attrs["start"] = tokens[item].info  # each item is its own list: keep its number
                opener = token.copy(attrs=attrs)
                add("li", [opener, *tokens[item : item_end + 1], tokens[end]], tokens[item].map)
                item = item_end + 1
        elif token.type == "heading_open":
            add(token.tag, tokens[index : end + 1], token.map, title=tokens[index + 1].content)
        else:
            add(_BLOCK_KINDS.get(token.type, "p"), tokens[index : end + 1], token.map)
        index = end + 1
    return blocks


def build_templates(slice_template_dirs: dict[str, Path]) -> Environment:
    """`platform/...` and `<slice>/...` template names, one loader per slice."""
    prefixes = {name: FileSystemLoader(path) for name, path in slice_template_dirs.items() if path.is_dir()}
    env = Environment(
        loader=ChoiceLoader([PrefixLoader({"platform": FileSystemLoader(PLATFORM_DIR / "templates"), **prefixes})]),
        autoescape=select_autoescape(["html"]),
        extensions=["jinja2.ext.i18n"],
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["markdown"] = render_markdown
    env.filters["inline"] = render_markdown_inline
    env.install_null_translations(newstyle=True)  # replaced per request in `render`
    return env


def language(request: Request) -> str:
    platform = get_platform(request)
    return i18n.negotiate(
        request.headers.get("accept-language"), request.cookies.get(LANG_COOKIE), platform.settings.language
    )


def render(
    request: Request, template: str, status: int = 200, headers: dict[str, str] | None = None, **context: Any
) -> HTMLResponse:
    platform = get_platform(request)
    lang = language(request)
    translations = i18n.translations(lang)

    # Jinja's "newstyle" gettext: `_('Step %(n)s', n=3)` formats after translating.
    def gettext(message: str, **variables: Any) -> str:
        text = translations.gettext(message)
        return text % variables if variables else text

    def ngettext(singular: str, plural: str, num: int, **variables: Any) -> str:
        return translations.ngettext(singular, plural, num) % {"num": num, **variables}

    html = platform.templates.get_template(template).render(
        request=request,
        lang=lang,
        gettext=gettext,
        ngettext=ngettext,
        _=gettext,
        me=platform.settings.person.actor,  # who this server acts for (ADR 0011)
        person_name=person_name,
        **context,
    )
    return HTMLResponse(html, status_code=status, headers=headers)


# --- server-sent events -----------------------------------------------------


def sse_message(event: str, data: str, event_id: int | None = None) -> str:
    lines = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.extend(f"data: {line}" for line in (data.splitlines() or [""]))
    return "\n".join(lines) + "\n\n"


def sse_response(
    request: Request,
    session_id: str | None,
    topics: Iterable[str] | None,
    format_event: Callable[[StoredEvent], str],
    after_id: int | None = None,
    tab: bool = False,
) -> StreamingResponse:
    """Stream matching committed events from the change feed.

    Resumes after `Last-Event-ID` (set by the browser/htmx on reconnect) or
    `after_id`; a new stream starts at the current end of the outbox.

    `tab`: the stream of a browser tab that shows the session; while it is open
    the session counts as watched (ADR 0013).
    """
    platform = get_platform(request)
    topic_list = list(topics) if topics else None
    last_event_id = request.headers.get("last-event-id")

    async def events() -> AsyncIterator[str]:
        after = int(last_event_id) if last_event_id and last_event_id.isdigit() else after_id
        if after is None:
            after = await platform.feed.last_id()
        yield ": connected\n\n"
        while True:
            event = await platform.feed.wait(after, SSE_KEEPALIVE_SECONDS, session_id, topic_list)
            if event is None:
                yield ": keepalive\n\n"
                continue
            after = event.id
            yield format_event(event)

    async def body() -> AsyncIterator[str]:
        if not (tab and session_id):
            async for chunk in events():
                yield chunk
            return
        with platform.presence.stream(session_id):  # ends when the browser drops the connection
            async for chunk in events():
                yield chunk

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def ui_event(event: StoredEvent) -> str:
    """For htmx: a named `<topic>-changed` DOM event; regions re-fetch themselves."""
    return sse_message(f"{event.topic}-changed", event.kind, event.id)
