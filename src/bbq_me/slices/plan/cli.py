"""`bbq-me plan ...` (CLI-030..CLI-035 in docs/cli.md)."""

import json
from typing import Annotated

import typer

from bbq_me.platform.cli import call, emit, read_input, request, session_id, state, wait_seconds

app = typer.Typer(help="Submit the plan, see the user's changes, wait for approval.", no_args_is_help=True)


@app.command()
def grammar(ctx: typer.Context) -> None:
    """CLI-030: the Markdown format of a plan."""
    call(ctx, "GET", "/api/plan/grammar")


@app.command()
def submit(
    ctx: typer.Context,
    source: Annotated[str, typer.Argument(help="Markdown file with the plan, or - for stdin.")],
) -> None:
    """CLI-031: submit the (whole) plan as a new revision."""
    text = read_input(source)
    path = f"/api/sessions/{session_id(ctx)}/plan"
    if state(ctx).json:
        call(ctx, "POST", path, json_body=json.loads(text))
    else:
        call(ctx, "POST", path, text_body=text)


@app.command()
def show(
    ctx: typer.Context,
    revision: Annotated[int | None, typer.Option(help="Revision number (default: latest).")] = None,
) -> None:
    """CLI-032: the plan in the submit format (edit it and submit it again)."""
    call(ctx, "GET", f"/api/sessions/{session_id(ctx)}/plan", params={"revision": revision})


@app.command()
def diff(
    ctx: typer.Context,
    old: Annotated[int | None, typer.Option("--from", help="Older revision (default: the one before --to).")] = None,
    new: Annotated[int | None, typer.Option("--to", help="Newer revision (default: latest).")] = None,
) -> None:
    """CLI-033: what changed between two revisions (moves, skips, edits)."""
    call(ctx, "GET", f"/api/sessions/{session_id(ctx)}/plan/diff", params={"old": old, "new": new})


@app.command()
def wait(
    ctx: typer.Context,
    timeout: Annotated[float, typer.Option(help="Seconds to wait; 0 = up to an hour.")] = 600,
) -> None:
    """CLI-034: block until the user approves, changes the plan or comments. Exit 3 = nothing yet."""
    emit(
        request(
            ctx,
            "GET",
            f"/api/sessions/{session_id(ctx)}/plan/wait",
            params={"timeout": timeout},
            wait_seconds=wait_seconds(timeout),
        )
    )
