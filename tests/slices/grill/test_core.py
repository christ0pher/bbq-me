import time

import pytest

from bbq_me.kernel import Refused
from bbq_me.slices.grill import core
from bbq_me.slices.grill.core import Answer, AnswerInput, GrillSession

NOW = "2026-11-10T10:00:00.000+00:00"

ROUND = """\
# Storage
Some context for the user.

## Which database should store the plans?
choices: SQLite | Postgres | Both
recommended: SQLite
why: One file, no setup.

SQLite is the **default**.

```md
## not a question inside a fence
```

## Which platforms?
choices: macOS | Linux | Windows
multi: true
recommended: macOS | Linux

## Anything else?
recommended: Nothing for now
"""

GRILL = GrillSession(session_id="s_1", phase="grill", repo_path="/repo")


def test_a_long_run_of_spaces_does_not_slow_the_parser_down():
    # Patterns for whole lines took seconds for lines like these and minutes for longer ones,
    # and a server that parses answers nobody else.
    gap = " " * 3000
    started = time.perf_counter()
    with pytest.raises(ValueError, match="title"):  # too long a title, known at once
        core.parse_round(f"## Which a{gap}b\n")
    draft = core.parse_round(
        f"# Round a{gap}b\n\n## Which?{gap}##\nchoices:{gap}x | y\nwhy:{gap}z\n\n### Context{gap}#\nBecause.\n"
    )
    assert time.perf_counter() - started < 1
    question = draft.questions[0]
    assert (draft.title, question.title, question.choices) == (f"Round a{gap}b", "Which?", ("x", "y"))
    assert (question.why, question.context) == ("z", "Because.")


def test_parse_round_reads_title_intro_and_question_kinds():
    draft = core.parse_round(ROUND)
    assert draft.title == "Storage"
    assert draft.intro == "Some context for the user."
    db, platforms, other = draft.questions
    assert (db.kind, db.choices, db.recommended, db.why) == (
        "single",
        ("SQLite", "Postgres", "Both"),
        ("SQLite",),
        "One file, no setup.",
    )
    assert "## not a question inside a fence" in db.body
    assert "SQLite is the **default**." in db.body
    assert (platforms.kind, platforms.recommended) == ("multi", ("macOS", "Linux"))
    assert (other.kind, other.recommended) == ("text", ("Nothing for now",))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Just prose.", "no questions"),
        ("## Pick\nchoices: only one", "at least two choices"),
        ("## Pick\nchoices: a | b\nrecommended: c", "not one of the choices"),
        ("## Pick\nchoices: a | b\nrecommended: a | b", "recommend one choice"),
    ],
)
def test_parse_round_rejects_bad_rounds(text: str, message: str):
    with pytest.raises(ValueError, match=message):
        core.parse_round(text)


LATER = "2026-11-10T10:05:00.000+00:00"
LATEST = "2026-11-10T10:10:00.000+00:00"


def asked(existing=(), answers=None, text=ROUND, ids=("q_1", "q_2", "q_3"), after=None, rounds=(), now=NOW):
    draft = core.parse_round(text)
    return core.ask(GRILL, "s_1", list(rounds), list(existing), draft, list(ids), now, after, answers or {})


def sent(question_id, at=NOW, **kwargs) -> Answer:
    return Answer(question_id=question_id, answered_at=at, sent_at=at, **kwargs)


def test_ask_while_questions_are_open_appends_them():
    _, first, event = asked()
    assert [q.sort_key for q in first] == [1.0, 2.0, 3.0] and event.payload["open"] == 3
    _, more, event = asked(first, ids=("q_4", "q_5", "q_6"))
    assert [q.sort_key for q in more] == [4.0, 5.0, 6.0] and event.payload["open"] == 6


def test_follow_ups_go_right_after_their_question_and_keep_their_order():
    _, first, _ = asked()
    follow = "## Which SQLite file?\nafter: 1\n\n## WAL mode?\nafter: 1\n\n## Something new\n"
    _, more, _ = asked(first, ids=("f_1", "f_2", "f_3"), text=follow)
    order = [q.id for q in core.ordered([*first, *more])]
    assert order == ["q_1", "f_1", "f_2", "q_2", "q_3", "f_3"]
    assert more[0].follows == "q_1" and more[2].follows is None
    labels = core.numbers([*first, *more])
    # numbers never shift: follow-ups are numbered under the question they follow
    assert [labels[i] for i in order] == ["1", "1.1", "1.2", "2", "3", "4"]

    # a follow-up to a follow-up, and one more to question 1, land after 1's follow-ups
    deeper = "## Journal size?\nafter: 1.2\n\n## Backups?\nafter: 1\n"
    _, last, _ = asked([*first, *more], ids=("g_1", "g_2"), text=deeper)
    everything = [*first, *more, *last]
    labels = core.numbers(everything)
    assert [labels[q.id] for q in core.ordered(everything)] == ["1", "1.1", "1.2", "1.2.1", "1.3", "2", "3", "4"]


