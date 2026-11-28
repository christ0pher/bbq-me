import asyncio
import os
import shutil
import subprocess
from pathlib import Path

import httpx

from bbq_me.platform.db.queries import Query, build
from bbq_me.slices.execution import service
from tests.slices.plan.fixtures import PLAN

JSON = {"Accept": "application/json"}


def sql(text: str) -> Query:
    return build({"q": text}, {}).q


ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Dev",
    "GIT_AUTHOR_EMAIL": "dev@example.com",
    "GIT_COMMITTER_NAME": "Dev",
    "GIT_COMMITTER_EMAIL": "dev@example.com",
}


def commit(repo: Path, name: str, content: str, message: str) -> str:
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(content)
    subprocess.run(["git", "add", name], cwd=repo, check=True, env=ENV)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=repo, check=True, env=ENV)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


async def approved_session(api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path) -> str:
    sid = (
        await api.post(
            "/api/sessions",
            json={"title": "T", "repo_path": str(repo), "branch": "main", "skip_grill": True},
            headers=JSON,
        )
    ).json()["id"]
    await api.post(f"/api/sessions/{sid}/plan", content=PLAN, headers={"Content-Type": "text/markdown"})
    approved = await ui.post(f"/ui/sessions/{sid}/plan/approve", data={"revision": 1})
    assert approved.status_code == 200, approved.text
    return sid


async def test_execution_flow(api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path):
    sid = await approved_session(api, ui, repo)
    # Approved, nothing started: the page says what it is waiting for.
    waiting = await ui.get(f"/ui/sessions/{sid}/execution")
    assert "Waiting for the agent to start this step" in waiting.text
    assert 'id="exec-step-db"' in waiting.text and 'id="exec-step-api"' not in waiting.text  # one step in full
    nxt = await api.get(f"/api/sessions/{sid}/exec/next")
    assert nxt.text.startswith("# Next: 1. Database schema (`db`)")
    assert "`migrations/0002_tokens.sql` (new)" in nxt.text

    sha = commit(repo, "schema.sql", "CREATE TABLE tokens (id TEXT);\n", "Add tokens table")
    linked = await api.post(f"/api/sessions/{sid}/exec/commits", json={"key": "db", "refs": ["HEAD"]})
    assert linked.status_code == 201, linked.text
    assert f"{sha[:10]} Add tokens table" in linked.text and "(in_progress)" in linked.text

    region = await ui.get(f"/ui/sessions/{sid}/execution")
    assert "Add tokens table" in region.text and f'id="diff-{sha}"' in region.text
    assert "The agent is working on this step" in region.text
    # A step the user picks comes into focus and stays; the agent's own line then names its step.
    picked = await ui.get(f"/ui/sessions/{sid}/execution", params={"focus": "api"})
    assert 'id="exec-step-api"' in picked.text and 'id="exec-focus" value="api"' in picked.text
    assert "The agent is working on step 1:" in picked.text and "Add tokens table" not in picked.text
    by_commit = await ui.get(f"/ui/sessions/{sid}/execution", params={"focus": f"commit:{sha}"})
    assert 'id="exec-step-db"' in by_commit.text  # where a comment on that commit leads
    diff = await ui.get(f"/ui/sessions/{sid}/execution/commits/{sha}")
    assert "CREATE TABLE tokens" in diff.text and 'class="js-diff"' in diff.text
    # the same changes for the wide dialog (issue #2), opened from the commit
    assert f'data-open-wide="/ui/sessions/{sid}/execution/commits/{sha}/wide"' in region.text
    wide = await ui.get(f"/ui/sessions/{sid}/execution/commits/{sha}/wide")
    assert "CREATE TABLE tokens" in wide.text and 'id="wide-dialog-title"' in wide.text
    assert "Add tokens table" in wide.text and "Step 1" in wide.text
    assert (await ui.get(f"/ui/sessions/{sid}/execution/commits/{'0' * 40}/wide")).status_code == 404

    form = await ui.get(
        f"/ui/sessions/{sid}/execution/commits/{sha}/comment",
        params={"file": "schema.sql", "line": 1, "side": "new"},
        follow_redirects=True,
    )
    assert form.status_code == 200  # followed the redirect to the feedback form
    assert f"exec:line:{sha}:new:1:schema.sql" in form.text
    assert "+CREATE TABLE tokens (id TEXT);" in form.text
    await ui.post(
        f"/ui/sessions/{sid}/feedback",
        data={"target": f"exec:line:{sha}:new:1:schema.sql", "label": "schema.sql:1", "body": "Add a primary key"},
    )
    diff = await ui.get(f"/ui/sessions/{sid}/execution/commits/{sha}")
    assert 'data-commented="schema.sql:new:1"' in diff.text

    done = await api.post(f"/api/sessions/{sid}/exec/steps", json={"key": "db", "status": "done"})
    assert "[x] 1. `db`" in done.text

    trailer_sha = commit(repo, "token.py", "class TokenService: ...\n", "Add TokenService\n\nPlan-Step: token-service")
    scanned = await api.post(f"/api/sessions/{sid}/exec/scan")
    assert "Linked 1 commit(s)" in scanned.text and trailer_sha[:10] in scanned.text

    refused = await api.post(f"/api/sessions/{sid}/exec/finish", json={"force": False})
    assert refused.status_code == 409 and "token-service, api" in refused.text
    finished = await api.post(f"/api/sessions/{sid}/exec/finish", json={"force": True})
    assert finished.status_code == 200
    session = (await api.get(f"/api/sessions/{sid}", headers=JSON)).json()
    assert session["phase"] == "done"


