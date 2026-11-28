"""Feedback: functional core. Pure functions, no IO (ADR 0002, ADR 0005).

Comments attach to a *target* string that other slices put into their HTML
(hypermedia, no imports):

    adr                                   the session's ADR
    adr:line:<line>:<anchor>              one line (block) of the ADR; the anchor identifies its text
    plan                                  the plan as a whole
    plan:step:<key>                       one plan step
    exec:step:<key>                       one step during execution
    exec:commit:<sha>                     a commit
    exec:line:<sha>:<side>:<line>:<file>  one line of a commit's diff (side: old|new)

The user writes comments; the agent reads the unread ones (`bbq-me
feedback`) and may reply. Threads can be resolved.
"""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from bbq_me.kernel import Event, Refused, person_name

type Author = Literal["user", "agent"]

_TARGET = re.compile(
    r"^(adr|adr:line:\d+:[0-9a-f]{8}|plan|plan:step:[\w.-]+|exec:step:[\w.-]+|exec:commit:[0-9a-f]{7,40}|exec:line:[0-9a-f]{7,40}:(old|new):\d+:.+)$"
)


class Comment(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    session_id: str
    target: str
    label: str
    quote: str | None = None
    body: str = Field(min_length=1, max_length=20_000)
    author: Author
    author_name: str | None = None  # the person's actor for `user` comments (ADR 0011); None before names
    parent_id: str | None = None
    created_at: str
    read_at: str | None = None
    resolved_at: str | None = None


class NewComment(BaseModel):
    model_config = ConfigDict(frozen=True)

    target: str
    label: str = ""
    quote: str | None = None
    body: str = Field(min_length=1, max_length=20_000)


def valid_target(target: str) -> bool:
    return bool(_TARGET.match(target))


def _summary(text: str) -> str:
    first = text.strip().splitlines()[0] if text.strip() else ""
    return first[:80] + ("…" if len(first) > 80 else "")


def add(session_id: str, comment_id: str, new: NewComment, now: str, actor: str | None = None) -> tuple[Comment, Event]:
    if not valid_target(new.target):
        raise Refused(f"unknown comment target {new.target!r}")
    body = new.body.strip()
    if not body:
        raise Refused("the comment is empty")
    comment = Comment(
        id=comment_id,
        session_id=session_id,
        target=new.target,
        label=new.label.strip() or new.target,
        quote=new.quote,
        body=body,
        author="user",
        author_name=actor,
        created_at=now,
    )
    return comment, Event(
        kind="feedback.comment_added",
        session_id=session_id,
        actor=actor,
        payload={
            "id": comment.id,
            "target": comment.target,
            "label": comment.label,
            "author": "user",
            "summary": f"{comment.label}: {_summary(body)}",
        },
    )


def reply(parent: Comment, comment_id: str, body: str, now: str) -> tuple[Comment, Event]:
    if not body.strip():
        raise Refused("the reply is empty")
    root_id = parent.parent_id or parent.id
    comment = Comment(
        id=comment_id,
        session_id=parent.session_id,
        target=parent.target,
        label=parent.label,
        body=body.strip(),
        author="agent",
        parent_id=root_id,
        created_at=now,
    )
    return comment, Event(
        kind="feedback.reply_added",
        session_id=parent.session_id,
        actor="agent",
        payload={"id": comment.id, "parent_id": root_id, "target": comment.target, "summary": _summary(body)},
    )


def resolve(comment: Comment, resolved: bool, now: str, actor: str | None = None) -> tuple[Comment, Event]:
    if comment.parent_id is not None:
        raise Refused("resolve the thread's first comment")
    updated = comment.model_copy(update={"resolved_at": now if resolved else None})
    return updated, Event(
        kind="feedback.comment_resolved" if resolved else "feedback.comment_reopened",
        session_id=comment.session_id,
        actor=actor,
        payload={"id": comment.id, "target": comment.target},
    )


class Thread(BaseModel):
    model_config = ConfigDict(frozen=True)

    root: Comment
    replies: tuple[Comment, ...] = ()


def threads(comments: list[Comment]) -> list[Thread]:
    roots = [c for c in comments if c.parent_id is None]
    return [Thread(root=r, replies=tuple(c for c in comments if c.parent_id == r.id)) for r in roots]


# --- Markdown for the agent ------------------------------------------------------


def _describe(target: str, label: str) -> str:
    if target == "adr":
        return f"the ADR ({label})"
    if target.startswith("adr:line:"):
        return f"the ADR, line {target.split(':')[2]} (`{label}`)"
    if target == "plan":
        return "the plan"
    if target.startswith(("plan:step:", "exec:step:")):
        return f"step `{target.rsplit(':', 1)[1]}` ({label})"
    if target.startswith("exec:commit:"):
        return f"commit {target.rsplit(':', 1)[1][:10]}"
    if target.startswith("exec:line:"):
        _, _, sha, side, line, path = target.split(":", 5)
        return f"`{path}` line {line} ({side}) in commit {sha[:10]}"
    return label


def written_by(comment: Comment, me: str | None = None) -> str:
    """Who wrote a comment: `agent`, `user` (the person the agent works for, or unknown), else the name."""
    if comment.author == "agent":
        return "agent"
    if comment.author_name is None or comment.author_name == me:
        return "user"
    return person_name(comment.author_name)


def _by(comment: Comment, me: str | None) -> str:
    who = written_by(comment, me)
    return f" by {who}" if who not in ("user", "agent") else ""


def render_unread(comments: list[Comment], me: str | None = None) -> str:
    """The comments the agent has not read; `me` is the person it works for, anyone else is named."""
    if not comments:
        return "No new comments.\n"
    lines = [f"# {len(comments)} new comment{'s' if len(comments) != 1 else ''}", ""]
    for c in comments:
        lines.append(f"## On {_describe(c.target, c.label)}{_by(c, me)} [{c.id}]")
        if c.quote:
            lines += ["```", c.quote, "```"]
        lines += ["", *(f"> {line}" for line in c.body.splitlines()), ""]
    if any(c.target.startswith("adr") for c in comments):
        lines += ["Comments on the ADR: rewrite the file, then `bbq-me grill revise` (the user sees what changed).", ""]
    lines.append('Reply with `bbq-me feedback reply <id> "..."`; act on them before you continue.')
    return "\n".join(lines) + "\n"


def render_all(all_threads: list[Thread], me: str | None = None) -> str:
    if not all_threads:
        return "No comments in this session.\n"
    lines = ["# Comments", ""]
    for t in all_threads:
        state = "resolved" if t.root.resolved_at else "open"
        lines.append(f"## On {_describe(t.root.target, t.root.label)}{_by(t.root, me)} [{t.root.id}, {state}]")
        lines += [f"> {line}" for line in t.root.body.splitlines()]
        for r in t.replies:
            lines += ["", f"**{written_by(r, me)}:** {r.body}"]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