def test_new_questions_go_to_the_top_of_the_queue_and_never_take_the_focus():
    batch, first, _ = asked()
    answers = {"q_1": sent("q_1", choices=("SQLite",))}
    follow_ups = "## Which SQLite file?\nafter: 1\n\n## WAL mode?\nafter: 1\n"
    newer, more, _ = asked(first, ids=("f_1", "f_2"), text=follow_ups, rounds=[batch], now=LATER)
    everything = [*first, *more]

    # the newest batch first, each batch in the agent's order
    assert [q.id for q in core.queue(everything, answers)] == ["f_1", "f_2", "q_2", "q_3"]
    # they are new to the user until the user sends the next answer
    assert core.arrived_since_last_answer(everything, answers, [batch, newer]) == {"f_1", "f_2"}
    # the user stays on the question they are working on
    assert core.focus(everything, answers, "q_2").id == "q_2"

    # sending it: the head of the queue is next, and nothing is "new" any more
    answers["q_2"] = sent("q_2", at=LATEST, choices=("Linux",))
    assert core.focus(everything, answers, "after:q_2").id == "f_1"
    assert core.arrived_since_last_answer(everything, answers, [batch, newer]) == set()
    # answered questions: the most recently sent first
    assert [q.id for q in core.answered(everything, answers)] == ["q_2", "q_1"]
    # once the grilling is over they are a record: in the questions' order
    assert [q.id for q in core.answered(everything, answers, grilling=False)] == ["q_1", "q_2"]


def test_nothing_is_new_before_the_first_answer():
    batch, first, _ = asked()
    assert core.arrived_since_last_answer(first, {}, [batch]) == set()


def test_after_must_name_an_existing_question():
    _, first, _ = asked()
    with pytest.raises(Refused, match="no question 9"):
        asked(first, ids=("f",), text="## Late\nafter: 9\n")
    with pytest.raises(ValueError, match="question number"):
        core.parse_round("## Late\nafter: soon\n")


def test_ask_is_refused_outside_the_grill_phase():
    with pytest.raises(Refused, match="plan phase"):
        core.ask(
            GRILL.model_copy(update={"phase": "plan"}), "s_1", [], [], core.parse_round(ROUND), ["a", "b", "c"], NOW
        )


def test_answers_are_checked_against_the_choices():
    _, questions, _ = asked()
    with pytest.raises(Refused, match="not a choice"):
        core.draft_answer(GRILL, questions[0], AnswerInput(choices=("Oracle",)), NOW)
    with pytest.raises(Refused, match="one choice"):
        core.send(GRILL, questions[0], questions, {}, AnswerInput(choices=("SQLite", "Both")), NOW)
    draft = core.draft_answer(GRILL, questions[1], AnswerInput(choices=("Linux",), text=" note "), NOW)
    assert draft.text == "note" and not draft.sent


def test_sending_answers_one_by_one_counts_down_and_marks_changes():
    _, questions, _ = asked()
    answer, event = core.send(GRILL, questions[0], questions, {}, AnswerInput(choices=("Postgres",)), NOW)
    assert answer.sent and event.kind == "grill.answered"
    assert event.payload == {**event.payload, "number": "1", "open": 2, "changed": False}
    answers = {"q_1": answer}
    assert core.focus(questions, answers, "after:q_1").id == "q_2"
    changed, event = core.send(GRILL, questions[0], questions, answers, AnswerInput(choices=("SQLite",)), NOW)
    assert changed.changes == 1 and event.payload["changed"] is True
    with pytest.raises(Refused, match="pick a choice"):
        core.send(GRILL, questions[1], questions, answers, AnswerInput(), NOW)


def test_focus_stays_on_the_users_question_else_the_head_of_the_queue():
    _, questions, _ = asked()
    answers = {"q_1": sent("q_1", choices=("SQLite",))}
    assert core.focus(questions, answers, "q_3").id == "q_3"
    assert core.focus(questions, answers, None).id == "q_2"
    everything_answered = {q.id: sent(q.id, text="x") for q in questions}
    assert core.focus(questions, everything_answered, None) is None
    # after the grilling there is nothing to answer: the first question, to read
    assert core.focus(questions, everything_answered, None, grilling=False).id == "q_1"


