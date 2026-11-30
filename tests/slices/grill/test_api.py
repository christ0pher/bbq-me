import asyncio
from pathlib import Path

import httpx

QUESTIONS = """\
## Which database?
choices: SQLite | Postgres
recommended: SQLite
why: simplest

### Context
A few rows per minute.

### Sources
- [SQLite: when to use](https://sqlite.org/whentouse.html)

## Anything else?
"""

JSON = {"Accept": "application/json"}


async def start_session(api: httpx.AsyncClient, repo: Path) -> str:
    response = await api.post("/api/sessions", json={"title": "T", "repo_path": str(repo)}, headers=JSON)
    return response.json()["id"]


async def test_answers_stream_to_the_agent_one_at_a_time(api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path):
    sid = await start_session(api, repo)
    asked = await api.post(
        f"/api/sessions/{sid}/grill/rounds", content=QUESTIONS, headers={"Content-Type": "text/markdown"}
    )
    assert asked.status_code == 201, asked.text
    assert "bbq-me grill wait" in asked.text and "2 of 2 open" in asked.text

    data = (await api.get(f"/api/sessions/{sid}/grill", headers=JSON)).json()
    first, second = (q["id"] for q in data["questions"])

    # The first question is the one shown in full; the list beside it marks it as the current one.
    region = await ui.get(f"/ui/sessions/{sid}/grill")
    assert f'id="q-{first}"' in region.text and region.text.count("data-question") == 1
    assert region.text.count('aria-current="true"') == 1
    assert "Background &amp; sources" in region.text and "1 source" in region.text
    assert 'href="https://sqlite.org/whentouse.html" target="_blank" rel="noopener noreferrer"' in region.text

    # A draft is not sent: the agent keeps waiting.
    waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 10}))
    await asyncio.sleep(0.1)
    draft = await ui.post(f"/ui/sessions/{sid}/grill/questions/{first}", data={"choice": "Postgres"})
    assert draft.status_code == 204
    await asyncio.sleep(0.2)
    assert not waiter.done()

    # Sending it hands it over at once, with its context; the next question opens.
    sent = await ui.post(f"/ui/sessions/{sid}/grill/questions/{first}/send", data={"choice": "Postgres"})
    assert sent.status_code == 200 and f'id="q-{second}"' in sent.text and "data-scroll-into-view" in sent.text
    answered = await asyncio.wait_for(waiter, 5)
    assert answered.status_code == 200
    assert "# 1 new answer" in answered.text and "Choices: SQLite (recommended) · Postgres" in answered.text
    assert "**Answer:** Postgres\n" in answered.text and "- 2. Anything else?" in answered.text

    # A follow-up after question 1 becomes question 1.1 while the user is still answering:
    # the user stays on question 2, and the new one comes right below it in the list, marked new.
    followup = "## Which Postgres version?\nafter: 1\nchoices: 16 | 17\nrecommended: 17\n"
    added = await api.post(
        f"/api/sessions/{sid}/grill/rounds", content=followup, headers={"Content-Type": "text/markdown"}
    )
    assert added.status_code == 201 and "now numbered 1.1" in added.text
    region = await ui.get(f"/ui/sessions/{sid}/grill", params={"focus": second})
    assert f'id="q-{second}"' in region.text
    listed = region.text.split('id="open-title"', 1)[1]
    assert listed.index('aria-current="true"') < listed.index("Which Postgres version?")  # current, then the new one
    assert ">new<" in listed.replace("</span>new", ">new<")
    assert listed.index("Which Postgres version?") < listed.index("Answered") < listed.index("Which database?")
    # clicking the row brings it into focus: the one question shown in full
    data = (await api.get(f"/api/sessions/{sid}/grill", headers=JSON)).json()
    follow = next(q["id"] for q in data["questions"] if q["number"] == "1.1")
    picked = await ui.get(f"/ui/sessions/{sid}/grill", params={"focus": follow, "scroll": "true"})
    assert f'id="q-{follow}"' in picked.text and "Follow-up to question 1" in picked.text
    assert picked.text.count("data-question") == 1 and "data-scroll-into-view" in picked.text

    await ui.post(f"/ui/sessions/{sid}/grill/accept")  # sends the follow-up's recommendation
    await ui.post(f"/ui/sessions/{sid}/grill/questions/{second}/send", data={"delegated": "true"})
    rest = await api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 5})
    assert "# 2 new answers" in rest.text and "_you decide_" in rest.text and "State: 3 of 3 answered" in rest.text
    idle = await api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 5})
    assert idle.status_code == 200 and idle.text.startswith("No new answers.")
    # everything answered, no ADR yet: the Decisions tab says the agent is at it
    waiting = await ui.get(f"/ui/sessions/{sid}/grill/adr")
    assert "The agent is writing the decision record" in waiting.text


