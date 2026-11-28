"""A tour through every tab in every state, light and dark, desktop and phone.

Run with BBQ_ME_SCREENSHOTS=<dir> for design reviews; without it, it still
checks that every screen renders without browser errors. With
BBQ_ME_DETECTOR=<path to impeccable's detect-antipatterns-browser.js> it also
writes the detector's findings per screen and scheme to <dir>/detector.json.
"""

import json
import os
import sqlite3
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import Page, expect

from bbq_me.platform import discovery
from tests.conftest import TOKEN
from tests.slices.execution.test_api import commit

pytestmark = pytest.mark.e2e

JSON = {"Accept": "application/json"}
MD = {"Content-Type": "text/markdown"}

ROUND = """\
# Due dates: scope
Three quick decisions before I write the ADR.

## How precise should a due date be?
choices: Date only | Date and time
recommended: Date only
why: A todo list rarely needs times; dates avoid time-zone trouble.

## How should overdue todos show up in `list`?
choices: Marker "!" | Separate "Overdue" section | Sort to top
multi: true
recommended: Marker "!" | Sort to top
why: Visible at a glance without changing the output format much.

```text
[!] 3 Pay rent (due 2026-11-01)
[ ] 4 Buy milk (due 2026-11-12)
```

## Anything else I should know?
"""

ADR = """\
# 1. Due dates for todos

- Status: accepted
- Date: 2026-11-10

## Context and Problem Statement

Todos have no notion of time. Users want to see what is due and what is late, without
turning the list into a calendar.

## Decision Drivers

- Typing a date must be quick: `today`, `tomorrow`, `+3d`.
- `list` keeps its one-line-per-todo format; scripts parse it.

## Considered Options

1. Date only, optional per todo
2. Date and time, with a time zone
3. Free-text reminders ("next week")

## Decision Outcome

- **Date only**, optional per todo. Times bring time zones, and nobody asked for them.
- **Overdue todos get a `!` marker** in `list`; order stays unchanged.

### Consequences

- Good: no time-zone handling, the store gains one nullable column.
- Bad: "due at 9:00" cannot be expressed; reminders need their own decision.
"""

ADR_REWRITTEN = ADR.replace(
    "- **Overdue todos get a `!` marker** in `list`; order stays unchanged.",
    "- **Overdue todos get a `!` marker** in `list` and sort to the top, oldest first.\n"
    "- Todos without a due date keep their place below the dated ones.",
)

PLAN = """\
# Plan: Due dates for todos

Implements ADR 0001: optional date-only due dates and a `!` marker for overdue todos.

## Parse due dates {#parse-due}
risk: low
effort: S
files: todo/dates.py (new), tests/test_dates.py (new)

A pure `parse_due(text, today)` that understands `2026-11-30`, `today`, `tomorrow` and `+3d`.

### Details
`today` is a parameter so the tests are deterministic.

### Changes
- `todo/dates.py` (new): parse_due
- `tests/test_dates.py` (new): ISO, shortcuts, invalid input

### Example
```diff todo/dates.py
+def parse_due(text: str, today: date) -> date:
+    if text == "today":
+        return today
+    return date.fromisoformat(text)
```

## Due date on the model {#model-due}
risk: low
effort: S
files: todo/store.py (modify)

`Todo` gets an optional `due` and an `is_overdue(today)` method.

### Changes
- `todo/store.py` (modify): `due` field, `is_overdue`

## CLI: --due and the overdue marker {#cli-due}
depends: parse-due, model-due
risk: medium
effort: M
files: todo/cli.py (modify), tests/test_cli.py (new)

`add` takes `--due <date>`; `list` marks overdue todos with `!`.

### Details
Medium risk: the `list` line format changes; scripts that parse it may break.

### Changes
- `todo/cli.py` (modify): parse `--due`, format the marker
- `tests/test_cli.py` (new): output for due, overdue and done todos

## README {#docs}
depends: cli-due
risk: low
effort: S
files: README.md (new)

Document `--due` and the `!` marker.

### Changes
- `README.md` (new): usage with examples
"""

