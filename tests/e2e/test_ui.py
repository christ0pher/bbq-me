"""Browser tests: the htmx UI against a real server (`uv run pytest -m e2e`).

Screenshots of every phase go to $BBQ_ME_SCREENSHOTS when it is set.
"""

import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import Page, expect

from tests.conftest import TOKEN
from tests.slices.execution.test_api import commit
from tests.slices.plan.fixtures import PLAN

pytestmark = pytest.mark.e2e

QUESTIONS = """\
# Storage
## Which database should store the plans?
choices: SQLite | Postgres
recommended: SQLite
why: One file, no setup.

## Anything else?
recommended: No
"""


def shot(page: Page, name: str) -> None:
    target = os.environ.get("BBQ_ME_SCREENSHOTS")
    if target:
        Path(target).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(target) / f"{name}.png"), full_page=True)


def drag(page: Page, source: str, target: str, below: bool) -> None:
    """Drag like a person: press, move in steps (SortableJS needs movement), release."""
    a = page.locator(source).bounding_box()
    b = page.locator(target).bounding_box()
    assert a and b
    page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
    page.mouse.down()
    y = b["y"] + (b["height"] - 8 if below else 8)
    page.mouse.move(b["x"] + b["width"] / 2, y, steps=20)
    page.mouse.up()


def drag_until(page: Page, source: str, target: str, below: bool, done) -> None:
    """Drag, and again if a live refresh swapped the list mid-gesture (up to 3 tries)."""
    for _ in range(3):
        page.locator(source).scroll_into_view_if_needed()
        drag(page, source, target, below)
        try:
            expect(done).to_be_visible(timeout=4_000)
            return
        except AssertionError:
            continue
    expect(done).to_be_visible(timeout=1)


@pytest.fixture
def api(live_server: str):
    with httpx.Client(base_url=live_server, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=30) as client:
        yield client


