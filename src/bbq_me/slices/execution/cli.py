"""`bbq-me exec ...` (CLI-040..CLI-047 in docs/cli.md)."""

from typing import Annotated

import typer

from bbq_me.platform.cli import call, session_id, wait_seconds

app = typer.Typer(help="Report the execution: link commits to plan steps, step status.", no_args_is_help=True)


@app.command()
def status(ctx: typer.Context) -> None:
    """CLI-040: every step with status and commits."""
    call(ctx, "GET", f"/api/sessions/{session_id(ctx)}/exec")


@app.command("next")
def next_step(ctx: typer.Context) -> None:
    """CLI-041: the next step to work on."""
    call(ctx, "GET", f"/api/sessions/{session_id(ctx)}/exec/next")


@app.command()
def start(ctx: typer.Context, key: str) -> None:
    """CLI-042: mark a step in progress."""
    call(ctx, "POST", f"/api/sessions/{session_id(ctx)}/exec/steps", json_body={"key": key, "status": "in_progress"})


@app.command()
def commit(
    ctx: typer.Context,
    key: str,
    refs: Annotated[list[str], typer.Argument(help="Commit SHAs or refs (e.g. HEAD).")],
) -> None:
    """CLI-043: link commits to a step."""
    call(ctx, "POST", f"/api/sessions/{session_id(ctx)}/exec/commits", json_body={"key": key, "refs": refs})


@app.command()
def done(ctx: typer.Context, key: str, note: Annotated[str, typer.Option(help="Optional remark.")] = "") -> None:
    """CLI-044: mark a step done."""
    call(
        ctx,
        "POST",
        f"/api/sessions/{session_id(ctx)}/exec/steps",
        json_body={"key": key, "status": "done", "note": note},
    )


@app.command()
def block(ctx: typer.Context, key: str, note: Annotated[str, typer.Option(help="Why it is blocked.")]) -> None:
    """CLI-045: mark a step blocked."""
    call(
        ctx,
        "POST",
        f"/api/sessions/{session_id(ctx)}/exec/steps",
        json_body={"key": key, "status": "blocked", "note": note},
    )


@app.command()
def scan(ctx: typer.Context) -> None:
    """CLI-046: link commits with a `Plan-Step: <key>` trailer now."""
    call(ctx, "POST", f"/api/sessions/{session_id(ctx)}/exec/scan")


@app.command()
def wait(
    ctx: typer.Context,
    timeout: Annotated[float, typer.Option(help="Seconds to wait; 0 = up to an hour.")] = 600,
) -> None:
    """CLI-048: block while the user has paused the execution. Exit 3 = still paused."""
    call(
        ctx,
        "GET",
        f"/api/sessions/{session_id(ctx)}/exec/wait",
        params={"timeout": timeout},
        wait_seconds=wait_seconds(timeout),
    )


@app.command()
def finish(
    ctx: typer.Context, force: Annotated[bool, typer.Option(help="Finish although steps are open.")] = False
) -> None:
    """CLI-047: end the session."""
    call(ctx, "POST", f"/api/sessions/{session_id(ctx)}/exec/finish", json_body={"force": force})
