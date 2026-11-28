"""Issue #5, ADR 0013: bbq-me knows whether a browser tab shows the session, and the agent hears
when none does: in replies that hand the turn to the user, and by a wait that ends when the tab closes."""

import asyncio
from pathlib import Path

import httpx

from tests.slices.plan.fixtures import PLAN

JSON = {"Accept": "application/json"}
MARKDOWN = {"Content-Type": "text/markdown"}
QUESTIONS = """\
# Storage
## Which database?
choices: SQLite | Postgres
"""
NOBODY = "**No browser tab shows this session right now**"


async def started(api: httpx.AsyncClient, repo: Path, **extra: object) -> str:
    body = {"title": "T", "repo_path": str(repo), "branch": "main", **extra}
    return (await api.post("/api/sessions", json=body, headers=JSON)).json()["id"]


async def test_replies_that_hand_over_say_when_nobody_looks(app, api: httpx.AsyncClient, repo: Path):
    sid = await started(api, repo)
    presence = app.state.platform.presence

    asked = await api.post(f"/api/sessions/{sid}/grill/rounds", content=QUESTIONS, headers=MARKDOWN)
    assert NOBODY in asked.text and f"http://test/ui/sessions/{sid}" in asked.text
    assert f"`bbq-me --session {sid} open`" in asked.text
    shown = await api.get(f"/api/sessions/{sid}")
    assert "- browser: **no tab shows this session**" in shown.text
    assert (await api.get(f"/api/sessions/{sid}", headers=JSON)).json()["watched"] is False

    with presence.stream(sid):  # the session's page is open in a tab
        asked = await api.post(f"/api/sessions/{sid}/grill/rounds", content=QUESTIONS, headers=MARKDOWN)
        assert asked.status_code == 201 and NOBODY not in asked.text
        assert "- browser: a tab shows this session" in (await api.get(f"/api/sessions/{sid}")).text
        assert (await api.get(f"/api/sessions/{sid}", headers=JSON)).json()["watched"] is True
        timeout = await api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 0.1})
        assert timeout.status_code == 408 and NOBODY not in timeout.text


async def test_a_wait_ends_when_the_tab_closes(app, api: httpx.AsyncClient, repo: Path):
    sid = await started(api, repo)
    presence = app.state.platform.presence
    presence.grace = 0.05
    await api.post(f"/api/sessions/{sid}/grill/rounds", content=QUESTIONS, headers=MARKDOWN)

    with presence.stream(sid):
        waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 10}))
        await asyncio.sleep(0.2)
        assert not waiter.done()  # the user has the page open: the agent waits
    closed = await asyncio.wait_for(waiter, 5)
    assert closed.status_code == 408  # like a timeout: exit code 3, run it again
    assert "**The user closed the browser tab of this session**" in closed.text
    assert f"http://test/ui/sessions/{sid}" in closed.text and "run the same wait again" in closed.text

    # Waiting again does not end at once: only a tab that goes away ends a wait.
    again = await api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 0.3})
    assert again.status_code == 408 and "No new answer yet" in again.text and NOBODY in again.text

    with presence.stream(sid):
        waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 10}, headers=JSON))
        await asyncio.sleep(0.1)
    data = (await asyncio.wait_for(waiter, 5)).json()
    assert data == {"status": "tab_closed", "url": f"http://test/ui/sessions/{sid}"}


async def test_a_hidden_tab_keeps_the_wait_and_the_page_says_when_it_leaves(
    app, api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path
):
    sid = await started(api, repo)
    presence = app.state.platform.presence
    presence.grace = 0.05
    page = await ui.get(f"/ui/sessions/{sid}")
    assert f'data-presence="/ui/presence?session={sid}"' in page.text and 'data-presence-every="60.0"' in page.text
    anonymous = httpx.AsyncClient(transport=ui._transport, base_url="http://test")
    said = {"session": sid, "tab": "tab-a", "state": "hidden"}
    assert (await anonymous.post("/ui/presence", params=said)).status_code == 401
    assert (await ui.post("/ui/presence", params={**said, "state": "asleep"})).status_code == 422

    await api.post(f"/api/sessions/{sid}/grill/rounds", content=QUESTIONS, headers=MARKDOWN)
    with presence.stream(sid):
        waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/grill/wait", params={"timeout": 10}))
        await asyncio.sleep(0.05)
        # Another tab comes to the front: the page says "hidden", then its stream ends.
        assert (await ui.post("/ui/presence", params=said)).status_code == 204
    await asyncio.sleep(0.3)  # much longer than the grace
    assert presence.watched(sid) and not waiter.done()  # in the background, not closed: the agent keeps waiting

    assert (await ui.post("/ui/presence", params={**said, "state": "left"})).status_code == 204  # now it is closed
    closed = await asyncio.wait_for(waiter, 5)
    assert closed.status_code == 408 and "closed the browser tab" in closed.text
    assert not presence.watched(sid)


async def test_a_review_gate_nobody_sees_is_said(app, api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path):
    sid = await started(api, repo, skip_grill=True)
    submitted = await api.post(f"/api/sessions/{sid}/plan", content=PLAN, headers=MARKDOWN)
    assert NOBODY in submitted.text
    await ui.post(f"/ui/sessions/{sid}/plan/steps/db/gate", data={"gate": "true"})
    await ui.post(f"/ui/sessions/{sid}/plan/approve", data={"revision": 1})

    running = await api.get(f"/api/sessions/{sid}/exec")
    assert NOBODY not in running.text  # the agent's turn: nobody has to look
    done = await api.post(f"/api/sessions/{sid}/exec/steps", json={"key": "db", "status": "done"})
    assert "**Paused for the user's review.**" in done.text and NOBODY in done.text
    with app.state.platform.presence.stream(sid):
        assert NOBODY not in (await api.get(f"/api/sessions/{sid}/exec")).text