# A plan the estimate flags: one step that does too much, and a lot of files overall.
COMPLEX_PLAN = """\
# Plan: Sync todos between devices

Todos move from the local JSON file to a small sync server.

## Storage behind an interface {#storage-port}
risk: low
effort: S
lines: 80
files: todo/store.py (modify), todo/ports.py (new)

`Store` becomes a protocol; the JSON file is its first implementation.

## Sync server, client and conflict handling {#sync}
depends: storage-port
risk: high
effort: L
lines: 620
files: server/app.py (new), server/db.py (new), server/auth.py (new), todo/sync.py (new), todo/conflicts.py (new), todo/store.py (modify), todo/cli.py (modify), todo/json_store.py (delete), tests/test_sync.py (new)

The server, the client that talks to it, and last-write-wins conflict handling, in one go.

### Details
High risk: the local file is replaced, a failed sync must never lose todos.

## Offline queue {#offline}
depends: sync
risk: medium
effort: M
lines: 180
files: todo/queue.py (new), todo/sync.py (modify), tests/test_queue.py (new)

Changes made offline are queued and replayed on the next sync.

## `todo sync` command and README {#cli-sync}
depends: sync
risk: low
effort: S
lines: 60
files: todo/cli.py (modify), README.md (modify)

A manual `todo sync`, and how to set the server up.
"""

DATES_TEST = """\
from datetime import date

from todo.dates import parse_due


def test_tomorrow():
    assert parse_due("tomorrow", date(2026, 11, 29)) == date(2026, 11, 30)
"""

DATES = """\
from datetime import date, timedelta


def parse_due(text: str, today: date) -> date:
    if text == "today":
        return today
    if text == "tomorrow":
        return today + timedelta(days=1)
    return date.fromisoformat(text)
"""


def shots(page: Page, name: str) -> None:
    """Light and dark screenshots of the current page (and detector findings, if asked for)."""
    target = os.environ.get("BBQ_ME_SCREENSHOTS")
    if not target:
        return
    Path(target).mkdir(parents=True, exist_ok=True)
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        page.wait_for_timeout(300)  # let styles settle
        page.screenshot(path=str(Path(target) / f"{name}-{scheme}.png"), full_page=True)
        if scheme == "light":  # what fits on one screen without scrolling
            page.screenshot(path=str(Path(target) / f"{name}-fold.png"))
        detect(page, Path(target) / "detector.json", f"{name}-{scheme}")
    page.emulate_media(color_scheme="light")


def detect(page: Page, report: Path, screen: str) -> None:
    detector = os.environ.get("BBQ_ME_DETECTOR")
    if not detector:
        return
    page.evaluate("window.__IMPECCABLE_CONFIG__ = {autoScan: false}")
    if not page.evaluate("typeof window.impeccableDetectAsync === 'function'"):
        page.add_script_tag(path=detector)
    findings = page.evaluate("window.impeccableDetectAsync({visualContrast: true})")
    results = json.loads(report.read_text()) if report.exists() else {}
    results[screen] = findings
    report.write_text(json.dumps(results, indent=1))


def open_tab(page: Page, name: str) -> None:
    page.get_by_role("tab", name=name).click()
    page.wait_for_timeout(600)  # the SSE stream keeps the network busy: no networkidle


@pytest.fixture
def api(live_server: str):
    with httpx.Client(base_url=live_server, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=30) as client:
        yield client


@pytest.fixture
def ui(live_server: str):
    port = live_server.rsplit(":", 1)[1]
    with httpx.Client(base_url=live_server, cookies={f"bbq_me_auth_{port}": TOKEN}, timeout=30) as client:
        yield client


def start(api: httpx.Client, repo: Path, title: str) -> str:
    return api.post(
        "/api/sessions", json={"title": title, "repo_path": str(repo), "branch": "main"}, headers=JSON
    ).json()["id"]


