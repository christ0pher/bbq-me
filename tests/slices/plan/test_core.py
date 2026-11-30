import time

import pytest

from bbq_me.kernel import Refused
from bbq_me.slices.plan import core
from bbq_me.slices.plan.core import PlanSession, Revision
from tests.slices.plan.fixtures import PLAN

NOW = "2026-11-10T10:00:00.000+00:00"
SESSION = PlanSession(session_id="s_1", title="Session title", phase="plan", repo_path="/repo")


def first_revision() -> Revision:
    revision, _ = core.submit(SESSION, "s_1", None, core.parse_plan(PLAN), NOW)
    return revision


def test_parse_plan_reads_steps_metadata_sections_and_impacts():
    draft = core.parse_plan(PLAN)
    assert draft.title == "Auth rework"
    assert draft.overview == "We split token handling out of the session code."
    db, token, api = draft.steps
    assert (db.key, db.risk, db.effort, db.depends) == ("db", "low", "S", ())
    assert [(i.path, i.change) for i in db.impacts] == [("migrations/0002_tokens.sql", "new")]
    assert token.depends == ("db",) and token.summary == "TokenService issues and verifies tokens."
    assert [s.name for s in token.sections] == ["Details", "Changes", "Example"]
    assert [(i.path, i.change, i.description) for i in token.impacts] == [
        ("src/auth/token.py", "new", "TokenService"),
        ("src/auth/session.py", "modify", "use TokenService"),
    ]
    assert "```diff src/auth/session.py" in token.sections[2].body
    assert api.key == "api"


def test_a_long_run_of_spaces_does_not_slow_the_parser_down():
    # Patterns for whole lines took seconds for lines like these and minutes for longer ones,
    # and a server that parses answers nobody else.
    gap = " " * 3000
    started = time.perf_counter()
    with pytest.raises(ValueError, match="title"):  # too long a title, known at once
        core.parse_plan(f"## Step a{gap}b {{#one}}\n")
    plan = core.parse_plan(
        f"# Plan: a{gap}b\n\n## Step {{#one}}{gap}##\nrisk:{gap}low\nfiles: a.py{gap}`\n\n"
        f"### Changes{gap}#\n- `b.py`{gap}(new){gap}: added{gap}`\n- c{gap}`\n"
    )
    assert time.perf_counter() - started < 1
    step = plan.steps[0]
    assert (plan.title, step.key, step.title, step.risk) == (f"a{gap}b", "one", "Step", "low")
    assert [(i.path, i.change, i.description) for i in step.impacts] == [
        ("a.py", "modify", ""),
        ("b.py", "new", f"added{gap}`"),
        ("c", "modify", ""),
    ]


@pytest.mark.parametrize(
    ("item", "impact"),
    [
        ("- `src/a.py` (new): the model", ("src/a.py", "new", "the model")),
        ("* src/a.py", ("src/a.py", "modify", "")),
        ("+ src/a.py (delete)", ("src/a.py", "delete", "")),
        ("- `src/a.py`: see http://example.com (new)", ("src/a.py", "modify", "see http://example.com (new)")),
        ("- src/a.py (soon)", None),
        ("- a (new) and b", None),
        ("-src/a.py", None),
        ("src/a.py", None),
    ],
)
def test_an_item_of_the_changes_names_a_file_its_change_and_what_happens(
    item: str, impact: tuple[str, str, str] | None
):
    plan = core.parse_plan(f"## Step\n\n### Changes\n{item}\n")
    assert [(i.path, i.change, i.description) for i in plan.steps[0].impacts] == ([impact] if impact else [])


@pytest.mark.parametrize(
    ("heading", "title", "key"),
    [
        ("## The model {#model}", "The model", "model"),
        ("## The model {#model} ##", "The model", "model"),
        ("##   The model", "The model", "the-model"),
        ("## {#model} first", "{#model} first", "model-first"),
        ("## A {#b} {#c-1}", "A {#b}", "c-1"),
        ("## C# and F#", "C# and F", "c-and-f"),
    ],
)
def test_a_step_heading_gives_title_and_key(heading: str, title: str, key: str):
    step = core.parse_plan(f"{heading}\n").steps[0]
    assert (step.title, step.key) == (title, key)


