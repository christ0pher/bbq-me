"""`bbq-me grill ...` (CLI-020..CLI-026 in docs/cli.md)."""

import json
from typing import Annotated

import typer

from bbq_me.platform.cli import call, emit, read_input, request, session_id, state, wait_seconds

app = typer.Typer(help="Ask the user questions, one at a time in the UI; finish with an ADR.", no_args_is_help=True)


@app.command()
def grammar(ctx: typer.Context) -> None:
    """CLI-020: the Markdown format of questions."""
    call(ctx, "GET", "/api/grill/grammar")


@app.command()
def ask(
    ctx: typer.Context,
    source: Annotated[str, typer.Argument(help="Markdown file with the questions, or - for stdin.")],
    after: Annotated[
        str | None,
        typer.Option(help="Follow-ups: place them right after question N, e.g. 3 or 3.1 (or `after:` per question)."),
    ] = None,
) -> None:
    """CLI-021: send questions to the user (also while earlier ones are still open)."""
    text = read_input(source)
    sid = session_id(ctx)
    params = {"after": after} if after else None
    if state(ctx).json:
        call(ctx, "POST", f"/api/sessions/{sid}/grill/rounds", json_body=json.loads(text), params=params)
    else:
        call(ctx, "POST", f"/api/sessions/{sid}/grill/rounds", text_body=text, params=params)


@app.command()
def wait(
    ctx: typer.Context,
    timeout: Annotated[float, typer.Option(help="Seconds to wait; 0 = up to an hour.")] = 600,
) -> None:
    """CLI-022: block until the user sends an answer; prints the new answers with context. Exit 3 = none yet."""
    sid = session_id(ctx)
    emit(
        request(
            ctx,
            "GET",
            f"/api/sessions/{sid}/grill/wait",
            params={"timeout": timeout},
            wait_seconds=wait_seconds(timeout),
        )
    )


@app.command()
def answers(ctx: typer.Context) -> None:
    """CLI-023: every question with the answer sent so far."""
    call(ctx, "GET", f"/api/sessions/{session_id(ctx)}/grill/answers")


@app.command()
def status(ctx: typer.Context) -> None:
    """CLI-024: how many questions are answered and open; the ADR."""
    call(ctx, "GET", f"/api/sessions/{session_id(ctx)}/grill")


@app.command()
def done(
    ctx: typer.Context,
    adr: Annotated[str, typer.Option(help="Path of the ADR you wrote, relative to the repository.")],
) -> None:
    """CLI-025: end the grilling; the session moves on to the plan phase."""
    call(ctx, "POST", f"/api/sessions/{session_id(ctx)}/grill/done", json_body={"adr_path": adr})


@app.command()
def revise(
    ctx: typer.Context,
    adr: Annotated[
        str | None, typer.Option(help="New path of the ADR, relative to the repository (only if the file moved).")
    ] = None,
) -> None:
    """CLI-026: you rewrote the ADR after the user's comments; the UI shows the new text, changed lines marked."""
    call(ctx, "POST", f"/api/sessions/{session_id(ctx)}/grill/adr", json_body={"adr_path": adr})
