"""Sessions: functional core. Pure functions, no IO (ADR 0002).

A session walks through its phases in one direction:

    grill -> plan -> execute -> done

Other slices never change a session directly. They emit events
(`grill.adr_approved`, `plan.approved`, `execution.finished`) and the session
reacts to them in `on_event`.
"""

import re
from pathlib import PurePath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from bbq_me.kernel import Event, Refused

type Phase = Literal["grill", "plan", "execute", "done"]
type Waiting = Literal["answers", "adr", "approval", "resume", "review"]
PHASES: tuple[Phase, ...] = ("grill", "plan", "execute", "done")

# event kind -> what the session waits for afterwards (None: the agent is at work).
# Grill events carry `open`: the number of questions still waiting for an answer.
WAITING: dict[str, Waiting | None] = {
    "grill.round_asked": "answers",
    "grill.answered": "answers",
    "grill.completed": "adr",  # the user reviews the decision record before the plan starts
    "grill.adr_revised": "adr",
    "grill.adr_approved": None,
    "plan.revised": "approval",
    "plan.approved": None,
    "execution.paused": "resume",
    "execution.resumed": None,
    "execution.finished": None,
}

# feedback event kind -> change in the number of open comment threads
COMMENT_DELTA: dict[str, int] = {
    "feedback.comment_added": 1,
    "feedback.comment_resolved": -1,
    "feedback.comment_reopened": 1,
}

# event kind -> (phase it ends, phase it starts)
TRANSITIONS: dict[str, tuple[Phase, Phase]] = {
    "grill.adr_approved": ("grill", "plan"),
    "plan.approved": ("plan", "execute"),
    "execution.finished": ("execute", "done"),
}


