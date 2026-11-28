import pytest

from bbq_me.kernel import Refused
from bbq_me.slices.execution import core
from bbq_me.slices.execution.core import CommitInfo, ExecSession, ExecStep

NOW = "2026-11-10T10:00:00.000+00:00"
SESSION = ExecSession(session_id="s_1", title="T", repo_path="/repo", phase="execute")


def steps() -> list[ExecStep]:
    payload = {
        "steps": [
            {"key": "db", "title": "DB", "position": 1, "depends": [], "skipped": False},
            {"key": "svc", "title": "Service", "position": 2, "depends": ["db"], "skipped": False},
            {"key": "docs", "title": "Docs", "position": 3, "depends": [], "skipped": True},
        ]
    }
    return core.steps_from_approval("s_1", payload, NOW)


COMMIT = CommitInfo(sha="a" * 40, subject="Add tokens table", author="Ann", committed_at=NOW)


def test_skipped_steps_arrive_skipped_and_next_respects_dependencies():
    all_steps = steps()
    assert [s.status for s in all_steps] == ["pending", "pending", "skipped"]
    assert core.next_step(all_steps).key == "db"


def test_activity_says_what_the_user_is_waiting_for():
    all_steps = steps()
    assert core.activity(all_steps) == ("starting", all_steps[0])  # approved, nothing started yet
    working = core.set_status(SESSION, "s_1", all_steps, "db", "in_progress", "", NOW)[0]
    assert core.activity([working, *all_steps[1:]]) == ("working", working)
    blocked = core.set_status(SESSION, "s_1", all_steps, "db", "blocked", "no access", NOW)[0]
    assert core.activity([blocked, *all_steps[1:]]) == ("blocked", blocked)  # svc needs db: nothing can start
    finished = [s.model_copy(update={"status": "done"}) if s.status != "skipped" else s for s in all_steps]
    assert core.activity(finished) == ("finishing", None)


def test_the_step_in_focus_follows_the_agent_unless_the_user_picked_one():
    all_steps = steps()
    assert core.focus(SESSION, all_steps, [], None) == (all_steps[0], False)  # about to start
    assert core.focus(SESSION, all_steps, [], "svc") == (all_steps[1], True)  # the user's pick stays
    assert core.focus(SESSION, all_steps, [], "gone") == (all_steps[0], False)
    linked, working, _ = core.link(SESSION, "s_1", all_steps, {}, "db", COMMIT, "cli", NOW)
    assert core.focus(SESSION, all_steps, [linked], "commit:aaaaaaa") == (all_steps[0], True)
    done = working.model_copy(update={"status": "done"})
    assert core.focus(SESSION, [done, *all_steps[1:]], [], None)[0].key == "svc"  # on to the next step
    # at a review gate: the step to review; once everything is finished: the step done last
    gate = SESSION.model_copy(update={"paused_at": NOW, "paused_after": "db"})
    assert core.focus(gate, [done, *all_steps[1:]], [], None)[0].key == "db"
    finished = [done, all_steps[1].model_copy(update={"status": "done"}), all_steps[2]]
    assert core.focus(SESSION.model_copy(update={"phase": "done"}), finished, [], None)[0].key == "svc"


def test_linking_starts_the_step_and_rejects_double_links():
    linked, changed, events = core.link(SESSION, "s_1", steps(), {}, "db", COMMIT, "cli", NOW)
    assert linked.step_key == "db" and changed.status == "in_progress"
    assert [e.kind for e in events] == ["execution.commit_linked", "execution.step_changed"]
    again = core.link(SESSION, "s_1", steps(), {COMMIT.sha: linked}, "db", COMMIT, "cli", NOW)
    assert again == (None, None, [])
    with pytest.raises(Refused, match="already linked to step 'db'"):
        core.link(SESSION, "s_1", steps(), {COMMIT.sha: linked}, "svc", COMMIT, "cli", NOW)


