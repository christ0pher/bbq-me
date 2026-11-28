import asyncio
from pathlib import Path

import httpx

from tests.slices.plan.fixtures import PLAN

JSON = {"Accept": "application/json"}
MD = {"Content-Type": "text/markdown"}


async def session_in_plan_phase(api: httpx.AsyncClient, repo: Path) -> str:
    sid = (
        await api.post("/api/sessions", json={"title": "T", "repo_path": str(repo), "skip_grill": True}, headers=JSON)
    ).json()["id"]
    return sid


async def test_submit_show_reorder_approve(api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path):
    sid = await session_in_plan_phase(api, repo)
    submitted = await api.post(f"/api/sessions/{sid}/plan", content=PLAN, headers=MD)
    assert submitted.status_code == 201, submitted.text
    assert "bbq-me plan wait" in submitted.text

    region = await ui.get(f"/ui/sessions/{sid}/plan")
    assert region.status_code == 200, region.text
    assert "Extract token service" in region.text
    assert 'class="js-mermaid' in region.text and "s_db --&gt; s_token_service" in region.text
    assert 'class="js-diff not-prose' in region.text  # the ```diff example
    assert "src/auth/token.py" in region.text

    waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/plan/wait", params={"timeout": 10}))
    await asyncio.sleep(0.1)
    reordered = await ui.post(f"/ui/sessions/{sid}/plan/order", data={"order": ["token-service", "db", "api"]})
    assert "cannot be approved yet" in reordered.text and "Fix the order" in reordered.text
    reacted = await asyncio.wait_for(waiter, 10)
    assert "user reordered steps" in reacted.text and "bbq-me plan show" in reacted.text

    blocked = await ui.post(f"/ui/sessions/{sid}/plan/approve", data={"revision": 2})
    assert blocked.status_code == 409 and "fix the order first" in blocked.text

    await ui.post(f"/ui/sessions/{sid}/plan/order", data={"order": ["db", "token-service", "api"]})
    await ui.post(f"/ui/sessions/{sid}/plan/steps/api/skip", data={"skipped": "true"})
    diff = await api.get(f"/api/sessions/{sid}/plan/diff")
    assert "- skipped `api` (do not implement)" in diff.text

    waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/plan/wait", params={"timeout": 10}))
    await asyncio.sleep(0.1)
    approved = await ui.post(f"/ui/sessions/{sid}/plan/approve", data={"revision": 2})
    assert approved.status_code == 200 and "Revision 2 approved" in approved.text
    result = await asyncio.wait_for(waiter, 10)
    assert "The user approved plan revision 2." in result.text
    assert "do not implement): `api`" in result.text

    session = (await api.get(f"/api/sessions/{sid}", headers=JSON)).json()
    assert session["phase"] == "execute"
    shown = await api.get(f"/api/sessions/{sid}/plan")
    assert "<!-- skipped by the user: do not implement -->" in shown.text
    frozen = await api.post(f"/api/sessions/{sid}/plan", content=PLAN, headers=MD)
    assert frozen.status_code == 409


async def test_plan_comments_are_counted_per_step(api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path):
    sid = await session_in_plan_phase(api, repo)
    await api.post(f"/api/sessions/{sid}/plan", content=PLAN, headers=MD)
    waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/plan/wait", params={"timeout": 10}))
    await asyncio.sleep(0.1)
    await ui.post(
        f"/ui/sessions/{sid}/feedback", data={"target": "plan:step:db", "label": "1. Database schema", "body": "Index?"}
    )
    reacted = await asyncio.wait_for(waiter, 10)
    assert "bbq-me feedback" in reacted.text
    region = await ui.get(f"/ui/sessions/{sid}/plan")
    assert 'title="Open comments"' in region.text and "</svg>1</span>" in region.text


async def test_wait_times_out(api: httpx.AsyncClient, repo: Path):
    sid = await session_in_plan_phase(api, repo)
    await api.post(f"/api/sessions/{sid}/plan", content=PLAN, headers=MD)
    response = await api.get(f"/api/sessions/{sid}/plan/wait", params={"timeout": 0.2})
    assert response.status_code == 408