def comment(ui: httpx.Client, sid: str, target: str, body: str, label: str = "", quote: str | None = None) -> None:
    data = {"target": target, "body": body, "label": label} | ({"quote": quote} if quote else {})
    ui.post(f"/ui/sessions/{sid}/feedback", data=data).raise_for_status()


BOB = "Bob Builder <bob@example.com>"


def as_colleague(db: Path, statement: str, *params: str) -> None:
    """What a colleague did through their own server (ADR 0011), written straight into the database."""
    with sqlite3.connect(db) as conn:
        conn.execute(statement, params)


def test_tour(page: Page, live_server: str, api: httpx.Client, ui: httpx.Client, repo: Path, tmp_path: Path):
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(f"{exc.name}: {exc.message}"))
    # A live refresh still in flight when the tour navigates away is aborted: not an error of the page.
    page.on(
        "console",
        lambda msg: (
            errors.append(f"console {msg.text}") if msg.type == "error" and "Failed to fetch" not in msg.text else None
        ),
    )
    page.set_viewport_size({"width": 1512, "height": 860})  # a 14" MacBook browser window
    page.goto(f"{live_server}/login?token={TOKEN}")
    shots(page, "00-sessions-empty")

    # A session that went all the way: answered grill, approved plan, commits, comments.
    done = start(api, repo, "Due dates for todos")
    answered = ROUND.replace("I should know?\n", "I should know?\nrecommended: Nothing else.\n")
    api.post(f"/api/sessions/{done}/grill/rounds", content=answered, headers=MD).raise_for_status()
    ui.post(f"/ui/sessions/{done}/grill/accept").raise_for_status()
    (repo / "docs/adr").mkdir(parents=True)
    (repo / "docs/adr/0001-due-dates.md").write_text(ADR)
    api.post(f"/api/sessions/{done}/grill/done", json={"adr_path": "docs/adr/0001-due-dates.md"}).raise_for_status()
    comment(ui, done, "adr", "Should reminders get their own ADR later?", "ADR")
    ui.post(f"/ui/sessions/{done}/grill/adr/approve").raise_for_status()
    api.post(f"/api/sessions/{done}/plan", content=PLAN, headers=MD).raise_for_status()
    comment(ui, done, "plan:step:cli-due", "Keep the old format behind a flag?", "Step cli-due")
    ui.post(f"/ui/sessions/{done}/plan/steps/docs/skip", data={"skipped": "true"}).raise_for_status()
    ui.post(f"/ui/sessions/{done}/plan/approve", data={"revision": "2"})  # the skip made revision 2.raise_for_status()
    # The commits change the files the plan names: the execution shows how far each one is (ADR 0012).
    first = commit(repo, "todo/dates.py", DATES, "Add parse_due")
    tested = commit(repo, "tests/test_dates.py", DATES_TEST, "Test parse_due")
    api.post(
        f"/api/sessions/{done}/exec/commits", json={"key": "parse-due", "refs": [first, tested]}
    ).raise_for_status()
    api.post(f"/api/sessions/{done}/exec/steps", json={"key": "parse-due", "status": "done"}).raise_for_status()
    second = commit(repo, "todo/store.py", "class Todo:\n    due: date | None = None\n", "Add due to Todo")
    api.post(f"/api/sessions/{done}/exec/commits", json={"key": "model-due", "refs": [second]}).raise_for_status()
    comment(
        ui,
        done,
        f"exec:line:{first}:new:7:todo/dates.py",
        "Accept +3d as well?",
        "todo/dates.py line 7",
        "    return today",
    )

    # A session waiting in the grill, and one with a plan the user is still shaping.
    grilling = start(api, repo, "Export to CSV")
    api.post(f"/api/sessions/{grilling}/grill/rounds", content=ROUND, headers=MD).raise_for_status()
    opening = api.get(f"/api/sessions/{grilling}/grill", headers=JSON).json()["questions"][0]["id"]
    ui.post(f"/ui/sessions/{grilling}/grill/questions/{opening}/send", data={"choice": "Date only"}).raise_for_status()
    follow_up = "## Which date format do users type?\nafter: 1\nchoices: ISO (2026-11-30) | Local (30.11.2026)\nrecommended: ISO (2026-11-30)\nwhy: Unambiguous across locales.\n"
    api.post(f"/api/sessions/{grilling}/grill/rounds", content=follow_up, headers=MD).raise_for_status()
    planning = start(api, repo, "Recurring todos")
    api.post(f"/api/sessions/{planning}/grill/done", json={"adr_path": "docs/adr/0001-due-dates.md"})
    ui.post(f"/ui/sessions/{planning}/grill/adr/approve").raise_for_status()
    api.post(f"/api/sessions/{planning}/plan", content=PLAN, headers=MD).raise_for_status()
    ui.post(
        f"/ui/sessions/{planning}/plan/order", data={"order": ["cli-due", "parse-due", "model-due", "docs"]}
    ).raise_for_status()

    page.goto(f"{live_server}/ui/sessions")
    shots(page, "01-sessions")

    page.goto(f"{live_server}/ui/sessions/{grilling}")
    expect(page.locator("[data-question] h2")).to_contain_text("date format", timeout=10_000)
    shots(page, "10-grill-one-at-a-time")
    # Working on another question while the agent sends a new one: it arrives right below the current one.
    rows = page.get_by_role("region", name="Open").locator("li button")
    rows.nth(1).click()
    expect(page.locator("[data-question] h2")).not_to_contain_text("date format", timeout=10_000)
    newer = "## Should the export include completed todos?\nchoices: Yes | Only open ones\nrecommended: Yes\nwhy: An export is a backup first.\n"
    api.post(f"/api/sessions/{grilling}/grill/rounds", content=newer, headers=MD).raise_for_status()
    expect(rows.nth(1)).to_contain_text("completed todos", timeout=10_000)
    page.wait_for_timeout(400)
    shots(page, "13-grill-new-question")

    # Everything answered, the agent has not finished the grilling yet.
    waiting = start(api, repo, "Tags for todos")
    api.post(f"/api/sessions/{waiting}/grill/rounds", content=answered, headers=MD).raise_for_status()
    ui.post(f"/ui/sessions/{waiting}/grill/accept").raise_for_status()
    page.goto(f"{live_server}/ui/sessions/{waiting}")
    expect(page.get_by_text("Everything is answered.")).to_be_visible(timeout=10_000)
    shots(page, "14-grill-all-answered")

    page.goto(f"{live_server}/ui/sessions/{done}")
    open_tab(page, "BBQing")
    shots(page, "11-grill-done")
    open_tab(page, "Decisions")
    expect(page.locator("article h1", has_text="Due dates for todos")).to_be_visible(timeout=10_000)
    shots(page, "12-adr")
    # A comment on one line: its bubble (or J / K and Enter) opens the form with the line quoted.
    line = page.locator(".doc-row", has_text="order stays unchanged")
    line.hover()
    line.get_by_role("button").click()
    expect(page.locator("#comment-dialog textarea")).to_be_visible()
    page.locator("#comment-dialog textarea").fill("Overdue ones should also sort to the top.")
    shots(page, "15-adr-comment")
    page.get_by_role("button", name="Send to the agent").click()
    expect(line.locator(".doc-notes")).to_contain_text("sort to the top", timeout=10_000)
    page.keyboard.press("Escape")
    page.wait_for_timeout(1500)  # the dialog closes by itself
    shots(page, "16-adr-line-comment")
    # The agent rewrites the record and says so: the new text shows, the changed lines carry a bar.
    asked = api.get(f"/api/sessions/{done}/feedback", headers=JSON).json()
    (repo / "docs/adr/0001-due-dates.md").write_text(ADR_REWRITTEN)
    api.post(f"/api/sessions/{done}/grill/adr", json={}).raise_for_status()
    api.post(
        f"/api/sessions/{done}/feedback/{asked[-1]['id']}/reply", json={"body": "Done: overdue first, oldest on top."}
    ).raise_for_status()
    expect(page.locator(".doc-change").first).to_be_visible(timeout=10_000)
    expect(page.locator(".doc-notes").first).to_contain_text("oldest on top", timeout=10_000)
    shots(page, "17-adr-rewritten")
    # A long thread folds away to a small tab beside its line, and opens again from it.
    note = page.locator(".doc-note").first
    note.locator(".doc-note-open").click()
    expect(note.locator("[data-marker]").first).to_be_hidden()
    shots(page, "18-adr-comment-collapsed")
    note.locator(".doc-note-closed").click()
    expect(note.locator("[data-marker]").first).to_be_visible()

    # A record the user has not approved yet: the plan waits for their review.
    reviewing = start(api, repo, "Priorities for todos")
    api.post(f"/api/sessions/{reviewing}/grill/done", json={"adr_path": "docs/adr/0001-due-dates.md"})
    page.goto(f"{live_server}/ui/sessions/{reviewing}")
    expect(page.locator("#adr-review")).to_be_visible(timeout=10_000)
    shots(page, "19-adr-review")

    page.goto(f"{live_server}/ui/sessions/{planning}")
    open_tab(page, "Plan")
    expect(page.locator("[id^=step-] summary").first).to_be_visible(timeout=10_000)
    shots(page, "20-plan-problem")
    page.get_by_role("button", name="Graph", exact=True).click()
    expect(page.locator("pre.js-mermaid svg")).to_be_visible(timeout=10_000)
    shots(page, "23-plan-graph")
    page.get_by_role("button", name="Steps", exact=True).click()
    page.locator("[id^=step-] summary").first.click()
    page.wait_for_timeout(300)
    shots(page, "21-plan-step-open")

    # A plan the estimate warns about; the user answers with a review gate after the complex step.
    complex_plan = api.post(
        "/api/sessions",
        json={"title": "Sync between devices", "repo_path": str(repo), "branch": "main", "skip_grill": True},
        headers=JSON,
    ).json()["id"]
    api.post(f"/api/sessions/{complex_plan}/plan", content=COMPLEX_PLAN, headers=MD).raise_for_status()
    page.goto(f"{live_server}/ui/sessions/{complex_plan}")
    expect(page.locator("#plan-complexity")).to_be_visible(timeout=10_000)
    shots(page, "25-plan-complex")
    page.locator("#plan-complexity").get_by_role("button").click()
    expect(page.locator("[data-gate=sync]")).to_be_visible(timeout=10_000)
    page.locator("#step-s_sync summary").click()
    page.wait_for_timeout(300)
    shots(page, "26-plan-gated")
    page.get_by_role("button", name="Graph", exact=True).click()
    expect(page.locator("pre.js-mermaid svg")).to_be_visible(timeout=10_000)
    shots(page, "27-plan-gated-graph")
    page.get_by_role("button", name="Steps", exact=True).click()

    page.goto(f"{live_server}/ui/sessions/{done}")
    open_tab(page, "Plan")
    expect(page.locator("[id^=step-] summary").first).to_be_visible(timeout=10_000)
    shots(page, "22-plan-approved")

    open_tab(page, "Execution")
    expect(page.locator(f"label[for=commit-{second}]")).to_be_visible(timeout=10_000)
    page.wait_for_timeout(500)
    shots(page, "30-execution")
    # Another step comes into focus with a click on its row (or J / K and Enter); it stays.
    page.locator("#exec-row-parse-due button").click()
    page.locator(f"label[for=commit-{first}]").click()
    expect(page.locator(f"#diff-{first} .d2h-file-wrapper")).to_be_visible(timeout=10_000)
    shots(page, "31-execution-diffs")

    page.get_by_role("button", name="Pause").click()
    expect(page.get_by_role("button", name="Resume")).to_be_visible()
    shots(page, "32-execution-paused")
    # A colleague paused it: the banner says who.
    as_colleague(tmp_path / "live.db", "UPDATE exec_sessions SET paused_by = ? WHERE session_id = ?", BOB, done)
    as_colleague(tmp_path / "live.db", "UPDATE sessions SET waiting_by = ? WHERE id = ?", BOB, done)
    page.reload()
    # (the header's badge says it too, at once; the banner arrives with the region)
    expect(page.locator("#region-execution").get_by_text("Paused by Bob Builder")).to_be_visible(timeout=10_000)
    shots(page, "36-execution-paused-by-colleague")
    page.get_by_role("button", name="Resume").click()

    # A colleague's comment carries their name instead of "You".
    as_colleague(
        tmp_path / "live.db",
        "UPDATE comments SET author_name = ? WHERE session_id = ? AND target LIKE 'plan:step:%'",
        BOB,
        done,
    )
    page.reload()
    open_tab(page, "Comments")
    expect(page.get_by_text("Bob Builder").filter(visible=True).first).to_be_visible(timeout=10_000)
    shots(page, "40-feedback")

    # Another repository's server runs on this machine: the app bar links to it.
    discovery.register(
        discovery.ServerInfo(
            url="http://127.0.0.1:8766",
            port=8766,
            pid=os.getppid(),
            token="other",
            root="/work/todo-mobile",
            started_at="2026-11-23T09:00:00",
        )
    )
    page.reload()
    page.locator("#servers summary").click()
    expect(page.locator("#servers").get_by_text("todo-mobile")).to_be_visible(timeout=10_000)
    shots(page, "41-servers")
    page.keyboard.press("Escape")
    discovery.unregister(os.getppid())

    api.post(f"/api/sessions/{done}/exec/finish", json={"force": True}).raise_for_status()
    open_tab(page, "Execution")
    expect(page.get_by_text("All done")).to_be_visible(timeout=10_000)
    page.wait_for_timeout(800)
    shots(page, "33-execution-done")

    # The agent is at work and the user has nothing to do: the plan is awaited, then the first step.
    awaited = api.post(
        "/api/sessions",
        json={"title": "Priorities", "repo_path": str(repo), "branch": "main", "skip_grill": True},
        headers=JSON,
    ).json()["id"]
    page.goto(f"{live_server}/ui/sessions/{awaited}")
    expect(page.get_by_text("The agent is writing the plan")).to_be_visible(timeout=10_000)
    shots(page, "24-plan-awaited")
    api.post(f"/api/sessions/{awaited}/plan", content=PLAN, headers=MD).raise_for_status()
    ui.post(f"/ui/sessions/{awaited}/plan/steps/parse-due/gate", data={"gate": "true"}).raise_for_status()
    ui.post(f"/ui/sessions/{awaited}/plan/approve", data={"revision": "1"}).raise_for_status()
    open_tab(page, "Execution")
    expect(page.get_by_text("Waiting for the agent to start this step")).to_be_visible(timeout=10_000)
    shots(page, "34-execution-starting")
    # The review gate of step 1: done, and the agent waits for the user's look at it.
    api.post(f"/api/sessions/{awaited}/exec/steps", json={"key": "parse-due", "status": "done"}).raise_for_status()
    expect(page.locator("#review-gate")).to_be_visible(timeout=10_000)
    shots(page, "35-execution-review")

    page.set_viewport_size({"width": 390, "height": 844})
    for name, sid, tab in (
        ("50-phone-grill", grilling, None),
        ("51-phone-plan", planning, "Plan"),
        ("52-phone-execution", done, "Execution"),
        ("53-phone-adr", done, "Decisions"),
    ):
        page.goto(f"{live_server}/ui/sessions/{sid}")
        if tab:
            open_tab(page, tab)
        page.wait_for_timeout(500)
        shots(page, name)

    assert errors == [], errors