def test_skipped_and_unknown_steps_are_refused():
    with pytest.raises(Refused, match="skipped"):
        core.link(SESSION, "s_1", steps(), {}, "docs", COMMIT, "cli", NOW)
    with pytest.raises(Refused, match="no step 'nope'"):
        core.set_status(SESSION, "s_1", steps(), "nope", "done", "", NOW)
    with pytest.raises(Refused, match="not executing"):
        core.link(SESSION.model_copy(update={"phase": "plan"}), "s_1", steps(), {}, "db", COMMIT, "cli", NOW)


def test_blocking_needs_a_reason_and_finish_needs_all_steps():
    with pytest.raises(Refused, match="why"):
        core.set_status(SESSION, "s_1", steps(), "db", "blocked", " ", NOW)
    with pytest.raises(Refused, match="db, svc"):
        core.finish(SESSION, "s_1", steps(), 0, force=False)
    assert core.finish(SESSION, "s_1", steps(), 0, force=True).kind == "execution.finished"


def test_trailer_keys_and_line_markers():
    assert core.trailer_keys("db, svc") == ["db", "svc"]
    assert core.line_marker("exec:line:abc1234:new:12:src/a:b.py") == ("abc1234", "src/a:b.py:new:12")
    assert core.line_marker("plan") is None


DIFF = """\
diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,3 +1,3 @@
 import os
-x = 1
+x = 2
 print(x)
"""


@pytest.mark.parametrize(
    ("side", "line", "expected"),
    [("new", 2, "+x = 2"), ("old", 2, "-x = 1"), ("new", 3, " print(x)"), ("old", 3, " print(x)"), ("new", 9, None)],
)
def test_diff_line_finds_the_commented_text(side, line, expected):
    assert core.diff_line(DIFF, "app.py", side, line) == expected


def test_a_paused_execution_takes_no_new_step_but_records_work_already_made():
    paused, event = core.pause(SESSION, "s_1", NOW)
    assert event.kind == "execution.paused" and paused.paused_at == NOW
    assert core.pause(paused, "s_1", NOW) is None  # pausing twice changes nothing

    with pytest.raises(Refused, match="paused the execution"):
        core.require_running(paused, "s_1")
    with pytest.raises(Refused, match="paused the execution"):
        core.set_status(paused, "s_1", steps(), "db", "in_progress", "", NOW)
    with pytest.raises(Refused, match="paused the execution"):
        core.finish(paused, "s_1", steps(), 0, force=True)
    # a commit made before the pause is still linked, a step still marked done
    linked, _, _ = core.link(paused, "s_1", steps(), {}, "db", COMMIT, "cli", NOW)
    assert linked is not None
    assert core.set_status(paused, "s_1", steps(), "db", "done", "", NOW)[0].status == "done"
    assert "**Paused by the user.**" in core.render_status(paused, steps(), [])

    running, event = core.resume(paused, "s_1")
    assert event.kind == "execution.resumed" and running.paused_at is None
    assert core.resume(running, "s_1") is None


def gated_steps() -> list[ExecStep]:
    payload = {
        "steps": [
            {"key": "db", "title": "DB", "position": 1, "depends": [], "skipped": False, "gate": True},
            {"key": "svc", "title": "Service", "position": 2, "depends": ["db"], "skipped": False},
            {"key": "docs", "title": "Docs", "position": 3, "depends": [], "skipped": True, "gate": True},
        ]
    }
    return core.steps_from_approval("s_1", payload, NOW)


def test_finishing_a_gated_step_pauses_for_the_users_review():
    all_steps = gated_steps()
    assert [s.gate for s in all_steps] == [True, False, False]  # a skipped step is never reached
    assert "Review gate:" in core.render_next(all_steps)
    started, events, paused = core.set_status(SESSION, "s_1", all_steps, "db", "in_progress", "", NOW)
    assert paused is None and len(events) == 1

    done, events, paused = core.set_status(SESSION, "s_1", [started, *all_steps[1:]], "db", "done", "", NOW)
    assert [e.kind for e in events] == ["execution.step_changed", "execution.paused"]
    assert events[1].payload["reason"] == "gate" and events[1].payload["key"] == "db"
    assert paused.paused_at == NOW and paused.paused_after == "db"

    after = [done, *all_steps[1:]]
    with pytest.raises(Refused, match="reviews the work after step `db`"):
        core.require_running(paused, "s_1")
    with pytest.raises(Refused, match="bbq-me exec wait"):
        core.set_status(paused, "s_1", after, "svc", "in_progress", "", NOW)
    status = core.render_status(paused, after, [])
    assert "**Paused for the user's review.**" in status and "(done, in review)" in status
    assert "(done, review gate)" in core.render_status(SESSION, after, [])  # passed: a gate like any other
    # marking it done again does not pause twice; an ungated step never pauses
    assert core.set_status(paused, "s_1", after, "db", "done", "", NOW)[2] is None
    assert core.set_status(SESSION, "s_1", after, "svc", "done", "", NOW)[2] is None

    running, event = core.resume(paused, "s_1")
    assert event.kind == "execution.resumed" and (running.paused_at, running.paused_after) == (None, None)