async def test_unknown_refs_are_refused(api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path):
    sid = await approved_session(api, ui, repo)
    response = await api.post(f"/api/sessions/{sid}/exec/commits", json={"key": "db", "refs": ["deadbeef"]})
    assert response.status_code == 409 and "git show failed" in response.text


async def test_diffs_only_for_linked_commits(api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path):
    sid = await approved_session(api, ui, repo)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    response = await ui.get(f"/ui/sessions/{sid}/execution/commits/{head}")
    assert response.status_code == 404


async def test_pause_stops_the_agent_until_the_user_resumes(api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path):
    sid = await approved_session(api, ui, repo)
    running = await api.get(f"/api/sessions/{sid}/exec/wait", params={"timeout": 1})
    assert running.status_code == 200 and "The execution runs" in running.text

    paused = await ui.post(f"/ui/sessions/{sid}/execution/pause")
    assert paused.status_code == 200 and "/execution/resume" in paused.text
    session = (await api.get(f"/api/sessions/{sid}", headers=JSON)).json()
    assert session["waiting_for"] == "resume"

    refused = await api.get(f"/api/sessions/{sid}/exec/next")
    assert refused.status_code == 409 and "bbq-me exec wait" in refused.text
    still = await api.get(f"/api/sessions/{sid}/exec/wait", params={"timeout": 0.2})
    assert still.status_code == 408

    waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/exec/wait", params={"timeout": 10}))
    await asyncio.sleep(0.1)
    resumed = await ui.post(f"/ui/sessions/{sid}/execution/resume")
    assert resumed.status_code == 200 and "/execution/pause" in resumed.text
    result = await asyncio.wait_for(waiter, 10)
    assert result.status_code == 200 and "# Next: 1. Database schema" in result.text
    session = (await api.get(f"/api/sessions/{sid}", headers=JSON)).json()
    assert session["waiting_for"] is None