async def test_wait_times_out_with_408(api: httpx.AsyncClient, repo: Path):
    sid = await start_session(api, repo)
    await api.post(f"/api/sessions/{sid}/grill/rounds", content=QUESTIONS, headers={"Content-Type": "text/markdown"})
    response = await api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 0.2})
    assert response.status_code == 408
    assert "No new answer yet (2 of 2 questions open)" in response.text


async def test_the_adr_lies_in_the_repository(api: httpx.AsyncClient, repo: Path, tmp_path: Path):
    """Its text is stored and shown, so a path must not reach other files of the machine."""
    sid = await start_session(api, repo)
    secret = tmp_path / "secret.txt"
    secret.write_text("not for the session\n")
    (repo / "docs").mkdir()
    (repo / "docs/link.md").symlink_to(secret)
    beside = tmp_path / "repository"  # its name starts like the repository's ("repo")
    beside.mkdir()
    (beside / "adr.md").write_text("# next door\n")
    for path in ("../secret.txt", str(secret), "docs/../../secret.txt", "docs/link.md", "../repository/adr.md"):
        refused = await api.post(f"/api/sessions/{sid}/grill/done", json={"adr_path": path})
        assert refused.status_code == 409 and "outside the repository" in refused.text, path

    (repo / "docs/adr.md").write_text("# 0001: Inside\n")
    for path in ("docs/adr.md", str(repo / "docs/adr.md")):
        again = await start_session(api, repo)
        assert (await api.post(f"/api/sessions/{again}/grill/done", json={"adr_path": path})).status_code == 200, path
    shown = await api.get(f"/api/sessions/{sid}/grill", headers=JSON)
    assert "not for the session" not in shown.text


async def test_done_needs_the_adr_file_and_the_users_review_opens_the_plan(api: httpx.AsyncClient, ui, repo: Path):
    sid = await start_session(api, repo)
    missing = await api.post(f"/api/sessions/{sid}/grill/done", json={"adr_path": "docs/adr/0001-x.md"})
    assert missing.status_code == 409 and "write the ADR first" in missing.text

    assert "The plan follows once the BBQing is done." in (await ui.get(f"/ui/sessions/{sid}/plan")).text

    (repo / "docs/adr").mkdir(parents=True)
    (repo / "docs/adr/0001-x.md").write_text("# 0001: Use SQLite\n\nBecause.\n")
    done = await api.post(f"/api/sessions/{sid}/grill/done", json={"adr_path": "docs/adr/0001-x.md"})
    assert done.status_code == 200 and "bbq-me grill wait" in done.text

    # The user reviews the record first: still the grill phase, waiting for the review.
    session = (await api.get(f"/api/sessions/{sid}", headers=JSON)).json()
    assert session["phase"] == "grill" and session["waiting_for"] == "adr"
    again = await api.post(f"/api/sessions/{sid}/grill/done", json={"adr_path": "docs/adr/0001-x.md"})
    assert again.status_code == 409 and "grill revise" in again.text
    region = await ui.get(f"/ui/sessions/{sid}/grill")
    assert 'data-open-tab="adr"' in region.text  # the way on: the decisions tab
    adr = await ui.get(f"/ui/sessions/{sid}/grill/adr")
    assert "<h1>0001: Use SQLite</h1>" in adr.text and "grill/adr/approve" in adr.text
    assert 'data-open-tab="plan"' not in adr.text
    still = await api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 0.2})
    assert still.status_code == 408 and "still reviewing" in still.text

    # A comment on the record ends the agent's wait.
    waiting = asyncio.create_task(api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 10}))
    await asyncio.sleep(0.3)
    await ui.post(f"/ui/sessions/{sid}/feedback", data={"target": "adr", "label": "0001-x.md", "body": "Why?"})
    commented = await waiting
    assert commented.status_code == 200 and "left 1 comment on the ADR" in commented.text
    assert "bbq-me grill revise" in commented.text

    # Approval ends the grill phase.
    waiting = asyncio.create_task(api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 10}))
    await asyncio.sleep(0.3)
    approved = await ui.post(f"/ui/sessions/{sid}/grill/adr/approve")
    assert approved.status_code == 200 and 'data-open-tab="plan"' in approved.text
    answer = await waiting
    assert answer.status_code == 200 and "approved the ADR" in answer.text and "bbq-me plan submit" in answer.text
    session = (await api.get(f"/api/sessions/{sid}", headers=JSON)).json()
    assert session["phase"] == "plan" and session["waiting_for"] is None
    # no plan yet: the Plan tab says the agent is at it
    assert "The agent is writing the plan" in (await ui.get(f"/ui/sessions/{sid}/plan")).text
    assert (await ui.post(f"/ui/sessions/{sid}/grill/adr/approve")).status_code == 409

    late = await api.post(
        f"/api/sessions/{sid}/grill/rounds", content=QUESTIONS, headers={"Content-Type": "text/markdown"}
    )
    assert late.status_code == 409