def test_a_gate_reached_while_the_user_has_paused_does_not_pause_again():
    paused, _ = core.pause(SESSION, "s_1", NOW)
    _, events, changed = core.set_status(paused, "s_1", gated_steps(), "db", "done", "", NOW)
    assert changed is None and [e.kind for e in events] == ["execution.step_changed"]


ALICE = "Alice Example <alice@example.com>"
BOB = "Bob Builder <bob@example.com>"


def test_pause_and_resume_name_their_person():
    paused, event = core.pause(SESSION, "s_1", NOW, BOB)
    assert paused.paused_by == BOB and event.actor == BOB and event.payload["summary"] == "paused by Bob Builder"
    with pytest.raises(Refused, match=r"^Bob Builder paused the execution"):
        core.require_running(paused, "s_1", me=ALICE)
    with pytest.raises(Refused, match=r"^The user paused the execution"):
        core.require_running(paused, "s_1", me=BOB)
    assert "**Paused by Bob Builder.**" in core.render_status(paused, steps(), [], me=ALICE)
    running, resumed = core.resume(paused, "s_1", ALICE)
    assert running.paused_by is None and resumed.actor == ALICE
    assert resumed.payload["summary"] == "resumed by Alice Example"


# --- files: planned, being changed, changed (ADR 0012) ----------------------------------


def file_steps() -> list[ExecStep]:
    payload = {
        "steps": [
            {
                "key": "db",
                "title": "DB",
                "position": 1,
                "impacts": [
                    {"path": "migrations/0002_tokens.sql", "change": "new", "description": "the table"},
                    {"path": "src/db.py", "change": "modify"},
                    {"path": "docs/", "change": "modify"},
                    {"path": "old.py -> new.py", "change": "rename"},
                ],
            },
            {"key": "svc", "title": "Service", "position": 2, "impacts": [{"path": "src/db.py", "change": "modify"}]},
            {"key": "docs", "title": "Docs", "position": 3, "skipped": True, "impacts": [{"path": "README.md"}]},
        ]
    }
    return core.steps_from_approval("s_1", payload, NOW)


def linked(key: str, sha: str, *files: str) -> core.LinkedCommit:
    info = CommitInfo(sha=sha * 40, subject="Work", author="Ann", committed_at=NOW, files=files)
    return core.LinkedCommit(**info.model_dump(), session_id="s_1", step_key=key, linked_by="cli", linked_at=NOW)


def test_a_steps_files_say_how_far_each_one_is():
    db = file_steps()[0]
    assert [f.state for f in core.step_files(db, [])] == ["planned"] * 4
    commits = [linked("db", "a", "migrations/0002_tokens.sql", "docs/adr/0001.md", "new.py", "Makefile")]
    files = core.step_files(db, commits, changing=["src/db.py"])
    assert [(f.path, f.change, f.state) for f in files] == [
        ("migrations/0002_tokens.sql", "new", "changed"),
        ("src/db.py", "modify", "changing"),  # uncommitted in the working tree
        ("docs/", "modify", "changed"),  # a directory: any file below it
        ("old.py -> new.py", "rename", "changed"),  # either side of a rename
        ("Makefile", "", "changed"),  # changed, but not in the plan
    ]
    assert files[0].description == "the table"