async def test_a_review_gate_pauses_after_its_step_until_the_user_has_looked(
    api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path
):
    sid = (
        await api.post(
            "/api/sessions",
            json={"title": "T", "repo_path": str(repo), "branch": "main", "skip_grill": True},
            headers=JSON,
        )
    ).json()["id"]
    await api.post(f"/api/sessions/{sid}/plan", content=PLAN, headers={"Content-Type": "text/markdown"})
    await ui.post(f"/ui/sessions/{sid}/plan/steps/db/gate", data={"gate": "true"})
    await ui.post(f"/ui/sessions/{sid}/plan/approve", data={"revision": 1})

    ahead = await ui.get(f"/ui/sessions/{sid}/execution")
    assert 'data-gate="db"' in ahead.text and "The agent pauses here for your review" in ahead.text
    nxt = await api.get(f"/api/sessions/{sid}/exec/next")
    assert "Review gate: the user reviews this step before you go on." in nxt.text

    done = await api.post(f"/api/sessions/{sid}/exec/steps", json={"key": "db", "status": "done"})
    assert "**Paused for the user's review.**" in done.text and "bbq-me exec wait" in done.text
    session = (await api.get(f"/api/sessions/{sid}", headers=JSON)).json()
    assert session["waiting_for"] == "review"
    refused = await api.get(f"/api/sessions/{sid}/exec/next")
    assert refused.status_code == 409 and "reviews the work after step `db`" in refused.text

    region = await ui.get(f"/ui/sessions/{sid}/execution")
    assert 'id="review-gate"' in region.text and "Your review of step 1" in region.text
    assert 'id="exec-step-db"' in region.text  # the step to review is the one in focus
    assert "The agent waits here for your review" in region.text
    # the step under review has its own section, before Open and Done (issue #4)
    assert 'id="exec-review-title"' in region.text and 'id="exec-done-title"' not in region.text
    assert region.text.index('id="exec-review-title"') < region.text.index('id="exec-open-title"')
    assert "Step 1 · in review" in region.text
    header = await ui.get(f"/ui/sessions/{sid}/header")
    assert "Your review" in header.text and 'data-attention="execution"' in header.text

    waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/exec/wait", params={"timeout": 10}))
    await asyncio.sleep(0.1)
    resumed = await ui.post(f"/ui/sessions/{sid}/execution/resume")
    assert 'id="review-gate"' not in resumed.text and 'data-gate="db"' not in resumed.text  # passed: says nothing
    assert 'id="exec-step-token-service"' in resumed.text  # the view follows the agent again
    assert 'id="exec-review-title"' not in resumed.text and 'id="exec-done-title"' in resumed.text  # reviewed: done
    result = await asyncio.wait_for(waiter, 10)
    assert result.status_code == 200 and "# Next: 2. Extract token service" in result.text
    session = (await api.get(f"/api/sessions/{sid}", headers=JSON)).json()
    assert session["waiting_for"] is None


async def test_a_linked_commit_keeps_its_diff_without_the_repository(
    app, api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path
):
    sid = await approved_session(api, ui, repo)
    sha = commit(repo, "schema.sql", "CREATE TABLE tokens (id TEXT);\n", "Add tokens table")
    old = commit(repo, "more.sql", "CREATE TABLE more (id TEXT);\n", "Add more")
    linked = await api.post(f"/api/sessions/{sid}/exec/commits", json={"key": "db", "refs": [sha, old]})
    assert linked.status_code == 201, linked.text
    platform = app.state.platform
    async with platform.uow() as tx:  # `old` was linked before diffs were stored
        await tx.conn.execute(sql("UPDATE exec_commits SET diff = NULL WHERE sha = :sha"), sha=old)

    subprocess.run(["git", "checkout", "-q", "--detach", "HEAD~2"], cwd=repo, check=True)
    shutil.rmtree(repo / ".git")  # the repository is gone, as on a colleague's machine
    diff = await ui.get(f"/ui/sessions/{sid}/execution/commits/{sha}")
    assert diff.status_code == 200 and "CREATE TABLE tokens" in diff.text

    async with platform.uow() as tx:  # the session is at home on another server
        await tx.conn.execute(sql("UPDATE exec_sessions SET home = 'elsewhere:/repo' WHERE session_id = :id"), id=sid)
    unknown = await ui.get(f"/ui/sessions/{sid}/execution/commits/{old}")
    assert "linked before bbq-me stored diffs" in unknown.text


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, env=ENV, capture_output=True, text=True).stdout.strip()