def test_keys_default_to_slugs_of_the_title():
    draft = core.parse_plan("## Add the Tokens table!\n\n## Use it\ndepends: add-the-tokens-table\n")
    assert [s.key for s in draft.steps] == ["add-the-tokens-table", "use-it"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("No steps here", "no steps"),
        ("## A {#a}\ndepends: nope", "unknown steps: nope"),
        ("## A {#a}\ndepends: b\n\n## B {#b}\ndepends: a", "cycle: a -> b -> a"),
        ("## A {#a}\n\n## A again {#a}", "duplicate step keys: a"),
        ("## A {#a}\nrisk: extreme", "risk must be"),
    ],
)
def test_invalid_plans_are_rejected(text: str, message: str):
    with pytest.raises(ValueError, match=message):
        core.parse_plan(text)


def test_round_trip_through_markdown_keeps_the_plan():
    revision = first_revision()
    again = core.parse_plan(core.render_markdown(revision))
    assert again.steps == revision.steps


def test_plan_is_refused_while_grilling_and_after_approval():
    with pytest.raises(Refused, match="still grilling"):
        core.submit(SESSION.model_copy(update={"phase": "grill"}), "s_1", None, core.parse_plan(PLAN), NOW)
    with pytest.raises(Refused, match="frozen"):
        core.submit(SESSION.model_copy(update={"phase": "execute"}), "s_1", None, core.parse_plan(PLAN), NOW)


def test_reordering_against_dependencies_blocks_approval_until_fixed():
    revision = first_revision()
    moved, event = core.reorder(SESSION, revision, ["token-service", "db", "api"], NOW)
    assert moved.number == 2 and moved.source == "user" and event.payload["source"] == "user"
    assert [p.message() for p in core.problems(moved.steps)] == [
        "`token-service` comes before `db`, which it depends on"
    ]
    with pytest.raises(Refused, match="fix the order"):
        core.approve(SESSION, moved, 2, NOW)
    fixed, _ = core.reorder(SESSION, moved, ["db", "token-service", "api"], NOW)
    assert fixed.number == 2  # consecutive user edits extend the same revision
    approved, approval = core.approve(SESSION, fixed, 2, NOW)
    assert approved.approved_at == NOW
    assert [s["key"] for s in approval.payload["steps"]] == ["db", "token-service", "api"]


def test_skipping_a_dependency_of_a_kept_step_is_a_problem():
    revision = first_revision()
    skipped, _ = core.set_skipped(SESSION, revision, "token-service", True, NOW)
    assert [p.kind for p in core.problems(skipped.steps)] == ["skipped_dependency"]
    both, _ = core.set_skipped(SESSION, skipped, "api", True, NOW)
    assert core.problems(both.steps) == []
    assert both.note == "skipped `token-service`; skipped `api`"


def test_reorder_needs_every_key_and_ignores_no_ops():
    revision = first_revision()
    with pytest.raises(Refused, match="every step"):
        core.reorder(SESSION, revision, ["db", "api"], NOW)
    assert core.reorder(SESSION, revision, ["db", "token-service", "api"], NOW) is None


def test_only_the_latest_revision_can_be_approved():
    revision = first_revision()
    with pytest.raises(Refused, match="not the latest"):
        core.approve(SESSION, revision, 7, NOW)


def test_diff_names_moves_edits_additions_and_skips():
    old = first_revision()
    draft = core.parse_plan(PLAN.replace("Expose `/token`.", "Expose `/token` and `/refresh`.") + "\n## Docs {#docs}\n")
    new, event = core.submit(SESSION, "s_1", old, draft, NOW)
    changes = core.diff(old, new)
    assert changes.added == ("docs",)
    assert changes.edited == (("api", ("summary",)),)
    assert changes.moved == ()
    assert "1 added" in event.payload["summary"]
    reordered, _ = core.reorder(SESSION, new, ["db", "token-service", "docs", "api"], NOW)
    assert [m[0] for m in core.diff(new, reordered).moved] in (["docs"], ["api"])


def test_mermaid_marks_problem_edges_and_skipped_steps():
    revision = first_revision()
    moved, _ = core.reorder(SESSION, revision, ["token-service", "db", "api"], NOW)
    graph = core.mermaid(moved)
    assert 's_token_service["1. Extract token service"]' in graph
    assert "s_db --> s_token_service" in graph
    assert "linkStyle 0 stroke:#dc2626" in graph
    assert "class s_token_service problem" in graph
    assert "class s_db gate" not in graph  # no gate set


def test_files_overview_groups_steps_per_file():
    files = dict(core.files_overview(first_revision()))
    assert files["src/auth/token.py"] == [(2, "token-service", "new")]


