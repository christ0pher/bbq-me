"""`bbq-me session ...` (CLI-010..CLI-016 in docs/cli.md)."""

import subprocess
from pathlib import Path
from typing import Annotated

import typer

from bbq_me.platform.cli import call, session_id

app = typer.Typer(help="Start, inspect and close planning sessions.", no_args_is_help=True)


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()
    except subprocess.CalledProcessError, FileNotFoundError:
        return None
    return out or None


def _first_remote(repo_path: str) -> str | None:
    """A repository without `origin` may still have a remote; its URL names the project."""
    name = (_git("-C", repo_path, "remote") or "").split("\n")[0].strip()
    return _git("-C", repo_path, "remote", "get-url", name) if name else None


@app.command()
def start(
    ctx: typer.Context,
    title: Annotated[str, typer.Option("--title", "-t", help="What this session plans.")],
    repo: Annotated[Path | None, typer.Option(help="Repository/worktree path (default: this worktree).")] = None,
    branch: Annotated[str | None, typer.Option(help="Branch the work lands on (default: current branch).")] = None,
    skip_grill: Annotated[bool, typer.Option("--skip-grill", help="Start in the plan phase.")] = False,
    claude_session: Annotated[
        str | None, typer.Option(envvar="CLAUDE_SESSION_ID", help="Claude Code session id, for traceability.")
    ] = None,
) -> None:
    """CLI-010: start a session; prints its id and the next step."""
    repo_path = str(repo.resolve()) if repo else (_git("rev-parse", "--show-toplevel") or str(Path.cwd()))
    call(
        ctx,
        "POST",
        "/api/sessions",
        json_body={
            "title": title,
            "repo_path": repo_path,
            "branch": branch or _git("-C", repo_path, "branch", "--show-current"),
            "skip_grill": skip_grill,
            "claude_session_id": claude_session,
            "remote": _git("-C", repo_path, "remote", "get-url", "origin") or _first_remote(repo_path),
        },
    )


@app.command("list")
def list_sessions(ctx: typer.Context) -> None:
    """CLI-011: recent sessions."""
    call(ctx, "GET", "/api/sessions")


@app.command()
def show(ctx: typer.Context, session: Annotated[str | None, typer.Argument()] = None) -> None:
    """CLI-012: one session (default: the current one)."""
    call(ctx, "GET", f"/api/sessions/{session_id(ctx, session)}")


@app.command()
def current(ctx: typer.Context) -> None:
    """CLI-013: the most recently active open session."""
    call(ctx, "GET", "/api/sessions/current")


@app.command()
def update(
    ctx: typer.Context,
    title: Annotated[str | None, typer.Option("--title", "-t")] = None,
    repo: Annotated[Path | None, typer.Option(help="New repository/worktree path.")] = None,
    branch: Annotated[str | None, typer.Option()] = None,
) -> None:
    """CLI-014: change title, worktree path or branch."""
    call(
        ctx,
        "PATCH",
        f"/api/sessions/{session_id(ctx)}",
        json_body={"title": title, "repo_path": str(repo.resolve()) if repo else None, "branch": branch},
    )


@app.command()
def close(ctx: typer.Context) -> None:
    """CLI-015: mark the session done."""
    call(ctx, "POST", f"/api/sessions/{session_id(ctx)}/close")