async def test_invalid_questions_are_rejected_with_a_readable_message(api: httpx.AsyncClient, repo: Path):
    sid = await start_session(api, repo)
    response = await api.post(
        f"/api/sessions/{sid}/grill/rounds", content="## Pick\nchoices: a", headers={"Content-Type": "text/markdown"}
    )
    assert response.status_code == 422
    assert response.text == "**Error:** question 'Pick': give at least two choices\n"


async def test_line_comments_on_the_adr_reach_the_agent_which_rewrites_it(api: httpx.AsyncClient, ui, repo: Path):
    sid = (
        await api.post(
            "/api/sessions",
            json={"title": "T", "repo_path": str(repo), "branch": "main"},
            headers=JSON,
        )
    ).json()["id"]
    (repo / "docs/adr").mkdir(parents=True)
    adr = repo / "docs/adr/0001-x.md"
    adr.write_text("---\nstatus: accepted\n---\n# 0001: Use SQLite\n\n## Decision\n\n- SQLite.\n- No ORM.\n")
    await api.post(f"/api/sessions/{sid}/grill/done", json={"adr_path": "docs/adr/0001-x.md"})

    page = await ui.get(f"/ui/sessions/{sid}/grill/adr")
    assert 'id="adr-l8"' in page.text and "grill/adr/comment?line=8" in page.text  # one row per line
    assert "accepted" in page.text and "status: accepted" not in page.text  # front matter as pairs
    assert "Rewritten by the agent" not in page.text

    form = await ui.get(f"/ui/sessions/{sid}/grill/adr/comment", params={"line": 8}, follow_redirects=True)
    assert "adr:line:8:" in form.text and "- SQLite." in form.text
    target = form.text.split('name="target" value="')[1].split('"')[0]
    await ui.post(
        f"/ui/sessions/{sid}/feedback", data={"target": target, "label": "0001-x.md:8", "body": "Which version?"}
    )
    page = await ui.get(f"/ui/sessions/{sid}/grill/adr")
    assert f"target=adr:line:{target.removeprefix('adr:line:')}" in page.text  # the thread beside its line
    assert (
        '<details class="doc-note" open data-keep-open>' in page.text
    )  # it folds away, and stays as the reader left it
    unread = await api.get(f"/api/sessions/{sid}/feedback")
    assert "the ADR, line 8" in unread.text and "bbq-me grill revise" in unread.text

    same = await api.post(f"/api/sessions/{sid}/grill/adr", json={})
    assert same.status_code == 409 and "has not changed" in same.text
    adr.write_text(adr.read_text().replace("- SQLite.", "- SQLite 3.45 or newer."))
    revised = await api.post(f"/api/sessions/{sid}/grill/adr", json={})
    assert revised.status_code == 201 and "revision 2" in revised.text
    page = await ui.get(f"/ui/sessions/{sid}/grill/adr")
    assert "Rewritten by the agent" in page.text and "1 changed line" in page.text
    assert page.text.count('class="doc-change"') == 1
    assert "quote=true" in page.text  # the line changed: the thread quotes the old text


async def test_the_adr_shows_what_the_agent_registered_not_the_file(api: httpx.AsyncClient, ui, repo: Path):
    sid = (await api.post("/api/sessions", json={"title": "T", "repo_path": str(repo)}, headers=JSON)).json()["id"]
    (repo / "docs/adr").mkdir(parents=True)
    adr = repo / "docs/adr/0001-x.md"
    adr.write_text("# 0001: Use SQLite\n\nBecause.\n")
    await api.post(f"/api/sessions/{sid}/grill/done", json={"adr_path": "docs/adr/0001-x.md"})

    adr.write_text("# 0001: Use Postgres\n\nChanged without telling.\n")
    page = await ui.get(f"/ui/sessions/{sid}/grill/adr")
    assert "Use SQLite" in page.text and "Use Postgres" not in page.text  # unreported edits do not show

    await api.post(f"/api/sessions/{sid}/grill/adr", json={})  # grill revise
    adr.unlink()  # a server without the repository still shows it
    page = await ui.get(f"/ui/sessions/{sid}/grill/adr")
    assert "Use Postgres" in page.text and "Rewritten by the agent" in page.text
