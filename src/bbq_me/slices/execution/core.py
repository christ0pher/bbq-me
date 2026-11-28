"""Execution: functional core. Pure functions, no IO (ADR 0002, ADR 0005).

Works from the snapshot `plan.approved` carries. The agent links commits to
steps (explicitly, or through a `Plan-Step: <key>` trailer the server finds on
the session branch) and moves steps through pending -> in_progress -> done
(or blocked). The user follows the diffs live and comments on lines.

The execution pauses when the user says so, and by itself after a step the user
marked as a review gate in the plan (ADR 0008); only the user resumes it.

The plan names the files each step changes. The execution says how far each one
is (ADR 0012): planned, being changed (uncommitted in the working tree) or
changed (in a commit linked to the step), plus what was changed without a plan.
"""

from collections.abc import Iterable
from fnmatch import fnmatchcase
from typing import Literal

from pydantic import BaseModel, ConfigDict

from bbq_me.kernel import Event, Refused, person_name

type Status = Literal["pending", "in_progress", "done", "blocked", "skipped"]
type LinkedBy = Literal["cli", "trailer"]
type FileState = Literal["planned", "changing", "changed"]


class ExecSession(BaseModel):
    """This slice's projection of the session (session.* and plan.approved events)."""

    model_config = ConfigDict(frozen=True)

    session_id: str
    title: str
    repo_path: str
    branch: str | None = None
    phase: str
    plan_revision: int | None = None
    approved_at: str | None = None
    paused_at: str | None = None  # paused: by the user to comment, or at a review gate
    paused_after: str | None = None  # key of the review gate that paused it (None: the user did)
    paused_by: str | None = None  # the actor who paused it (ADR 0011); None at a review gate and before names
    home: str | None = None  # `host:/root` of the server that reads the repository; None: from before ADR 0011
    # Planned files of the step at work with uncommitted changes, as the working tree was last read (ADR 0012).
    changing: tuple[str, ...] = ()