def test_accepting_recommendations_covers_open_questions_with_one():
    _, questions, _ = asked()
    accepted = {q.id: given for q, given in core.accept_recommendations(questions, {})}
    assert accepted["q_1"].choices == ("SQLite",)
    assert accepted["q_3"].text == "Nothing for now"
    assert core.accept_recommendations(questions, {"q_1": sent("q_1", choices=("Both",))})[0][0].id == "q_2"


def test_new_answers_come_with_their_context_and_the_state():
    _, questions, _ = asked()
    answers = {
        "q_1": sent("q_1", choices=("SQLite",)),
        "q_2": sent("q_2", delegated=True, text="whatever is simpler", changes=1),
    }
    text = core.render_new_answers(list(answers.values()), questions, answers)
    assert text.startswith("# 2 new answers")
    assert "Choices: SQLite (recommended) · Postgres · Both" in text
    assert "**Answer:** SQLite _(your recommendation)_" in text
    assert "## 2. Which platforms? (changed by the user)" in text
    assert "**Answer:** _you decide_" in text and "**Note:** whatever is simpler" in text
    assert "## State: 2 of 3 answered" in text and "- 3. Anything else?" in text and "after: N" in text


ALICE = "Alice Example <alice@example.com>"
BOB = "Bob Builder <bob@example.com>"


def test_an_answer_and_its_event_carry_the_person_who_sent_it():
    _, questions, _ = asked()
    answer, event = core.send(GRILL, questions[0], questions, {}, AnswerInput(choices=("SQLite",)), NOW, BOB)
    assert answer.answered_by == BOB and event.actor == BOB
    assert core.approve_adr(GRILL.model_copy(update={"adr_path": "docs/adr/0001.md"}), "s_1", ALICE).actor == ALICE


def test_the_agent_is_told_who_answered_when_it_was_someone_else():
    _, questions, _ = asked()
    answers = {
        "q_1": sent("q_1", choices=("SQLite",)).model_copy(update={"answered_by": ALICE}),
        "q_2": sent("q_2", text="Linux", changes=1).model_copy(update={"answered_by": BOB}),
        "q_3": sent("q_3", text="x"),  # sent before names existed
    }
    text = core.render_new_answers(list(answers.values()), questions, answers, me=ALICE)
    assert "## 1. Which database should store the plans?\n" in text  # Alice is who the agent works for
    assert "## 2. Which platforms? (changed by Bob Builder)" in text
    assert "## 3. Anything else?\n" in text
    by_bob = core.render_new_answers([answers["q_1"]], questions, answers, me=BOB)
    assert "## 1. Which database should store the plans? (answered by Alice Example)" in by_bob


def test_complete_requires_every_question_answered_and_an_adr():
    _, questions, _ = asked()
    with pytest.raises(Refused, match="questions 1, 2, 3 are not answered"):
        core.complete(GRILL, "s_1", questions, {}, [], "docs/adr/0001.md", NOW)
    everything = {q.id: sent(q.id, text="x") for q in questions}
    done, event = core.complete(GRILL, "s_1", questions, everything, [], "docs/adr/0001.md", NOW)
    assert done.adr_path == "docs/adr/0001.md" and event.kind == "grill.completed"


def test_focus_after_a_sent_question_is_the_head_of_the_queue():
    _, questions, _ = asked()
    answers = {"q_2": sent("q_2", choices=("Linux",))}
    assert core.focus(questions, answers, "after:q_2").id == "q_1"
    # a live refresh racing the send (the answer is not stored yet) agrees: never the sent one
    assert core.focus(questions, {}, "after:q_1").id == "q_2"
    assert core.focus(questions, {q.id: sent(q.id, text="x") for q in questions}, "after:q_3") is None


def test_context_and_sources_are_folded_sections_of_a_question():
    draft = core.parse_round(
        "## Which database?\n"
        "choices: SQLite | Postgres\n\n"
        "Pick where plans live.\n\n"
        "### Context\n"
        "We write a few rows per minute.\n\n"
        "```md\n### not a section inside a fence\n```\n\n"
        "### Sources\n"
        "- [SQLite: when to use](https://sqlite.org/whentouse.html)\n"
        "- `src/bbq_me/platform/db/sqlite.py`\n"
    )
    q = draft.questions[0]
    assert q.body == "Pick where plans live."
    assert q.context.startswith("We write a few rows") and "### not a section inside a fence" in q.context
    assert q.sources.splitlines()[0] == "- [SQLite: when to use](https://sqlite.org/whentouse.html)"
    assert core.source_count(q.sources) == 2


