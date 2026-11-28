"""CLI plumbing shared by every slice's commands (ADR 0004).

Every command is one HTTP request to the running server; the server renders the
reply (Markdown by default, JSON with `--json`) and the CLI prints it as is.

Exit codes:
  0  success
  1  unexpected error
  2  the server refused the request (validation, wrong phase, not found)
  3  a wait timed out (re-run the same command to keep waiting)
  4  no running server found
"""

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn

import httpx
import typer

from bbq_me.platform import discovery
from bbq_me.platform.config import STATE_DIR, git_remote, project_root

EXIT_REFUSED = 2
EXIT_TIMEOUT = 3
EXIT_NO_SERVER = 4

# A wait's HTTP request outlives the server-side timeout by this much.
_WAIT_SLACK_SECONDS = 15.0


@dataclass
class CliState:
    json: bool = False
    url: str | None = None
    session: str | None = None


def state(ctx: typer.Context) -> CliState:
    root = ctx.find_root()
    if not isinstance(root.obj, CliState):
        root.obj = CliState()
    return root.obj


def fail(message: str, code: int) -> NoReturn:
    typer.echo(f"**Error:** {message}", err=True)
    raise typer.Exit(code)


def _server(cli: CliState) -> tuple[str, str]:
    """(base url, token): `--url`, else BBQ_ME_URL, else the discovery file."""
    url = cli.url or os.environ.get("BBQ_ME_URL")
    token = os.environ.get("BBQ_ME_TOKEN")
    info = discovery.read(project_root(Path.cwd()) / STATE_DIR)
    if url is None and info is not None:
        url = info.url
    if token is None and info is not None:
        token = info.token
    if url is None or token is None:
        fail(
            "no running bbq-me server for this repository. Start one with "
            "`bbq-me serve` (or `devenv up`), or set BBQ_ME_URL and BBQ_ME_TOKEN.",
            EXIT_NO_SERVER,
        )
    return url.rstrip("/"), token


def request(
    ctx: typer.Context,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: Any = None,
    text_body: str | None = None,
    wait_seconds: float = 0,
) -> httpx.Response:
    cli = state(ctx)
    base, token = _server(cli)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json" if cli.json else "text/markdown",
    }
    content = None
    if text_body is not None:
        headers["Content-Type"] = "text/markdown; charset=utf-8"
        content = text_body.encode()
    try:
        return httpx.request(
            method,
            f"{base}{path}",
            params={k: v for k, v in (params or {}).items() if v is not None},
            json=json_body,
            content=content,
            headers=headers,
            timeout=30.0 + wait_seconds + (_WAIT_SLACK_SECONDS if wait_seconds else 0),
        )
    except httpx.ConnectError:
        fail(f"cannot reach the bbq-me server at {base}. Is it running?", EXIT_NO_SERVER)


def emit(response: httpx.Response) -> None:
    """Print the server's reply and exit with the matching code."""
    text = response.text
    if text:
        stream = sys.stdout if response.is_success or response.status_code == 408 else sys.stderr
        stream.write(text if text.endswith("\n") else text + "\n")
    if response.status_code == 408:
        raise typer.Exit(EXIT_TIMEOUT)
    if response.status_code >= 500:
        raise typer.Exit(1)
    if response.status_code >= 400:
        raise typer.Exit(EXIT_REFUSED)


def wait_seconds(timeout: float) -> float:
    """How long the HTTP request may take for a server-side wait of `timeout` seconds."""
    return 3600.0 if timeout <= 0 else min(timeout, 3600.0)


def call(ctx: typer.Context, method: str, path: str, **kwargs: Any) -> None:
    emit(request(ctx, method, path, **kwargs))


def _here() -> dict[str, str]:
    """The repository the CLI runs in and its remote: the current session is the latest one there."""
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except subprocess.CalledProcessError, FileNotFoundError:
        return {}
    remote = git_remote(Path(top))
    return {"repo": top, **({"remote": remote} if remote else {})}


def session_id(ctx: typer.Context, explicit: str | None = None) -> str:
    """`--session`, else BBQ_ME_SESSION, else the server's current session."""
    chosen = explicit or state(ctx).session or os.environ.get("BBQ_ME_SESSION")
    if chosen:
        return chosen
    cli = state(ctx)
    base, token = _server(cli)
    try:
        response = httpx.get(
            f"{base}/api/sessions/current",
            params=_here(),
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            timeout=30.0,
        )
    except httpx.ConnectError:
        fail(f"cannot reach the bbq-me server at {base}. Is it running?", EXIT_NO_SERVER)
    if response.status_code == 404:
        fail(
            "no open session of yours in this repository. Pass `--session <id>`, "
            "or start one with `bbq-me session start --title ...`.",
            EXIT_REFUSED,
        )
    response.raise_for_status()
    return response.json()["id"]


def read_input(source: str) -> str:
    """A file path, or `-` for stdin."""
    if source == "-":
        return sys.stdin.read()
    path = Path(source)
    if not path.exists():
        fail(f"{source}: no such file", EXIT_REFUSED)
    return path.read_text()
