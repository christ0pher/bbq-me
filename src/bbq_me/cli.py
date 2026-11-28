"""`bbq-me`: the root command (composition root of the CLI, ADR 0004).

Server commands live here; each slice adds its own command group.
"""

import asyncio
import json
import os
import sys
import webbrowser
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import httpx
import typer

from bbq_me import __version__
from bbq_me.platform import discovery
from bbq_me.platform.cli import EXIT_NO_SERVER, fail, request, state
from bbq_me.platform.config import STATE_DIR, load_settings, project_root
from bbq_me.slices.execution.cli import app as exec_app
from bbq_me.slices.feedback.cli import app as feedback_app
from bbq_me.slices.grill.cli import app as grill_app
from bbq_me.slices.plan.cli import app as plan_app
from bbq_me.slices.session.cli import app as session_app

app = typer.Typer(
    name="bbq-me",
    help=(
        "Plan with the user through a live web UI: grill -> plan -> execute.\n\n"
        "Output is Markdown; pass --json for JSON. Exit codes: 0 ok, 2 refused, 3 wait timed out "
        "(run it again), 4 no server."
    ),
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)
app.add_typer(session_app, name="session")
app.add_typer(grill_app, name="grill")
app.add_typer(plan_app, name="plan")
app.add_typer(exec_app, name="exec")
app.add_typer(feedback_app, name="feedback")


@app.callback()
def root(
    ctx: typer.Context,
    json_output: Annotated[bool, typer.Option("--json", help="JSON instead of Markdown.")] = False,
    url: Annotated[str | None, typer.Option(envvar="BBQ_ME_URL", help="Server URL (default: discovery).")] = None,
    session: Annotated[
        str | None, typer.Option(envvar="BBQ_ME_SESSION", help="Session id (default: current session).")
    ] = None,
) -> None:
    cli = state(ctx)
    cli.json, cli.url, cli.session = json_output, url, session


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(__version__)