# --- the ADR as a document (ADR 0009) ----------------------------------------------------

ADR_TEXT = "# 1. Title\n\n## Context\n\nTodos have no time.\n\n## Decision\n\n- Date only.\n- A `!` marker.\n"


def blocks(text: str) -> list[tuple[int, str]]:
    from bbq_me.platform.web import markdown_blocks

    return [(b.line, b.source) for b in markdown_blocks(text)]


def test_the_adr_splits_into_lines_to_comment_on():
    from bbq_me.platform.web import markdown_blocks

    found = markdown_blocks(ADR_TEXT)
    assert [(b.line, b.kind) for b in found] == [(1, "h1"), (3, "h2"), (5, "p"), (7, "h2"), (9, "li"), (10, "li")]
    assert found[1].title == "Context" and found[5].source == "- A `!` marker."
    assert "<code>!</code>" in found[5].html


def test_front_matter_is_shown_as_pairs_and_keeps_line_numbers():
    meta, body = core.front_matter("---\nstatus: accepted\ndate: 2026-11-10\n---\n# Title\n")
    assert meta == [("status", "accepted"), ("date", "2026-11-10")]
    assert body.splitlines()[4] == "# Title"  # still line 5
    assert core.front_matter("# No front matter\n") == ([], "# No front matter\n")


def test_a_line_comment_names_the_line_and_its_text():
    target, quote = core.comment_target(blocks(ADR_TEXT), 9)
    assert target == f"adr:line:9:{core.anchor('- Date only.')}" and quote == "- Date only."
    assert core.line_marker(target) == f"9:{core.anchor('- Date only.')}"
    assert core.line_marker("adr") is None
    with pytest.raises(Refused, match="no line 4"):
        core.comment_target(blocks(ADR_TEXT), 4)


def test_comments_follow_their_line_when_lines_above_move():
    marker = f"9:{core.anchor('- Date only.')}"
    assert core.place_comments(blocks(ADR_TEXT), [marker]) == {9: [(marker, False)]}
    moved = ADR_TEXT.replace("Todos have no time.", "Todos have no time.\n\nUsers want to see what is late.")
    assert core.place_comments(blocks(moved), [marker]) == {11: [(marker, False)]}
    # the agent rewrote the line itself: the comment stays at its old place, flagged
    rewritten = ADR_TEXT.replace("- Date only.", "- Date only, optional.")
    assert core.place_comments(blocks(rewritten), [marker]) == {9: [(marker, True)]}


def test_the_last_rewrite_marks_the_lines_it_changed():
    rewritten = ADR_TEXT.replace("- A `!` marker.", "- A `!` marker, overdue first.")
    earlier = [(ADR_TEXT, [s for _, s in blocks(ADR_TEXT)])]
    assert core.revised_lines(ADR_TEXT, blocks(ADR_TEXT), earlier) is None  # never rewritten
    assert core.revised_lines(rewritten, blocks(rewritten), earlier) == {10}
    # recorded with `revise`: still compared with the text before it
    both = [(rewritten, [s for _, s in blocks(rewritten)]), *earlier]
    assert core.revised_lines(rewritten, blocks(rewritten), both) == {10}


def test_revising_the_adr_records_a_new_revision():
    grill = core.GrillSession(session_id="s_1", phase="plan", repo_path="/r", adr_path="docs/adr/1.md")
    first = core.AdrRevision(session_id="s_1", revision=1, content=ADR_TEXT, created_at="t0")
    with pytest.raises(Refused, match="has not changed"):
        core.revise(grill, "s_1", [first], None, ADR_TEXT, "t1")
    revised, revision, event = core.revise(grill, "s_1", [first], None, ADR_TEXT + "\nMore.\n", "t1")
    assert revision.revision == 2 and event.kind == "grill.adr_revised" and revised.adr_path == "docs/adr/1.md"
    moved, _, _ = core.revise(grill, "s_1", [first], "docs/adr/2.md", ADR_TEXT, "t1")
    assert moved.adr_path == "docs/adr/2.md"
    with pytest.raises(Refused, match="no ADR"):
        core.revise(grill.model_copy(update={"adr_path": None}), "s_1", [], None, "x", "t1")
