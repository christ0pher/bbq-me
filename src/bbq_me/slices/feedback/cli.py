"""`bbq-me feedback ...` (CLI-060..CLI-063 in docs/cli.md)."""

from typing import Annotated

import typer

from bbq_me.platform.cli import call, emit, request, session_id, wait_seconds

app = typer.Typer(
    help="The user's comments: read new ones (default), list all, reply, resolve.", invoke_without_command=True
)


@app.callback()
def unread(
    ctx: typer.Context,
    peek: Annotated[bool, typer.Option(help="Do not mark them as read.")] = False,
    wait: Annotated[bool, typer.Option(help="Block until a new comment arrives.")] = False,
    timeout: Annotated[float, typer.Option(help="Seconds to wait with --wait; 0 = up to an hour.")] = 600,
) -> None:
    """CLI-060: new comments since you last asked (marks them read)."""
    if ctx.invoked_subcommand is not None:
        return
    emit(
        request(
            ctx,
            "GET",
            f"/api/sessions/{session_id(ctx)}/feedback",
            params={"peek": peek, "wait": wait, "timeout": timeout if wait else None},
            wait_seconds=wait_seconds(timeout) if wait else 0,
        )
    )


@app.command("all")
def all_comments(ctx: typer.Context) -> None:
    """CLI-061: every comment thread of the session."""
    call(ctx, "GET", f"/api/sessions/{session_id(ctx)}/feedback/all")


@app.command()
def reply(ctx: typer.Context, comment_id: str, body: str) -> None:
    """CLI-062: answer a comment (shown in the UI under it)."""
    call(ctx, "POST", f"/api/sessions/{session_id(ctx)}/feedback/{comment_id}/reply", json_body={"body": body})


@app.command()
def resolve(ctx: typer.Context, comment_id: str) -> None:
    """CLI-063: mark a comment thread as resolved."""
    call(ctx, "POST", f"/api/sessions/{session_id(ctx)}/feedback/{comment_id}/resolve")