async def test_bad_plans_get_a_readable_422(api: httpx.AsyncClient, repo: Path):
    sid = await session_in_plan_phase(api, repo)
    response = await api.post(f"/api/sessions/{sid}/plan", content="## A {#a}\ndepends: b", headers=MD)
    assert response.status_code == 422
    assert response.text == "**Error:** step 'a' depends on unknown steps: b\n"


async def test_review_gates_are_set_in_the_plan_without_waking_the_agent(
    api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path
):
    sid = await session_in_plan_phase(api, repo)
    await api.post(f"/api/sessions/{sid}/plan", content=PLAN, headers=MD)
    waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/plan/wait", params={"timeout": 0.6}))
    await asyncio.sleep(0.1)
    gated = await ui.post(f"/ui/sessions/{sid}/plan/steps/db/gate", data={"gate": "true"})
    assert gated.status_code == 200 and 'data-gate="db"' in gated.text
    assert "The agent pauses here for your review" in gated.text and "Remove the review pause" in gated.text
    assert "It pauses for your review after step 1." in gated.text  # said again before approving
    assert (await waiter).status_code == 408  # a gate is the user's business: the agent is not asked to react

    shown = await api.get(f"/api/sessions/{sid}/plan")
    assert "<!-- revision 1 by agent" in shown.text and "gate: yes" in shown.text
    removed = await ui.post(f"/ui/sessions/{sid}/plan/steps/db/gate", data={"gate": "false"})
    assert 'data-gate="db"' not in removed.text
    unknown = await ui.post(f"/ui/sessions/{sid}/plan/steps/nope/gate", data={"gate": "true"})
    assert unknown.status_code == 409

    await ui.post(f"/ui/sessions/{sid}/plan/gates", data={"key": ["db", "api"]})
    waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/plan/wait", params={"timeout": 10}))
    await asyncio.sleep(0.1)
    await ui.post(f"/ui/sessions/{sid}/plan/approve", data={"revision": 1})
    approved = await asyncio.wait_for(waiter, 10)
    assert "Review gates: the execution pauses after `db`, `api`" in approved.text
    frozen = await ui.post(f"/ui/sessions/{sid}/plan/steps/db/gate", data={"gate": "false"})
    assert frozen.status_code == 409


COMPLEX_PLAN = """\
# Plan: Big change

## Rewrite the storage {#storage}
risk: high
lines: 600
files: a/one.py (modify), b/two.py (delete), c/three.py (new), d/four.py (modify), e/five.py (modify)

Everything at once.

## Tidy up {#tidy}
depends: storage

Small.
"""


async def test_complex_steps_are_flagged_to_the_agent_and_the_user(
    api: httpx.AsyncClient, ui: httpx.AsyncClient, repo: Path
):
    sid = await session_in_plan_phase(api, repo)
    calm = await api.post(f"/api/sessions/{sid}/plan", content=PLAN, headers=MD)
    assert "Complexity" not in calm.text
    assert 'id="plan-complexity"' not in (await ui.get(f"/ui/sessions/{sid}/plan")).text

    submitted = await api.post(f"/api/sessions/{sid}/plan", content=COMPLEX_PLAN, headers=MD)
    assert "- `storage` is complex: 5 files, about 600 changed lines, high risk" in submitted.text
    region = await ui.get(f"/ui/sessions/{sid}/plan")
    assert 'id="plan-complexity"' in region.text and "1 step needs a careful review:" in region.text
    assert "about 600 changed lines" in region.text and "deletes or renames 1 file" in region.text
    assert "Complex step" in region.text and "Pause for a review after step 1" in region.text

    gated = await ui.post(f"/ui/sessions/{sid}/plan/gates", data={"key": ["storage"]})
    assert 'data-gate="storage"' in gated.text and "you review it before the agent goes on" in gated.text
    assert f'hx-post="/ui/sessions/{sid}/plan/gates"' not in gated.text  # nothing left to gate