def test_suggested_order_fixes_the_order_with_the_fewest_moves():
    revision = first_revision()
    assert core.suggested_order(revision.steps) is None  # already fine
    moved, _ = core.reorder(SESSION, revision, ["api", "token-service", "db"], NOW)
    assert core.suggested_order(moved.steps) == ["db", "token-service", "api"]
    only_db_late, _ = core.reorder(SESSION, revision, ["token-service", "db", "api"], NOW)
    assert core.suggested_order(only_db_late.steps) == ["db", "token-service", "api"]


# --- review gates (ADR 0008) --------------------------------------------------------------


def test_a_gate_is_set_in_place_and_does_not_wake_the_agent():
    revision = first_revision()
    gated, event = core.set_gates(SESSION, revision, ["db"], True)
    assert gated.number == revision.number and gated.source == "agent"  # no new revision
    assert [s.key for s in core.gates(gated.steps)] == ["db"]
    assert event.kind == "plan.gates_changed" and event.payload["gates"] == ["db"]
    assert core.set_gates(SESSION, gated, ["db"], True) is None  # already there
    removed, _ = core.set_gates(SESSION, gated, ["db"], False)
    assert core.gates(removed.steps) == []
    with pytest.raises(Refused, match="no step 'nope'"):
        core.set_gates(SESSION, revision, ["nope"], True)
    with pytest.raises(Refused, match="approved and frozen"):
        core.set_gates(SESSION.model_copy(update={"phase": "execute"}), revision, ["db"], True)


def test_the_agent_may_propose_gates_and_the_users_survive_a_new_revision():
    draft = core.parse_plan(PLAN.replace("risk: medium", "risk: medium\ngate: yes\nlines: 100-150"))
    assert [(s.key, s.gate, s.lines) for s in draft.steps][1] == ("token-service", True, 150)
    revision, _ = core.submit(SESSION, "s_1", None, draft, NOW)
    gated, _ = core.set_gates(SESSION, revision, ["db"], True)
    assert core.parse_plan(core.render_markdown(gated)).steps == gated.steps  # `gate: yes` round-trips
    again, _ = core.submit(SESSION, "s_1", gated, core.parse_plan(PLAN), NOW)  # the agent forgot both
    assert [s.key for s in core.gates(again.steps)] == ["db", "token-service"]
    with pytest.raises(ValueError, match="gate must be yes or no"):
        core.parse_plan("## A {#a}\ngate: maybe")
    with pytest.raises(ValueError, match="lines must be a number"):
        core.parse_plan("## A {#a}\nlines: many")


def test_approval_hands_the_gates_to_the_execution_but_not_those_of_skipped_steps():
    revision, _ = core.set_gates(SESSION, first_revision(), ["db", "api"], True)
    skipped, _ = core.set_skipped(SESSION, revision, "api", True, NOW)
    approved, event = core.approve(SESSION, skipped, skipped.number, NOW)
    assert [(s["key"], s["gate"]) for s in event.payload["steps"]] == [
        ("db", True),
        ("token-service", False),
        ("api", False),
    ]
    assert "class s_db gate" in core.mermaid(approved)
    said = core.render_wait("approved", [], approved)
    assert "Review gates: the execution pauses after `db`" in said and "bbq-me exec wait" in said


# --- complexity estimate (ADR 0008) -------------------------------------------------------


def big_step(key: str, files: int = 9, **meta: object) -> str:
    listed = ", ".join(f"src/{key}/{d}/f{n}.py (modify)" for n, d in zip(range(files), "abcdefghijkl", strict=False))
    lines = [f"## Step {key} {{#{key}}}", *(f"{k}: {v}" for k, v in meta.items()), f"files: {listed}", "", "Text."]
    return "\n".join(lines) + "\n\n"


def test_small_low_risk_steps_are_fine():
    estimate = core.plan_complexity(first_revision().steps)
    assert estimate.level == "ok" and estimate.flagged() == []
    assert estimate.steps["token-service"].signals[0].kind == "risk"  # medium risk alone is no warning


@pytest.mark.parametrize(
    ("meta", "files", "level", "kinds"),
    [
        ({"risk": "high"}, 1, "careful", ["risk"]),
        ({}, 8, "careful", ["files", "spread"]),  # 8 files (2) + spread over 8 directories (1)
        ({"lines": 250}, 2, "ok", ["lines"]),
        ({"lines": 450}, 2, "careful", ["lines"]),
        ({"lines": 450, "effort": "L"}, 9, "careful", ["files", "lines", "effort", "spread"]),  # size counts once
        ({"lines": 450, "risk": "high"}, 2, "heavy", ["lines", "risk"]),
        ({"risk": "medium", "effort": "L"}, 1, "careful", ["effort", "risk"]),
    ],
)
def test_step_complexity_adds_up_what_makes_a_review_hard(meta, files, level, kinds):
    step = core.parse_plan(big_step("a", files, **meta)).steps[0]
    estimate = core.step_complexity(step)
    assert (estimate.level, [s.kind for s in estimate.signals]) == (level, kinds)