async def test_planned_files_say_how_far_a_step_is(app, api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path):
    """Issue #3: planned -> being changed (uncommitted) -> committed, plus what the plan did not name."""
    sid = await approved_session(api, ui, repo)
    planned = await ui.get(f"/ui/sessions/{sid}/execution")
    assert 'data-file="migrations/0002_tokens.sql" data-file-state="planned"' in planned.text
    assert "0 of 1 planned files changed" in planned.text and "0 of 3 steps done" in planned.text

    # The agent edits the planned file: the working tree says so before anything is committed.
    (repo / "migrations").mkdir()
    (repo / "migrations" / "0002_tokens.sql").write_text("CREATE TABLE tokens (id TEXT);\n")
    (repo / "scratch.txt").write_text("not in the plan, not committed: not shown\n")
    scanned = await api.post(f"/api/sessions/{sid}/exec/scan")
    assert "uncommitted: `migrations/0002_tokens.sql`" in scanned.text
    changing = await ui.get(f"/ui/sessions/{sid}/execution")
    assert 'data-file="migrations/0002_tokens.sql" data-file-state="changing"' in changing.text
    assert "being changed" in changing.text and "1 of 1 files" in changing.text and "scratch.txt" not in changing.text
    await api.post(f"/api/sessions/{sid}/exec/scan")  # the same working tree: no second event
    events = await app.state.platform.feed.events_after(0, sid)
    assert [e.payload["paths"] for e in events if e.kind == "execution.files_changing"] == [
        ["migrations/0002_tokens.sql"]
    ]

    # Committed and linked: changed. A file the plan did not name is listed apart.
    (repo / "notes.md").write_text("notes\n")
    git(repo, "add", "migrations", "notes.md")
    git(repo, "commit", "-q", "-m", "Add tokens table")
    linked = await api.post(f"/api/sessions/{sid}/exec/commits", json={"key": "db", "refs": ["HEAD"]})
    assert "files: 1/1 planned files changed; not in the plan: `notes.md`" in linked.text
    await api.post(f"/api/sessions/{sid}/exec/scan")
    committed = await ui.get(f"/ui/sessions/{sid}/execution")
    assert 'data-file="migrations/0002_tokens.sql" data-file-state="changed"' in committed.text
    assert 'data-file="notes.md" data-file-state="unplanned"' in committed.text
    assert "1 of 1 planned files changed" in committed.text and "1 of 3 files" in committed.text

    data = (await api.get(f"/api/sessions/{sid}/exec", headers=JSON)).json()
    assert [(f["path"], f["state"]) for f in data["files"]["db"]] == [
        ("migrations/0002_tokens.sql", "changed"),
        ("notes.md", "changed"),
    ]
    assert data["commits"][0]["files"] == ["migrations/0002_tokens.sql", "notes.md"]
    assert data["progress"]["files_touched"] == 1 and data["progress"]["files"] == 3

    # A commit linked before files were kept gets them from its stored diff when the server starts.
    platform = app.state.platform
    async with platform.uow() as tx:
        await tx.conn.execute(sql("UPDATE exec_commits SET files = NULL"))
    assert (await api.get(f"/api/sessions/{sid}/exec", headers=JSON)).json()["commits"][0]["files"] == []
    assert await service.backfill_files(platform.uow, platform.settings.home) == 1
    assert (await api.get(f"/api/sessions/{sid}/exec", headers=JSON)).json()["commits"][0]["files"] == [
        "migrations/0002_tokens.sql",
        "notes.md",
    ]
