import pytest

from bbq_me.kernel import Refused
from bbq_me.slices.session import core
from bbq_me.slices.session.core import StartSession, UpdateSession

NOW = "2026-11-10T10:00:00.000+00:00"
LATER = "2026-11-10T11:00:00.000+00:00"


def started(**kwargs):
    session, _ = core.start(StartSession(title=" Auth rework ", repo_path="/repo", **kwargs), "s_1", NOW)
    return session


def test_start_trims_title_and_emits_started():
    session, event = core.start(StartSession(title=" Auth rework ", repo_path="/repo"), "s_1", NOW)
    assert session.title == "Auth rework"
    assert session.phase == "grill"
    assert event.kind == "session.started"
    assert event.payload["title"] == "Auth rework"


def test_skip_grill_starts_in_plan_phase():
    assert started(skip_grill=True).phase == "plan"


@pytest.mark.parametrize(
    ("phase", "kind", "expected"),
    [
        ("grill", "grill.adr_approved", "plan"),
        ("plan", "plan.approved", "execute"),
        ("execute", "execution.finished", "done"),
    ],
)
def test_phase_events_move_the_session_forward(phase, kind, expected):
    session = started().model_copy(update={"phase": phase})
    moved, event = core.on_event(session, kind, LATER)
    assert moved.phase == expected
    assert event.kind == "session.phase_changed"
    assert event.payload["previous"] == phase


def test_registering_the_adr_keeps_the_grill_phase_until_the_user_approved_it():
    assert core.on_event(started(), "grill.completed", LATER) is None
    reviewing = core.waiting_after(started(), "grill.completed", {"adr_path": "docs/adr/0001.md"})
    assert reviewing is not None and reviewing.waiting_for == "adr"
    # a rewrite during the review asks for another look; one during the plan does not
    assert core.waiting_after(started(), "grill.adr_revised", {}).waiting_for == "adr"
    planning = started().model_copy(update={"phase": "plan", "waiting_for": "approval"})
    assert core.waiting_after(planning, "grill.adr_revised", {}) is None


def test_events_for_another_phase_are_ignored():
    assert core.on_event(started(), "plan.approved", LATER) is None
    assert core.on_event(started(), "unrelated.event", LATER) is None


def test_done_sessions_cannot_be_updated_or_closed_again():
    closed, _ = core.close(started(), LATER)
    with pytest.raises(Refused):
        core.update(closed, UpdateSession(title="x"), LATER)
    with pytest.raises(Refused):
        core.close(closed, LATER)


def test_markdown_names_the_next_step():
    text = core.render(started())
    assert "phase: **grill**" in text
    assert "bbq-me grill ask" in text


@pytest.mark.parametrize(
    ("kind", "payload", "expected"),
    [
        ("grill.round_asked", {"open": 3}, "answers"),
        ("grill.answered", {"open": 2}, "answers"),
        ("grill.answered", {"open": 0}, None),
        ("grill.completed", {"adr_path": "docs/adr/0001.md"}, "adr"),
        ("grill.adr_approved", {}, None),
        ("plan.revised", {}, "approval"),
        ("plan.approved", {}, None),
        ("execution.paused", {"reason": "user"}, "resume"),
        ("execution.paused", {"reason": "gate", "key": "db"}, "review"),
        ("execution.resumed", {}, None),
    ],
)
def test_the_session_knows_when_it_waits_for_the_user(kind, payload, expected):
    waiting = started().model_copy(update={"waiting_for": "approval" if expected is None else None})
    changed = core.waiting_after(waiting, kind, payload)
    assert changed is not None and changed.waiting_for == expected
    assert core.waiting_after(changed, kind, payload) is None  # unchanged: nothing to save
    assert core.waiting_after(started(), "execution.commit_linked") is None


@pytest.mark.parametrize(
    ("remote", "project"),
    [
        ("git@github.com:acme/app.git", "github.com/acme/app"),
        ("https://github.com/acme/app", "github.com/acme/app"),
        ("https://user@GitHub.com/acme/app.git/", "github.com/acme/app"),
        ("ssh://git@github.com:22/acme/app.git", "github.com/acme/app"),
        ("git@gitlab.example.com:group/sub/app.git", "gitlab.example.com/group/sub/app"),
        ("/srv/git/app.git", "srv/git/app"),
        ("", None),
        (None, None),
    ],
)
def test_remotes_are_normalised_to_the_same_project(remote, project):
    assert core.normalise_remote(remote) == project


def test_a_session_knows_its_project_owner_and_home():
    command = StartSession(title="Auth", repo_path="/work/app", remote="git@github.com:acme/app.git")
    session, event = core.start(command, "s_1", NOW, owner="Alice <a@x.org>", home="laptop:/work/app")
    assert (session.project, session.owner, session.home) == (
        "github.com/acme/app",
        "Alice <a@x.org>",
        "laptop:/work/app",
    )
    assert event.actor == "Alice <a@x.org>" and event.payload["project"] == "github.com/acme/app"
    assert started().project == "repo"  # no remote: the directory name


def test_backfill_completes_old_sessions_and_leaves_complete_ones():
    old = started().model_copy(update={"project": None})
    filled = core.backfill(old, "https://github.com/acme/app", "Alice <a@x.org>", "laptop:/repo")
    assert filled is not None
    assert (filled.project, filled.owner, filled.home) == ("github.com/acme/app", "Alice <a@x.org>", "laptop:/repo")
    assert core.backfill(filled, None, "Bob <b@x.org>", "other:/repo") is None


def test_the_session_remembers_who_made_it_wait():
    executing = started().model_copy(update={"phase": "execute"})
    paused = core.waiting_after(executing, "execution.paused", {"reason": "user"}, "Bob <bob@example.com>")
    assert (paused.waiting_for, paused.waiting_by) == ("resume", "Bob <bob@example.com>")
    resumed = core.waiting_after(paused, "execution.resumed", {}, "Alice <alice@example.com>")
    assert (resumed.waiting_for, resumed.waiting_by) == (None, None)