def test_grill_plan_execute_in_the_browser(page: Page, live_server: str, api: httpx.Client, repo: Path):
    page.set_viewport_size({"width": 1400, "height": 1000})
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(f"{exc.name}: {exc.message} {exc.stack}"))
    page.on("console", lambda msg: errors.append(f"console {msg.text}") if msg.type == "error" else None)

    sid = api.post(
        "/api/sessions",
        json={"title": "Auth rework", "repo_path": str(repo), "branch": "main"},
        headers={"Accept": "application/json"},
    ).json()["id"]
    page.goto(f"{live_server}/login?token={TOKEN}&next=/ui/sessions/{sid}")
    expect(page.get_by_text("The agent is preparing its first question")).to_be_visible()

    # Grill: one question at a time; answers go to the agent one by one, follow-ups arrive live.
    api.post(f"/api/sessions/{sid}/grill/rounds", content=QUESTIONS, headers={"Content-Type": "text/markdown"})
    card = page.locator("[data-question] h2")  # the one question shown in full
    here = page.locator('[aria-current="true"]')  # its row in the list beside it: where you are
    expect(card).to_contain_text("Which database", timeout=10_000)
    expect(here).to_contain_text("Which database")
    shot(page, "1-grill")
    page.keyboard.press("2")  # picks the second choice
    expect(page.locator("input[value='Postgres']")).to_be_checked()
    page.keyboard.press("Enter")  # sends it; question 2 opens
    expect(card).to_contain_text("Anything else?")
    expect(here).to_contain_text("Anything else?")
    first = api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 5})
    assert "**Answer:** Postgres" in first.text

    followup = "## Which Postgres version?\nafter: 1\nchoices: 16 | 17\nrecommended: 17\n"
    api.post(f"/api/sessions/{sid}/grill/rounds", content=followup, headers={"Content-Type": "text/markdown"})
    # The user stays on question 2; the new question (1.1: numbers never shift) arrives right
    # below it in the list, marked new. The row after the current one is what opens after sending.
    rows = page.get_by_role("region", name="Open").locator("li button")
    expect(rows.nth(1)).to_contain_text("Which Postgres version?", timeout=10_000)
    expect(rows.nth(1)).to_contain_text("new")
    expect(rows.first).to_have_attribute("aria-current", "true")
    expect(card).to_contain_text("Anything else?")
    expect(page.locator("[data-question]")).to_have_count(1)  # one question in full, the rest are rows
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("0")  # question 2: let the agent decide
    expect(page.locator("[data-question] input[name=delegated]")).to_be_checked()
    page.keyboard.press("Enter")
    expect(card).to_contain_text("Which Postgres version?")  # now the follow-up
    expect(page.get_by_text("Follow-up to question 1")).to_be_visible()
    expect(rows).to_have_count(1)  # the last open question
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Enter")  # untouched: Enter takes the recommendation
    expect(page.get_by_text("Everything is answered.")).to_be_visible()
    # Answered questions moved down, the last one sent first; J then Enter reopens one to change it.
    answered = page.get_by_role("region", name="Answered").get_by_role("button")
    expect(answered.first).to_contain_text("Which Postgres version?")
    page.keyboard.press("j")
    page.keyboard.press("Enter")
    expect(page.get_by_role("button", name="Update answer")).to_be_visible()
    answers = api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 5})
    assert "**Answer:** 17 _(your recommendation)_" in answers.text and "State: 3 of 3 answered" in answers.text

    # While the agent works on the next part, that part says so, and it changes by itself.
    page.get_by_role("tab", name=re.compile("^Decisions")).click()
    expect(page.get_by_text("The agent is writing the decision record")).to_be_visible()
    page.get_by_role("tab", name=re.compile("^Plan")).click()
    expect(page.get_by_text("The plan follows once the BBQing is done.")).to_be_visible()
    (repo / "docs/adr").mkdir(parents=True)
    (repo / "docs/adr/0001-auth.md").write_text("# 0001: Auth rework\n\n## Decision\n\nSQLite.\n")
    api.post(f"/api/sessions/{sid}/grill/done", json={"adr_path": "docs/adr/0001-auth.md"})
    # The record waits for the user's review before the plan starts.
    expect(page.get_by_role("tab", name=re.compile("^Decisions.*waiting for you"))).to_be_visible(timeout=10_000)
    expect(page.get_by_text("The plan follows once the BBQing is done.")).to_be_visible()
    page.get_by_role("tab", name=re.compile("^BBQing")).click()
    # Every part ends the same way: "Next: <part>" (or the ] key) steps on.
    page.get_by_role("button", name=re.compile("^Next: Decisions")).click(timeout=10_000)
    expect(page.locator("article h1", has_text="0001: Auth rework")).to_be_visible(timeout=10_000)
    expect(page.get_by_role("tab", name=re.compile("^Decisions"))).to_have_attribute("aria-selected", "true")
    assert page.url.endswith("#adr")
    page.get_by_role("button", name="Approve, plan next").click()
    expect(page.get_by_role("button", name=re.compile("^Next: Plan"))).to_be_visible(timeout=10_000)
    page.get_by_role("tab", name=re.compile("^Plan")).click()
    expect(page.get_by_text("The agent is writing the plan")).to_be_visible(timeout=10_000)
    page.get_by_role("tab", name=re.compile("^Decisions")).click()

    # Plan: graph, tabs, reorder by drag and drop, approval.
    api.post(f"/api/sessions/{sid}/plan", content=PLAN, headers={"Content-Type": "text/markdown"})
    page.keyboard.press("]")
    expect(page.get_by_role("tab", name=re.compile("^Plan"))).to_have_attribute("aria-selected", "true")
    expect(page.locator("#step-s_token_service summary")).to_be_visible(timeout=10_000)
    # the same plan as a graph, one switch away (and back)
    page.get_by_role("button", name="Graph", exact=True).click()
    expect(page.locator("pre.js-mermaid svg")).to_be_visible(timeout=10_000)
    expect(page.locator("#step-s_token_service summary")).to_be_hidden()
    page.get_by_role("button", name="Steps", exact=True).click()
    # J / K walk the steps, O opens one
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("j")
    page.keyboard.press("o")
    first_step = page.locator("[data-list-keys] > li").first.locator("details")
    expect(first_step).to_have_js_property("open", True)
    page.keyboard.press("o")
    expect(first_step).to_have_js_property("open", False)
    # G on the step in focus: a review gate after it (and G again removes it)
    page.keyboard.press("g")
    expect(page.locator("[data-gate=db]")).to_be_visible(timeout=10_000)
    page.keyboard.press("g")
    expect(page.locator("[data-gate=db]")).to_have_count(0, timeout=10_000)
    page.keyboard.press("g")
    expect(page.locator("[data-gate=db]")).to_be_visible(timeout=10_000)
    page.locator("#step-s_token_service summary").click()
    page.locator("#step-s_token_service").get_by_role("tab", name="Example").click()
    expect(page.locator("#step-s_token_service .d2h-file-wrapper")).to_be_visible(timeout=10_000)
    shot(page, "2-plan")
    page.locator("#step-s_token_service summary").click()  # close it: all cards on screen

    drag_until(page, "#step-s_api .js-drag", "#step-s_db", False, page.get_by_text("cannot be approved yet"))
    approve = page.get_by_role("button", name="Approve", exact=True)
    expect(approve).to_be_disabled()
    shot(page, "3-plan-problem")
    drag_until(
        page,
        "#step-s_api .js-drag",
        "#step-s_token_service",
        True,
        approve.and_(page.locator(":enabled")),
    )
    approve.click()
    expect(page.get_by_text("The plan is frozen afterwards")).to_be_visible()  # says what approving means
    expect(page.get_by_text("It pauses for your review after step 1.")).to_be_visible()
    page.get_by_role("button", name="Approve and freeze").click()
    expect(page.get_by_text("Revision 2 approved")).to_be_visible()

    # Execution: approved and nothing started yet says so; a linked commit shows its diff live.
    page.get_by_role("button", name=re.compile("^Next: Execution")).click()
    expect(page.get_by_text("Waiting for the agent to start this step")).to_be_visible(timeout=10_000)
    # The planned file is being edited: the server sees it in the working tree, before any commit.
    planned_file = page.locator('[data-file="migrations/0002_tokens.sql"]')
    expect(planned_file).to_have_attribute("data-file-state", "planned")
    (repo / "migrations").mkdir()
    (repo / "migrations" / "0002_tokens.sql").write_text("CREATE TABLE tokens (id TEXT PRIMARY KEY);\n")
    expect(planned_file).to_have_attribute("data-file-state", "changing", timeout=15_000)
    expect(page.locator("#exec-progress")).to_contain_text("1 of 3 files")
    sha = commit(repo, "schema.sql", "CREATE TABLE tokens (id TEXT PRIMARY KEY);\n", "Add tokens table")
    api.post(f"/api/sessions/{sid}/exec/commits", json={"key": "db", "refs": [sha]})
    expect(page.get_by_text("The agent is working on this step")).to_be_visible(timeout=10_000)
    expect(page.locator(f"label[for=commit-{sha}]", has_text="Add tokens table")).to_be_visible(timeout=10_000)
    if not page.locator(f"#commit-{sha}").is_checked():  # the newest commit of a running step is open
        page.locator(f"label[for=commit-{sha}]").click()
    expect(page.locator(f"#diff-{sha} .d2h-file-wrapper")).to_be_visible(timeout=10_000)
    expect(page.locator('[data-file="schema.sql"]')).to_have_attribute("data-file-state", "unplanned")
    shot(page, "4-execution")

    # Comment on a diff line.
    # A new file is shown in one column; its line numbers take focus and Enter, like a button.
    page.locator(f"#diff-{sha} .d2h-code-linenumber", has_text="1").first.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#comment-dialog textarea")).to_be_visible()
    page.locator("#comment-dialog textarea").fill("Index the id?")
    page.get_by_role("button", name="Send to the agent").click()
    expect(page.get_by_text("Comment sent")).to_be_visible()
    expect(page.locator("#tab-feedback .phase-tab-count")).to_have_text("1", timeout=10_000)
    page.keyboard.press("Escape")
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("?")
    expect(page.get_by_role("heading", name="Keyboard")).to_be_visible()
    page.keyboard.press("Escape")
    feedback = api.get(f"/api/sessions/{sid}/feedback")
    assert "`schema.sql` line 1 (new)" in feedback.text and "> Index the id?" in feedback.text

    # The same changes with the whole window to themselves; line comments work there too.
    page.get_by_role("button", name="Larger view").click()
    wide = page.locator("#wide-dialog")
    expect(wide.locator(".d2h-file-wrapper")).to_be_visible(timeout=10_000)
    expect(wide.get_by_role("heading", name="Add tokens table")).to_be_visible()
    assert wide.locator(".modal-box").bounding_box()["width"] > 1300  # nearly the whole 1400px window
    # diff2html places line numbers absolutely: anchored inside what scrolls, they move with their lines.
    assert wide.locator(".d2h-code-linenumber").first.evaluate(
        "cell => cell.offsetParent.closest('[data-wide-commit]') !== null"
    )
    expect(wide.locator(".d2h-code-linenumber.has-comment")).to_have_count(1)  # the line commented above
    wide.locator(".d2h-code-linenumber", has_text="1").first.click()
    expect(page.locator("#comment-dialog textarea")).to_be_visible()  # on top of the wide dialog
    page.keyboard.press("Escape")
    expect(page.locator("#comment-dialog")).not_to_have_attribute("open", "")
    expect(wide).to_have_attribute("open", "")
    shot(page, "4b-execution-wide")
    wide.get_by_role("button", name="Close").first.click()
    expect(wide).not_to_have_attribute("open", "")

    # The review gate set in the plan: step 1 done, the agent waits until the user has looked.
    api.post(f"/api/sessions/{sid}/exec/steps", json={"key": "db", "status": "done"})
    expect(page.get_by_text("Your review of step 1")).to_be_visible(timeout=10_000)
    expect(page).to_have_title(re.compile("Your review"))
    expect(page.locator("#exec-review #exec-row-db")).to_be_visible()  # its own section: In review
    assert api.get(f"/api/sessions/{sid}/exec/next").status_code == 409
    page.get_by_role("button", name="Reviewed, go on").click()
    expect(page.get_by_text("Waiting for the agent to start this step")).to_be_visible(timeout=10_000)
    expect(page.locator("#exec-step-token-service")).to_be_visible()  # the view followed the agent
    assert api.get(f"/api/sessions/{sid}/exec/next").status_code == 200

    # Pause: the agent takes no new step until the user resumes.
    page.get_by_role("button", name="Pause").click()
    expect(page.get_by_role("button", name="Resume")).to_be_visible()
    assert api.get(f"/api/sessions/{sid}/exec/next").status_code == 409
    page.get_by_role("button", name="Resume").click()
    expect(page.get_by_role("button", name="Pause")).to_be_visible()

    # Done: a check, in the page and in the browser title.
    api.post(f"/api/sessions/{sid}/exec/finish", json={"force": True})
    expect(page.get_by_text("All done")).to_be_visible(timeout=10_000)
    expect(page).to_have_title(re.compile("^✓ "))

    assert errors == [], errors
    subprocess.run(["git", "status"], cwd=repo, check=True, capture_output=True)