class ExecStep(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_id: str
    key: str
    position: int
    title: str
    summary: str = ""
    depends: tuple[str, ...] = ()
    impacts: tuple[dict[str, str], ...] = ()
    status: Status = "pending"
    note: str = ""
    gate: bool = False  # review gate: the execution pauses once this step is done
    updated_at: str


class CommitInfo(BaseModel):
    """What git says about a commit (read by the shell)."""

    model_config = ConfigDict(frozen=True)

    sha: str
    subject: str
    body: str = ""
    author: str
    committed_at: str
    files: tuple[str, ...] = ()  # the paths it changes (both names of a rename)


class LinkedCommit(CommitInfo):
    session_id: str
    step_key: str
    linked_by: LinkedBy
    linked_at: str


# --- projection ----------------------------------------------------------------


def project_session(current: ExecSession | None, kind: str, payload: dict[str, object]) -> ExecSession | None:
    if kind == "session.started":
        return ExecSession(
            session_id=str(payload["id"]),
            title=str(payload["title"]),
            repo_path=str(payload["repo_path"]),
            branch=payload.get("branch") or None,  # type: ignore[arg-type]
            phase=str(payload["phase"]),
            home=payload.get("home") or None,  # type: ignore[arg-type]
        )
    if current is None or kind not in ("session.updated", "session.phase_changed"):
        return None
    return current.model_copy(
        update={
            "title": str(payload["title"]),
            "repo_path": str(payload["repo_path"]),
            "branch": payload.get("branch") or None,
            "phase": str(payload["phase"]),
        }
    )


def at_home(session: ExecSession, home: str) -> bool:
    """Whether the server at `home` reads this session's repository (git, trailers, live diffs)."""
    return session.home is None or session.home == home


def steps_from_approval(session_id: str, payload: dict[str, object], now: str) -> list[ExecStep]:
    steps = []
    for raw in payload.get("steps", []):  # type: ignore[union-attr]
        steps.append(
            ExecStep(
                session_id=session_id,
                key=raw["key"],
                position=raw["position"],
                title=raw["title"],
                summary=raw.get("summary", ""),
                depends=tuple(raw.get("depends", ())),
                impacts=tuple(raw.get("impacts", ())),
                status="skipped" if raw.get("skipped") else "pending",
                gate=bool(raw.get("gate")) and not raw.get("skipped"),
                updated_at=now,
            )
        )
    return steps


# --- decisions -------------------------------------------------------------------


def require_running(session: ExecSession | None, session_id: str, me: str | None = None) -> ExecSession:
    """Starting new work: refused while the user has paused the execution."""
    session = _require_execute(session, session_id)
    _require_running(session, me)
    return session


def _require_execute(session: ExecSession | None, session_id: str) -> ExecSession:
    if session is None:
        raise Refused(f"no session {session_id}")
    if session.phase != "execute":
        raise Refused(f"session {session_id} is in the {session.phase} phase, not executing")
    return session


PAUSED_HINT = (
    "The user paused the execution to comment. Finish nothing new: read the comments "
    "(`bbq-me feedback`), answer or fix them, then wait for the go-ahead with "
    "`bbq-me exec wait` (returns when the user resumes)."
)


def gate_hint(key: str) -> str:
    return (
        f"The user reviews the work after step `{key}` before you go on (a review gate they set in the plan). "
        "Start nothing new: wait for the go-ahead with `bbq-me exec wait` (returns when the user resumes), "
        "then read their comments with `bbq-me feedback`."
    )


def paused_hint(session: ExecSession, me: str | None = None) -> str:
    if session.paused_after:
        return gate_hint(session.paused_after)
    if session.paused_by and session.paused_by != me:
        return PAUSED_HINT.replace("The user paused", f"{person_name(session.paused_by)} paused", 1)
    return PAUSED_HINT


def _require_running(session: ExecSession, me: str | None = None) -> None:
    if session.paused_at is not None:
        raise Refused(paused_hint(session, me))


def _by(actor: str | None) -> str:
    return person_name(actor) if actor else "the user"


def pause(
    session: ExecSession | None, session_id: str, now: str, actor: str | None = None
) -> tuple[ExecSession, Event] | None:
    """A person stops the agent between steps to comment; None if already paused."""
    session = _require_execute(session, session_id)
    if session.paused_at is not None:
        return None
    paused = session.model_copy(update={"paused_at": now, "paused_by": actor})
    return paused, Event(
        kind="execution.paused",
        session_id=session_id,
        actor=actor,
        payload={"reason": "user", "summary": f"paused by {_by(actor)}"},
    )


def resume(session: ExecSession | None, session_id: str, actor: str | None = None) -> tuple[ExecSession, Event] | None:
    session = _require_execute(session, session_id)
    if session.paused_at is None:
        return None
    running = session.model_copy(update={"paused_at": None, "paused_after": None, "paused_by": None})
    return running, Event(
        kind="execution.resumed", session_id=session_id, actor=actor, payload={"summary": f"resumed by {_by(actor)}"}
    )


def _step(steps: list[ExecStep], key: str) -> ExecStep:
    for step in steps:
        if step.key == key:
            return step
    known = ", ".join(s.key for s in steps)
    raise Refused(f"no step {key!r} in the approved plan (steps: {known})")


def link(
    session: ExecSession | None,
    session_id: str,
    steps: list[ExecStep],
    existing: dict[str, LinkedCommit],
    key: str,
    commit: CommitInfo,
    linked_by: LinkedBy,
    now: str,
) -> tuple[LinkedCommit | None, ExecStep | None, list[Event]]:
    """Link `commit` to step `key`; the step becomes in_progress if it was pending.

    Returns (new link or None if already linked to this step, changed step or None, events).
    """
    _require_execute(session, session_id)
    step = _step(steps, key)
    if step.status == "skipped":
        raise Refused(f"step {key!r} was skipped by the user")
    already = existing.get(commit.sha)
    if already is not None:
        if already.step_key == key:
            return None, None, []
        raise Refused(f"commit {commit.sha[:10]} is already linked to step {already.step_key!r}")
    linked = LinkedCommit(
        **commit.model_dump(), session_id=session_id, step_key=key, linked_by=linked_by, linked_at=now
    )
    events = [
        Event(
            kind="execution.commit_linked",
            session_id=session_id,
            payload={
                "key": key,
                "sha": commit.sha,
                "subject": commit.subject,
                "linked_by": linked_by,
                "summary": f"{commit.sha[:8]} {commit.subject} -> {key}",
            },
        )
    ]
    changed = None
    if step.status in ("pending", "blocked"):
        changed = step.model_copy(update={"status": "in_progress", "updated_at": now})
        events.append(_status_event(changed))
    return linked, changed, events


def _status_event(step: ExecStep) -> Event:
    return Event(
        kind="execution.step_changed",
        session_id=step.session_id,
        payload={
            "key": step.key,
            "status": step.status,
            "note": step.note,
            "summary": f"{step.key}: {step.status}" + (f" ({step.note})" if step.note else ""),
        },
    )


def set_status(
    session: ExecSession | None, session_id: str, steps: list[ExecStep], key: str, status: Status, note: str, now: str
) -> tuple[ExecStep, list[Event], ExecSession | None]:
    """The changed step, its events and the session when it changes with it (None otherwise):
    paused, when finishing the step reaches a review gate."""
    session = _require_execute(session, session_id)
    if status == "in_progress":
        _require_running(session)
    step = _step(steps, key)
    if step.status == "skipped":
        raise Refused(f"step {key!r} was skipped by the user")
    if status == "skipped":
        raise Refused("only the user skips steps (in the plan)")
    if status == "blocked" and not note.strip():
        raise Refused("say why the step is blocked (--note)")
    changed = step.model_copy(update={"status": status, "note": note.strip(), "updated_at": now})
    events = [_status_event(changed)]
    paused = None
    if status == "done" and session.changing:
        # What the working tree said belonged to this step; the next reading is about the next one.
        session = paused = session.model_copy(update={"changing": ()})
    if status == "done" and step.status != "done" and step.gate and session.paused_at is None:
        paused = session.model_copy(update={"paused_at": now, "paused_after": key})
        events.append(
            Event(
                kind="execution.paused",
                session_id=session_id,
                payload={
                    "reason": "gate",
                    "key": key,
                    "summary": f"paused for the user's review after step {step.position} ({key})",
                },
            )
        )
    return changed, events, paused


def in_review(session: ExecSession, step: ExecStep) -> bool:
    """The step is done and the agent waits at its review gate until the user has looked."""
    return session.phase == "execute" and session.paused_at is not None and session.paused_after == step.key


def open_dependencies(steps: list[ExecStep], step: ExecStep) -> list[str]:
    by_key = {s.key: s for s in steps}
    return [d for d in step.depends if d in by_key and by_key[d].status not in ("done", "skipped")]


def next_step(steps: list[ExecStep]) -> ExecStep | None:
    """The step in progress, else the first pending step whose dependencies are done."""
    ordered = sorted(steps, key=lambda s: s.position)
    for s in ordered:
        if s.status == "in_progress":
            return s
    for s in ordered:
        if s.status == "pending" and not open_dependencies(steps, s):
            return s
    return None


type Activity = Literal["working", "starting", "blocked", "finishing"]


def activity(steps: list[ExecStep]) -> tuple[Activity, ExecStep | None]:
    """What the user is waiting for: the agent works on a step, is about to start one, is stuck
    at one (blocked: it needs the user), or every step is finished and it closes the session."""
    step = next_step(steps)
    if step is not None:
        return ("working" if step.status == "in_progress" else "starting"), step
    stuck = [s for s in sorted(steps, key=lambda s: s.position) if s.status in ("blocked", "pending")]
    return ("blocked", stuck[0]) if stuck else ("finishing", None)


def focus(
    session: ExecSession, steps: list[ExecStep], commits: list[LinkedCommit], wanted: str | None
) -> tuple[ExecStep | None, bool]:
    """The one step shown in full, and whether the user picked it.

    `wanted` is a step key, or `commit:<sha>` (the step that commit belongs to). Without it the
    view follows the work: the review gate the agent waits at, else the step the agent is on
    (or stuck at), else the step finished last.
    """
    ordered = sorted(steps, key=lambda s: s.position)
    by_key = {s.key: s for s in ordered}
    if wanted and wanted.startswith("commit:"):
        sha = wanted.removeprefix("commit:")
        wanted = next((c.step_key for c in commits if sha and c.sha.startswith(sha)), None)
    if wanted in by_key:
        return by_key[wanted], True
    if session.phase == "execute":
        if session.paused_at and session.paused_after in by_key:
            return by_key[session.paused_after], False
        at = activity(ordered)[1]
        if at is not None:
            return at, False
    done = [s for s in ordered if s.status == "done"]
    return (done[-1] if done else next(iter(ordered), None)), False


# --- files: what the plan expects, and how far each one is (ADR 0012) -----------------------


class StepFile(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: str
    change: str = ""  # what the plan expects (new | modify | delete | rename); empty: not in the plan
    description: str = ""
    state: FileState


class Progress(BaseModel):
    """How far the execution is: steps (skipped ones do not count) and the files the plan names."""

    model_config = ConfigDict(frozen=True)

    steps: int
    steps_done: int
    files: int
    files_touched: int
    fraction: float  # 0..1: finished steps, plus the share of its files the step at work has touched


def _same_file(planned: str, path: str) -> bool:
    """Whether the plan's `planned` names `path`: the path itself, a directory (`src/auth/`),
    a pattern (`tests/*.py`) or either side of a rename (`old.py -> new.py`)."""
    for part in planned.replace("→", "->").replace("=>", "->").split("->"):
        name = part.strip().strip("`").removeprefix("./")
        if not name:
            continue
        if name == path or (name.endswith("/") and path.startswith(name)):
            return True
        if any(c in name for c in "*?[") and fnmatchcase(path, name):
            return True
    return False


def _touched(planned: str, paths: Iterable[str]) -> bool:
    return any(_same_file(planned, path) for path in paths)


def step_files(step: ExecStep, commits: list[LinkedCommit], changing: Iterable[str] = ()) -> list[StepFile]:
    """The files the plan names for `step` with how far each is, then the files the step's
    `commits` changed although the plan did not name them.

    `changing`: the session's planned files with uncommitted changes, when `step` is the one at work.
    """
    committed = sorted({path for c in commits for path in c.files})
    changing = set(changing)
    files = []
    for impact in step.impacts:
        path = impact["path"]
        state: FileState = "changing" if path in changing else ("changed" if _touched(path, committed) else "planned")
        files.append(
            StepFile(
                path=path,
                change=impact.get("change", "modify"),
                description=impact.get("description", ""),
                state=state,
            )
        )
    planned = [impact["path"] for impact in step.impacts]
    files += [
        StepFile(path=path, state="changed") for path in committed if not any(_same_file(p, path) for p in planned)
    ]
    return files


def files_by_step(
    session: ExecSession, steps: list[ExecStep], commits: list[LinkedCommit]
) -> dict[str, list[StepFile]]:
    """`step_files` of every step; uncommitted changes count for the step the agent is at."""
    at = next_step(steps) if session.phase == "execute" else None
    return {
        s.key: step_files(
            s, [c for c in commits if c.step_key == s.key], session.changing if at and at.key == s.key else ()
        )
        for s in steps
    }


def progress(session: ExecSession, steps: list[ExecStep], commits: list[LinkedCommit]) -> Progress:
    counted = [s for s in steps if s.status != "skipped"]
    files = files_by_step(session, counted, commits)
    planned = {key: [f for f in of if f.change] for key, of in files.items()}
    touched = {key: [f for f in of if f.state != "planned"] for key, of in planned.items()}
    done = sum(1 for s in counted if s.status == "done")
    at = next_step(counted) if session.phase == "execute" else None
    partial = len(touched[at.key]) / len(planned[at.key]) if at and planned[at.key] else 0.0
    return Progress(
        steps=len(counted),
        steps_done=done,
        files=sum(len(of) for of in planned.values()),
        files_touched=sum(len(of) for of in touched.values()),
        # A step is not finished by its files alone: its share stays a little short of a whole step.
        fraction=min(1.0, (done + 0.9 * partial) / len(counted)) if counted else 0.0,
    )


def note_worktree(
    session: ExecSession, steps: list[ExecStep], dirty: Iterable[str]
) -> tuple[ExecSession, Event] | None:
    """The working tree was read: `dirty` are its paths with uncommitted changes. The session
    with the planned files of the step at work among them, or None when that did not change."""
    if session.phase != "execute":
        return None
    step = next_step(steps)
    dirty = list(dirty)
    changing = tuple(i["path"] for i in step.impacts if _touched(i["path"], dirty)) if step else ()
    if changing == session.changing:
        return None
    key = step.key if step else None
    summary = f"{key}: changing {', '.join(changing)}" if changing else "no planned file has uncommitted changes"
    return session.model_copy(update={"changing": changing}), Event(
        kind="execution.files_changing",
        session_id=session.session_id,
        payload={"key": key, "paths": list(changing), "summary": summary},
    )


def diff_files(diff: str) -> tuple[str, ...]:
    """The paths a unified diff changes (both names of a rename), in the diff's order."""
    paths: list[str] = []
    for raw in diff.splitlines():
        if raw.startswith(("--- ", "+++ ")):
            name = raw[4:].strip()
            if name != "/dev/null":
                paths.append(name[2:] if name.startswith(("a/", "b/")) else name)
        elif raw.startswith(("rename from ", "rename to ")):
            paths.append(raw.split(" ", 2)[2].strip())
    return tuple(dict.fromkeys(paths))


def finish(session: ExecSession | None, session_id: str, steps: list[ExecStep], commits: int, force: bool) -> Event:
    require_running(session, session_id)
    open_steps = [s.key for s in steps if s.status not in ("done", "skipped")]
    if open_steps and not force:
        raise Refused(f"steps not done yet: {', '.join(open_steps)} (use --force to finish anyway)")
    done = sum(1 for s in steps if s.status == "done")
    return Event(
        kind="execution.finished",
        session_id=session_id,
        payload={
            "steps_done": done,
            "commits": commits,
            "summary": f"execution finished: {done} steps, {commits} commits",
        },
    )


def trailer_keys(value: str) -> list[str]:
    """Step keys from a `Plan-Step:` trailer value (comma or space separated)."""
    return [part for part in value.replace(",", " ").split() if part]


def line_marker(target: str) -> tuple[str, str] | None:
    """(sha, "path:side:line") for an `exec:line:<sha>:<side>:<line>:<path>` comment target."""
    if not target.startswith("exec:line:"):
        return None
    _, _, sha, side, line, path = target.split(":", 5)
    return sha, f"{path}:{side}:{line}"


def diff_line(diff: str, path: str, side: str, line: int) -> str | None:
    """The text of line `line` (old or new numbering) of `path` in a unified diff."""
    current: str | None = None
    old_no = new_no = 0
    for raw in diff.splitlines():
        if raw.startswith("diff --git"):
            current = None
            continue
        if raw.startswith("+++ "):
            name = raw[4:].strip()
            current = name[2:] if name.startswith(("a/", "b/")) else name
            continue
        if raw.startswith("--- "):
            name = raw[4:].strip()
            if name != "/dev/null":
                current = name[2:] if name.startswith(("a/", "b/")) else name
            continue
        if raw.startswith("@@"):
            try:
                ranges = raw.split("@@")[1].split()
                old_no = int(ranges[0][1:].split(",")[0])
                new_no = int(ranges[1][1:].split(",")[0])
            except IndexError, ValueError:
                continue
            continue
        if current != path or not raw:
            continue
        marker, text = raw[0], raw[1:]
        if marker == " ":
            if (side == "old" and old_no == line) or (side == "new" and new_no == line):
                return f" {text}"
            old_no, new_no = old_no + 1, new_no + 1
        elif marker == "-":
            if side == "old" and old_no == line:
                return f"-{text}"
            old_no += 1
        elif marker == "+":
            if side == "new" and new_no == line:
                return f"+{text}"
            new_no += 1
    return None


# --- Markdown for the agent ---------------------------------------------------------

_ICON = {"pending": "[ ]", "in_progress": "[~]", "done": "[x]", "blocked": "[!]", "skipped": "[-]"}


def render_status(
    session: ExecSession, steps: list[ExecStep], commits: list[LinkedCommit], me: str | None = None
) -> str:
    by_step: dict[str, list[LinkedCommit]] = {}
    for c in commits:
        by_step.setdefault(c.step_key, []).append(c)
    files = files_by_step(session, steps, commits)
    done = sum(1 for s in steps if s.status in ("done", "skipped"))
    lines = [f"# Execution of {session.session_id}: {done}/{len(steps)} steps finished", ""]
    for s in sorted(steps, key=lambda x: x.position):
        suffix = f" — {s.note}" if s.note else ""
        gate = ", in review" if in_review(session, s) else (", review gate" if s.gate else "")
        lines.append(f"- {_ICON[s.status]} {s.position}. `{s.key}` {s.title} ({s.status}{gate}){suffix}")
        lines += [f"  - {c.sha[:10]} {c.subject}" for c in by_step.get(s.key, [])]
        lines += _files_line(s, files[s.key])
    upcoming = next_step(steps)
    if session.paused_at and session.paused_after:
        lines += ["", f"**Paused for the user's review.** {gate_hint(session.paused_after)}"]
    elif session.paused_at:
        lines += [
            "",
            f"**Paused by {_by(session.paused_by if session.paused_by != me else None)}.** {paused_hint(session, me)}",
        ]
    elif upcoming:
        lines += ["", f"Next: `{upcoming.key}` ({upcoming.title})."]
    elif all(s.status in ("done", "skipped") for s in steps):
        lines += ["", "All steps finished. End the session with `bbq-me exec finish`."]
    return "\n".join(lines) + "\n"


def _files_line(step: ExecStep, files: list[StepFile]) -> list[str]:
    """How the step's files compare with the plan, once there is something to compare."""
    planned = [f for f in files if f.change]
    touched = [f for f in planned if f.state != "planned"]
    extra = [f.path for f in files if not f.change]
    if step.status == "skipped" or not (touched or extra or (planned and step.status == "done")):
        return []
    parts = [f"{len(touched)}/{len(planned)} planned files changed"] if planned else []
    missing = [f"`{f.path}`" for f in planned if f.state == "planned"]
    if missing:
        parts.append(f"not yet: {', '.join(missing)}")
    uncommitted = [f"`{f.path}`" for f in planned if f.state == "changing"]
    if uncommitted:
        parts.append(f"uncommitted: {', '.join(uncommitted)}")
    if extra:
        parts.append(f"not in the plan: {', '.join(f'`{p}`' for p in extra)}")
    return [f"  - files: {'; '.join(parts)}"]


def render_next(steps: list[ExecStep]) -> str:
    """The next step to work on (the caller refuses first while the user has paused)."""
    step = next_step(steps)
    if step is None:
        blocked = [s.key for s in steps if s.status == "blocked"]
        if blocked:
            return f"No step can start: blocked {', '.join(blocked)}. Resolve that with the user.\n"
        return "Every step is finished. End the session with `bbq-me exec finish`.\n"
    lines = [f"# Next: {step.position}. {step.title} (`{step.key}`)", ""]
    if step.summary:
        lines += [step.summary, ""]
    if step.impacts:
        lines.append("Expected changes:")
        lines += [
            f"- `{i['path']}` ({i['change']}){': ' + i['description'] if i.get('description') else ''}"
            for i in step.impacts
        ]
        lines.append("")
    lines.append(
        f"When committed: `bbq-me exec commit {step.key} <sha>` (or a `Plan-Step: {step.key}` trailer), "
        f"then `bbq-me exec done {step.key}`. Details: `bbq-me plan show`."
    )
    if step.gate:
        lines += [
            "",
            "Review gate: the user reviews this step before you go on. `exec done` pauses the execution; "
            "wait for their go-ahead with `bbq-me exec wait`.",
        ]
    return "\n".join(lines) + "\n"