def test_deletions_and_steps_others_build_on_count_and_skipped_steps_do_not():
    plan = "## Base {#base}\nrisk: medium\nfiles: a.py (delete), b.py (rename)\n\n" + "".join(
        f"## Use {n} {{#use-{n}}}\ndepends: base\n\n" for n in range(3)
    )
    steps = core.parse_plan(plan).steps
    estimate = core.plan_complexity(steps)
    base = estimate.steps["base"]
    assert base.level == "careful" and base.beyond_risk
    assert base.text() == "medium risk, deletes or renames 2 files, 3 later steps build on it"
    assert estimate.flagged() == ["base"] and estimate.level == "ok"  # one careful step: no plan warning
    skipped = tuple(s.model_copy(update={"skipped": True}) for s in steps)
    assert core.plan_complexity(skipped).flagged() == []


def test_a_plan_is_a_lot_when_it_is_long_wide_or_has_complex_steps():
    heavy_step = core.parse_plan(big_step("a", 9, lines=500, risk="high"))
    estimate = core.plan_complexity(heavy_step.steps)
    assert estimate.steps["a"].level == "heavy"
    assert (estimate.level, [s.kind for s in estimate.signals]) == ("careful", ["heavy_steps"])

    long_plan = core.parse_plan("".join(big_step(f"s{n}", 2, lines=130) for n in range(13)))
    estimate = core.plan_complexity(long_plan.steps)
    assert estimate.flagged() == []  # every step is fine on its own
    assert estimate.level == "careful"  # 13 steps (1) + 26 files / 1690 lines (2: size counts once)
    assert estimate.text() == "13 steps, 26 files, about 1690 changed lines"

    longer = core.parse_plan("".join(big_step(f"s{n}", 2, lines=130) for n in range(20)))
    assert core.plan_complexity(longer.steps).level == "heavy"  # 20 steps (2) + size (2)


def test_submitting_tells_the_agent_what_the_user_is_warned_about():
    quiet = core.render_submitted(first_revision(), None, "http://ui")
    assert "Complexity" not in quiet
    revision, _ = core.submit(
        SESSION, "s_1", None, core.parse_plan(big_step("a", 9, lines=500, risk="high") + "## B {#b}\n"), NOW
    )
    said = core.render_submitted(revision, None, "http://ui")
    assert "- `a` is complex: 9 files, about 500 changed lines, high risk, spread over 9 directories" in said
    assert "- the plan is to review carefully: 1 complex step" in said
    assert "Split complex steps" in said and "gate: yes" in said


ALICE = "Alice Example <alice@example.com>"
BOB = "Bob Builder <bob@example.com>"


def test_another_persons_edit_starts_a_new_user_revision():
    revision = first_revision()
    by_alice, event = core.reorder(SESSION, revision, ["db", "api", "token-service"], NOW, ALICE)
    assert (by_alice.number, by_alice.author, event.actor) == (2, ALICE, ALICE)
    again, _ = core.set_skipped(SESSION, by_alice, "api", True, NOW, ALICE)
    assert again.number == 2  # the same person's edits extend their revision
    by_bob, _ = core.set_skipped(SESSION, again, "token-service", True, NOW, BOB)
    assert (by_bob.number, by_bob.author, by_bob.note) == (3, BOB, "skipped `token-service`")


def test_the_approval_records_its_person_and_a_second_one_learns_by_whom():
    approved, event = core.approve(SESSION, first_revision(), 1, NOW, ALICE)
    assert approved.approved_by == ALICE and event.actor == ALICE
    with pytest.raises(Refused, match="already approved by Alice Example"):
        core.approve(SESSION, approved, 1, NOW, BOB)


def test_plan_wait_names_other_people():
    approved, _ = core.approve(SESSION, first_revision(), 1, NOW, BOB)
    assert core.render_wait("approved", [], approved, me=ALICE).startswith("Bob Builder approved plan revision 1.")
    assert core.render_wait("approved", [], approved, me=BOB).startswith("The user approved plan revision 1.")
    text = core.render_wait("changed", ["user skipped `api`", "user moved `db`"], None, ALICE, [BOB, ALICE])
    assert "- Bob Builder skipped `api`" in text and "- user moved `db`" in text
    assert "Read the comments" not in text