def watched(api: httpx.Client, sid: str) -> bool:
    return api.get(f"/api/sessions/{sid}", headers={"Accept": "application/json"}).json()["watched"]


def set_hidden(page: Page, hidden: bool) -> None:
    """What the browser does when another tab comes to the front (headless pages are always visible)."""
    page.evaluate(
        """hidden => {
            Object.defineProperty(document, "hidden", {value: hidden, configurable: true});
            document.dispatchEvent(new Event("visibilitychange"));
        }""",
        hidden,
    )


def test_the_agent_hears_when_the_tab_closes(page: Page, live_server: str, api: httpx.Client, repo: Path):
    """Issue #5: a tab in the background is still there; a closed one ends the agent's wait."""
    sid = api.post(
        "/api/sessions",
        json={"title": "Auth rework", "repo_path": str(repo), "branch": "main"},
        headers={"Accept": "application/json"},
    ).json()["id"]
    asked = api.post(f"/api/sessions/{sid}/grill/rounds", content=QUESTIONS, headers={"Content-Type": "text/markdown"})
    assert "No browser tab shows this session right now" in asked.text
    assert not watched(api, sid)

    page.goto(f"{live_server}/login?token={TOKEN}&next=/ui/sessions/{sid}")
    expect(page.locator("[data-question] h2")).to_contain_text("Which database")
    deadline = time.monotonic() + 5
    while not watched(api, sid) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert watched(api, sid)

    with ThreadPoolExecutor(1) as pool:
        wait = pool.submit(api.get, f"/api/sessions/{sid}/grill/wait", params={"timeout": 30})
        time.sleep(0.5)
        set_hidden(page, True)  # the stream pauses; the page says it is still there
        time.sleep(2.5)  # longer than the server's grace
        assert watched(api, sid) and not wait.done()
        set_hidden(page, False)  # back in front: the stream is back, and live
        time.sleep(1.5)
        assert watched(api, sid) and not wait.done()

        page.goto(f"{live_server}/ui/sessions")  # the user leaves the session's page
        closed = wait.result(timeout=10)
    assert closed.status_code == 408 and "closed the browser tab of this session" in closed.text
    assert not watched(api, sid)
    assert "no tab shows this session" in api.get(f"/api/sessions/{sid}").text

    # Back on the page: it is live again (the answer reaches the agent).
    page.goto(f"{live_server}/ui/sessions/{sid}")
    expect(page.locator("[data-question] h2")).to_contain_text("Which database")
    deadline = time.monotonic() + 5
    while not watched(api, sid) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert watched(api, sid)