@app.command()
def serve(
    ctx: typer.Context,
    port: Annotated[int | None, typer.Option(help="Preferred port (default 8765; any free port if taken).")] = None,
    host: Annotated[str | None, typer.Option(help="Bind address (default 127.0.0.1).")] = None,
    no_browser: Annotated[bool, typer.Option("--no-browser", help="Do not open the UI.")] = False,
    database_url: Annotated[str | None, typer.Option(help="sqlite:///path or postgresql://...")] = None,
    adr_dir: Annotated[str | None, typer.Option(help="Where ADRs go (default docs/adr).")] = None,
) -> None:
    """CLI-001: run the server for this repository.

    The first stdout line says where it listens (JSON with --json).
    """
    import uvicorn

    from bbq_me.app import create_app

    settings = load_settings(overrides={"port": port, "host": host, "database_url": database_url, "adr_dir": adr_dir})
    existing = discovery.read(settings.state_dir)
    if existing is not None:
        fail(f"a server for {settings.root} already runs at {existing.url} (pid {existing.pid})", 2)
    bound = discovery.free_port(settings.host, settings.port)
    token = discovery.new_token()
    url = f"http://{settings.host}:{bound}"
    info = discovery.ServerInfo(
        url=url,
        port=bound,
        pid=os.getpid(),
        token=token,
        root=str(settings.root),
        started_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    config = uvicorn.Config(
        create_app(settings, token),
        host=settings.host,
        port=bound,
        log_level="warning",
        timeout_graceful_shutdown=1,
    )
    server = uvicorn.Server(config)
    login_url = f"{url}/login?token={quote(token)}"

    async def run() -> None:
        task = asyncio.create_task(server.serve())
        while not server.started and not task.done():  # noqa: ASYNC110 (uvicorn exposes only a flag)
            await asyncio.sleep(0.05)
        if server.started:
            discovery.write(settings.state_dir, info)
            discovery.register(info)
            if state(ctx).json:
                typer.echo(json.dumps({"event": "listening", "url": url, "root": str(settings.root)}))
            else:
                typer.echo(f"bbq-me listening on {url} for {settings.root}")
            sys.stdout.flush()
            if not no_browser and settings.open_browser:
                webbrowser.open(login_url)
        await task

    try:
        asyncio.run(run())
    finally:
        discovery.remove(settings.state_dir, os.getpid())
        discovery.unregister(os.getpid())


@app.command("open")
def open_ui(
    ctx: typer.Context,
    print_only: Annotated[bool, typer.Option("--print", help="Only print the login URL.")] = False,
) -> None:
    """CLI-002: open the web UI (logs the browser in); with `--session`, that session's page."""
    info = discovery.read(project_root(Path.cwd()) / STATE_DIR)
    if info is None:
        fail("no running bbq-me server for this repository; start it with `bbq-me serve`.", EXIT_NO_SERVER)
    login_url = f"{info.url}/login?token={quote(info.token)}"
    session = state(ctx).session
    if session:
        login_url += f"&next={quote(f'/ui/sessions/{session}', safe='')}"
    typer.echo(login_url)
    if not print_only:
        webbrowser.open(login_url)


def _waiting(info: discovery.ServerInfo) -> str:
    """How many sessions of that server wait for the user, asked over its API."""
    try:
        response = httpx.get(
            f"{info.url}/api/sessions",
            headers={"Authorization": f"Bearer {info.token}", "Accept": "application/json"},
            timeout=3.0,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        return "?"
    sessions = response.json()
    return str(sum(1 for s in sessions if s.get("waiting_for") and s.get("phase") != "done"))


@app.command()
def servers(ctx: typer.Context) -> None:
    """CLI-006: the bbq-me servers running on this machine, one per repository (ADR 0011)."""
    running = discovery.running()
    if state(ctx).json:
        typer.echo(json.dumps([{"root": s.root, "url": s.url, "pid": s.pid, "waiting": _waiting(s)} for s in running]))
        return
    if not running:
        typer.echo("No bbq-me server runs on this machine. Start one in a repository with `bbq-me serve`.")
        return
    lines = ["| repository | URL | waiting for you |", "|---|---|---|"]
    lines += [f"| `{s.root}` | {s.url} | {_waiting(s)} |" for s in running]
    lines += ["", "Open one in the browser with `bbq-me open` in its repository, or from the menu in the UI."]
    typer.echo("\n".join(lines))


@app.command()
def status(ctx: typer.Context) -> None:
    """CLI-003: server, project and ADR directory."""
    from bbq_me.platform.cli import emit

    emit(request(ctx, "GET", "/api/status"))


@app.command()
def watch(
    ctx: typer.Context,
    topics: Annotated[
        list[str] | None, typer.Option("--topic", help="grill, plan, execution, feedback, session (repeatable).")
    ] = None,
    all_sessions: Annotated[bool, typer.Option("--all", help="Events of every session.")] = False,
    after: Annotated[int | None, typer.Option(help="Replay events after this id.")] = None,
) -> None:
    """CLI-004: stream events as they happen (one line each) until interrupted.

    Run it in the background to be told about the user's comments, reorders and
    approvals the moment they happen.
    """
    from bbq_me.platform.cli import _server, session_id

    cli = state(ctx)
    base, token = _server(cli)
    params: dict[str, object] = {"topics": topics or None, "after": after}
    if not all_sessions:
        params["session"] = session_id(ctx)
    headers = {"Authorization": f"Bearer {token}", "Accept": "text/event-stream"}
    try:
        with httpx.stream(
            "GET",
            f"{base}/api/events",
            params={k: v for k, v in params.items() if v is not None},
            headers=headers,
            timeout=httpx.Timeout(10.0, read=None),
        ) as response:
            for line in response.iter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line.removeprefix("data: "))
                if cli.json:
                    typer.echo(json.dumps(event))
                else:
                    summary = event["payload"].get("summary") or event["payload"].get("title") or ""
                    typer.echo(f"- [{event['id']}] {event['kind']} ({event['session_id']}) {summary}".rstrip())
                sys.stdout.flush()
    except httpx.ConnectError:
        fail(f"cannot reach the bbq-me server at {base}", EXIT_NO_SERVER)
    except KeyboardInterrupt:
        pass


def main() -> None:
    app()