class Session(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str = Field(min_length=1, max_length=200)
    repo_path: str
    branch: str | None = None
    phase: Phase = "grill"
    waiting_for: Waiting | None = None
    waiting_by: str | None = None  # the actor whose action made the session wait (who paused it; ADR 0011)
    open_comments: int = 0  # open comment threads (feedback events), shown on the Comments tab
    claude_session_id: str | None = None
    created_at: str
    updated_at: str
    # ADR 0011. project: the normalised git remote (the same on every clone), else the directory name.
    # owner: the actor who started it. home: `host:/root` of the server that reads its repository.
    project: str | None = None
    owner: str | None = None
    home: str | None = None


class StartSession(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str = Field(min_length=1, max_length=200)
    repo_path: str = Field(min_length=1)
    branch: str | None = None
    claude_session_id: str | None = None
    skip_grill: bool = False
    remote: str | None = None  # the repository's git remote URL, sent by the CLI


class UpdateSession(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str | None = Field(default=None, min_length=1, max_length=200)
    repo_path: str | None = Field(default=None, min_length=1)
    branch: str | None = None


_SCP_LIKE = re.compile(r"^(?:[\w.-]+@)?(?P<host>[\w.-]+):(?P<path>(?!/).+)$")  # git@github.com:acme/app.git


def normalise_remote(url: str | None) -> str | None:
    """`host/path` of a git remote, the same for its SSH and HTTPS forms; None when there is none.

    `git@github.com:acme/app.git`, `ssh://git@github.com/acme/app` and
    `https://user@github.com/acme/app.git/` all become `github.com/acme/app`.
    """
    text = (url or "").strip()
    if not text:
        return None
    if "://" in text:
        rest = text.split("://", 1)[1]
        host, _, path = rest.partition("/")
        host = host.rsplit("@", 1)[-1].split(":", 1)[0]  # drop user and port
    elif match := _SCP_LIKE.match(text):
        host, path = match["host"], match["path"]
    else:
        host, path = "", text  # a local path used as a remote
    path = path.strip("/").removesuffix(".git").strip("/")
    return f"{host.lower()}/{path}" if host else path or None


def project_of(remote: str | None, repo_path: str) -> str:
    """The project a session belongs to: its normalised remote, else the repository's directory name."""
    return normalise_remote(remote) or PurePath(repo_path).name or repo_path


def _payload(session: Session) -> dict[str, object]:
    return {
        "id": session.id,
        "title": session.title,
        "repo_path": session.repo_path,
        "branch": session.branch,
        "phase": session.phase,
        "project": session.project,
        "owner": session.owner,
        "home": session.home,
    }


def start(
    command: StartSession, session_id: str, now: str, owner: str | None = None, home: str | None = None
) -> tuple[Session, Event]:
    """`owner` starts a session on the server at `home` (ADR 0011)."""
    session = Session(
        id=session_id,
        title=command.title.strip(),
        repo_path=command.repo_path,
        branch=command.branch,
        phase="plan" if command.skip_grill else "grill",
        claude_session_id=command.claude_session_id,
        created_at=now,
        updated_at=now,
        project=project_of(command.remote, command.repo_path),
        owner=owner,
        home=home,
    )
    return session, Event(kind="session.started", session_id=session.id, actor=owner, payload=_payload(session))


def backfill(session: Session, remote: str | None, owner: str, home: str) -> Session | None:
    """Project, owner and home for a session from before ADR 0011; None when it has them all."""
    if session.project and session.owner and session.home:
        return None
    return session.model_copy(
        update={
            "project": session.project or project_of(remote, session.repo_path),
            "owner": session.owner or owner,
            "home": session.home or home,
        }
    )


def update(session: Session, command: UpdateSession, now: str) -> tuple[Session, Event]:
    if session.phase == "done":
        raise Refused(f"session {session.id} is done")
    changes = command.model_dump(exclude_none=True)
    if "title" in changes:
        changes["title"] = changes["title"].strip()
    updated = session.model_copy(update={**changes, "updated_at": now})
    return updated, Event(kind="session.updated", session_id=session.id, payload=_payload(updated))


def close(session: Session, now: str) -> tuple[Session, Event]:
    if session.phase == "done":
        raise Refused(f"session {session.id} is already done")
    closed = session.model_copy(update={"phase": "done", "updated_at": now})
    return closed, Event(
        kind="session.phase_changed",
        session_id=session.id,
        payload={**_payload(closed), "previous": session.phase},
    )


def waiting_after(
    session: Session, kind: str, payload: dict[str, object] | None = None, actor: str | None = None
) -> Session | None:
    """The session with its new `waiting_for` (and who caused it) after another slice's event, or None."""
    if kind not in WAITING or session.phase == "done":
        return None
    if kind == "grill.adr_revised" and session.phase != "grill":
        return None  # a rewrite after the review (comments during the plan): nothing to wait for
    waiting = WAITING[kind]
    if kind.startswith("grill.") and (payload or {}).get("open") == 0:
        waiting = None  # every question answered: the agent's turn
    if kind == "execution.paused" and (payload or {}).get("reason") == "gate":
        waiting = "review"  # a review gate of the plan, not the user's own pause
    by = actor if waiting is not None else None
    if session.waiting_for == waiting and session.waiting_by == by:
        return None
    return session.model_copy(update={"waiting_for": waiting, "waiting_by": by})


def on_event(session: Session, kind: str, now: str) -> tuple[Session, Event] | None:
    """The phase change another slice's event causes, if any."""
    transition = TRANSITIONS.get(kind)
    if transition is None or session.phase != transition[0]:
        return None
    moved = session.model_copy(update={"phase": transition[1], "updated_at": now})
    return moved, Event(
        kind="session.phase_changed",
        session_id=session.id,
        payload={**_payload(moved), "previous": session.phase},
    )


# --- Markdown (CLI output) -----------------------------------------------------

NEXT_STEP: dict[Phase, str] = {
    "grill": "Ask the user questions: `bbq-me grill ask questions.md` (grammar: `bbq-me grill grammar`).",
    "plan": "Submit the plan: `bbq-me plan submit plan.md` (grammar: `bbq-me plan grammar`).",
    "execute": "Implement the approved steps; link commits with `bbq-me exec commit <step> <sha>`.",
    "done": "Nothing left to do in this session.",
}


def render(session: Session, watched: bool | None = None, ui_url: str | None = None) -> str:
    """`watched`: whether a browser tab shows the session right now (None: not asked)."""
    lines = [
        f"# Session {session.id}: {session.title}",
        "",
        f"- phase: **{session.phase}**",
        f"- repo: `{session.repo_path}`",
    ]
    if watched is not None and session.phase != "done":
        where = f" ({ui_url})" if ui_url else ""
        lines.append(
            f"- browser: a tab shows this session{where}"
            if watched
            else f"- browser: **no tab shows this session**{where}; open it with `bbq-me --session {session.id} open`"
        )
    if session.project:
        lines.append(f"- project: `{session.project}`")
    if session.owner:
        lines.append(f"- started by: {session.owner}")
    if session.branch:
        lines.append(f"- branch: `{session.branch}`")
    lines += [f"- updated: {session.updated_at}", "", f"Next: {NEXT_STEP[session.phase]}"]
    return "\n".join(lines) + "\n"


def render_started(session: Session, ui_url: str | None) -> str:
    lines = [render(session).rstrip(), "", f"Use it in this shell: `export BBQ_ME_SESSION={session.id}`"]
    if ui_url:
        lines.append(f"The user follows along at {ui_url}")
    return "\n".join(lines) + "\n"


def render_list(sessions: list[Session]) -> str:
    if not sessions:
        return "No sessions yet. Start one with `bbq-me session start --title ...`.\n"
    lines = ["| id | phase | title | updated |", "|---|---|---|---|"]
    lines += [f"| {s.id} | {s.phase} | {s.title} | {s.updated_at[:16]} |" for s in sessions]
    return "\n".join(lines) + "\n"