def test_uncommitted_changes_count_for_the_step_at_work_only():
    all_steps = file_steps()
    assert core.note_worktree(SESSION, all_steps, ["unrelated.txt"]) is None  # nothing the plan names
    noted = core.note_worktree(SESSION, all_steps, ["src/db.py", "docs/guide.md", "unrelated.txt"])
    session, event = noted
    assert session.changing == ("src/db.py", "docs/")
    assert event.kind == "execution.files_changing" and event.payload["key"] == "db"
    assert event.payload["paths"] == ["src/db.py", "docs/"] and "db: changing src/db.py" in event.payload["summary"]
    assert core.note_worktree(session, all_steps, ["docs/guide.md", "src/db.py"]) is None  # the same answer: no event

    files = core.files_by_step(session, all_steps, [])
    assert [f.state for f in files["db"]] == ["planned", "changing", "changing", "planned"]
    assert [f.state for f in files["svc"]] == ["planned"]  # `src/db.py` is db's work right now, not svc's

    # finishing the step forgets what the working tree said about it; the next reading is about `svc`
    done, _, after = core.set_status(session, "s_1", all_steps, "db", "done", "", NOW)
    assert after.changing == () and after.paused_at is None
    session, event = core.note_worktree(after, [done, *all_steps[1:]], ["src/db.py"])
    assert session.changing == ("src/db.py",) and event.payload["key"] == "svc"
    cleared, event = core.note_worktree(session, [done, *all_steps[1:]], [])
    assert cleared.changing == () and event.payload["paths"] == []
    assert core.note_worktree(SESSION.model_copy(update={"phase": "done"}), all_steps, ["src/db.py"]) is None


def test_progress_counts_steps_and_planned_files():
    all_steps = file_steps()
    start = core.progress(SESSION, all_steps, [])
    assert (start.steps, start.steps_done, start.files, start.files_touched) == (2, 0, 5, 0)  # skipped: not counted
    assert start.fraction == 0

    changing = SESSION.model_copy(update={"changing": ("src/db.py",)})
    commits = [linked("db", "a", "migrations/0002_tokens.sql")]
    half = core.progress(changing, all_steps, commits)
    assert (half.steps_done, half.files_touched) == (0, 2)
    assert 0 < half.fraction < 0.5  # two of db's four files: part of the first of two steps

    done = [all_steps[0].model_copy(update={"status": "done"}), *all_steps[1:]]
    assert core.progress(SESSION, done, commits).fraction == 0.5
    finished = [s.model_copy(update={"status": "done"}) if s.status != "skipped" else s for s in all_steps]
    assert core.progress(SESSION.model_copy(update={"phase": "done"}), finished, commits).fraction == 1


def test_the_agents_status_compares_the_files_with_the_plan():
    all_steps = file_steps()
    assert "files:" not in core.render_status(SESSION, all_steps, [])  # nothing to compare yet
    changing = SESSION.model_copy(update={"changing": ("src/db.py",)})
    commits = [linked("db", "a", "migrations/0002_tokens.sql", "Makefile")]
    status = core.render_status(changing, all_steps, commits)
    assert (
        "  - files: 2/4 planned files changed; not yet: `docs/`, `old.py -> new.py`; "
        "uncommitted: `src/db.py`; not in the plan: `Makefile`"
    ) in status
    done = [all_steps[0].model_copy(update={"status": "done"}), *all_steps[1:]]
    assert "0/4 planned files changed" in core.render_status(SESSION, done, [])  # done without its files: said


def test_the_files_of_a_diff():
    diff = (
        "diff --git a/src/a.py b/src/a.py\n--- a/src/a.py\n+++ b/src/a.py\n@@ -1 +1 @@\n-x\n+y\n"
        "diff --git a/new.txt b/new.txt\nnew file mode 100644\n--- /dev/null\n+++ b/new.txt\n@@ -0,0 +1 @@\n+hi\n"
        "diff --git a/old.py b/moved.py\nsimilarity index 100%\nrename from old.py\nrename to moved.py\n"
    )
    assert core.diff_files(diff) == ("src/a.py", "new.txt", "old.py", "moved.py")
    assert core.diff_files("") == ()
