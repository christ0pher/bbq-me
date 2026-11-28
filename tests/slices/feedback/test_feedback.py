import asyncio

import httpx
import pytest

from bbq_me.kernel import Refused
from bbq_me.slices.feedback import core
from bbq_me.slices.feedback.core import NewComment

NOW = "2026-11-10T10:00:00.000+00:00"


@pytest.mark.parametrize(
    "target",
    ["adr", "plan", "plan:step:token-service", "exec:commit:1a2b3c4d", "exec:line:1a2b3c4d:new:12:src/app.py"],
)
def test_known_targets(target: str):
    assert core.valid_target(target)


def test_unknown_targets_and_empty_comments_are_refused():
    with pytest.raises(Refused):
        core.add("s_1", "c_1", NewComment(target="nonsense", body="x"), NOW)
    with pytest.raises(Refused):
        core.add("s_1", "c_1", NewComment(target="plan", body="   "), NOW)


def test_unread_markdown_names_the_line():
    comment, _ = core.add(
        "s_1",
        "c_1",
        NewComment(target="exec:line:1a2b3c4d5e:new:12:src/app.py", body="Rename this", quote="+ x = 1"),
        NOW,
    )
    text = core.render_unread([comment])
    assert "## On `src/app.py` line 12 (new) in commit 1a2b3c4d5e [c_1]" in text
    assert "> Rename this" in text


ALICE = "Alice Example <alice@example.com>"
BOB = "Bob Builder <bob@example.com>"


def test_comments_name_the_person_when_it_is_someone_else():
    by_alice, event = core.add("s_1", "c_1", NewComment(target="plan", body="Split it"), NOW, ALICE)
    by_bob, _ = core.add("s_1", "c_2", NewComment(target="adr", body="Why Postgres?"), NOW, BOB)
    assert by_alice.author == "user" and by_alice.author_name == ALICE and event.actor == ALICE

    text = core.render_unread([by_alice, by_bob], me=ALICE)
    assert "## On the plan [c_1]" in text  # the person the agent works for
    assert "## On the ADR (adr) by Bob Builder [c_2]" in text

    answer, reply_event = core.reply(by_bob, "c_3", "Because of the shared database.", NOW)
    assert reply_event.actor == "agent"
    threads = core.render_all(core.threads([by_bob, answer]), me=BOB)
    assert "## On the ADR (adr) [c_2, open]" in threads and "**agent:** Because" in threads


async def test_comment_read_reply_resolve(api: httpx.AsyncClient, ui: httpx.AsyncClient):
    sid = (
        await api.post("/api/sessions", json={"title": "T", "repo_path": "/r"}, headers={"Accept": "application/json"})
    ).json()["id"]

    waiter = asyncio.create_task(api.get(f"/api/sessions/{sid}/feedback", params={"wait": True, "timeout": 10}))
    await asyncio.sleep(0.1)
    created = await ui.post(
        f"/ui/sessions/{sid}/feedback", data={"target": "plan:step:db", "label": "Database step", "body": "Use WAL"}
    )
    assert created.status_code == 200 and created.headers["HX-Trigger"] == "comment-saved"

    first = await asyncio.wait_for(waiter, 5)
    assert "step `db` (Database step)" in first.text and "> Use WAL" in first.text
    assert (await api.get(f"/api/sessions/{sid}/feedback")).text == "No new comments.\n"

    # the session counts open threads for the Comments tab
    session = (await api.get(f"/api/sessions/{sid}", headers={"Accept": "application/json"})).json()
    assert session["open_comments"] == 1
    assert 'data-counts="feedback:1"' in (await ui.get(f"/ui/sessions/{sid}/header")).text
    # in the Comments tab the label leads to the step
    listed = await ui.get(f"/ui/sessions/{sid}/feedback")
    assert 'data-goto-tab="plan"' in listed.text and "data-key=&#34;db&#34;" in listed.text

    comment_id = first.text.split("[", 1)[1].split("]", 1)[0]
    assert (
        await api.post(f"/api/sessions/{sid}/feedback/{comment_id}/reply", json={"body": "Done"})
    ).status_code == 201
    assert (await api.post(f"/api/sessions/{sid}/feedback/{comment_id}/resolve")).status_code == 200

    session = (await api.get(f"/api/sessions/{sid}", headers={"Accept": "application/json"})).json()
    assert session["open_comments"] == 0
    everything = await api.get(f"/api/sessions/{sid}/feedback/all")
    assert "resolved" in everything.text and "**agent:** Done" in everything.text
    thread = await ui.get(f"/ui/sessions/{sid}/feedback/thread", params={"target": "plan:step:db"})
    assert "Use WAL" in thread.text and "Done" in thread.text
