"""Grilling: functional core. Pure functions, no IO (ADR 0002, ADR 0005).

A conversation, one question at a time. The agent sends questions in batches
(`ask`); each may carry its recommended answer and why. The user answers one
question at a time in the UI and sends each answer on its own; the agent gets
every answer with its context as soon as it is sent and may follow up while the
user keeps answering. A follow-up can be placed right after the question it
follows (`after: 3`). When the grilling is over the agent writes the ADR and
calls `done`; the user reviews the record (comments, the agent rewrites it) and
approves it (`approve_adr`), which ends the grill phase of the session.

Questions are ordered by `sort_key`. Numbers never shift: questions count 1, 2,
3, and a follow-up is numbered under the question it follows (3.1, 3.2, 3.1.1).

The user sees one question in full (`focus`) and the rest as two lists: the
open ones with the newest batch first (`queue`: what the agent just asked is
next) and the answered ones. A new question never takes the focus.

The ADR is read as a document of lines (ADR 0009): the user comments on a line,
the agent rewrites the file and says so (`revise`); the lines the last revision
changed are marked. A comment keeps its place by the text of its line (`anchor`),
so it stays with it when lines above move.
"""

import hashlib
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from bbq_me.kernel import Event, Refused, person_name

type Kind = Literal["text", "single", "multi"]

GRAMMAR = """\
# Questions (bbq-me grill ask)

One Markdown document per batch. Every `##` heading is a question; the lines
right below it may set options (`key: value`); everything after the first blank
line is shown with the question (Markdown). The user sees one question
at a time and sends each answer on its own; `bbq-me grill wait` returns as
soon as an answer arrives, so you can follow up while the user keeps going.

    # Optional title
    Optional introduction, shown with the first question of the batch.

    ## Which database should store the plans?
    choices: SQLite | Postgres | Both
    recommended: SQLite
    why: One file, no setup; Postgres can follow later.

    One or two sentences the user needs to answer (always shown).

    ### Context
    Background shown on demand under "Background & sources": what you found,
    trade-offs, a code excerpt or a small table.

    ### Sources
    - [SQLite: Appropriate uses](https://sqlite.org/whentouse.html)
    - `src/bbq_me/platform/db/sqlite.py`

    ## Does the plan history need to survive a reinstall?
    after: 2
    choices: Yes | No
    recommended: Yes

Options:
- `choices: a | b | c`   single choice (the user can still write their own answer)
- `multi: true`          several choices may be picked
- `recommended: ...`     your recommended answer (choice name(s), or free text)
- `why: ...`             one line explaining the recommendation
- `after: N`             a follow-up to question N (3, or 3.1 for a follow-up to a
                         follow-up): placed after N and its earlier follow-ups and
                         numbered under it (3.1, 3.2); without it, questions go last

Questions without `choices` are free-text questions. Text right under the
options is shown with the question; `### Context` and `### Sources` (a list of
links or file paths) are folded away until the user opens them.
"""


LABEL = r"^\d+(\.\d+)*$"  # question numbers: 3, and 3.1 for the first follow-up to 3


class Question(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    session_id: str
    round: int  # the batch it was asked in
    position: int  # its place within that batch
    sort_key: float  # order of all questions of the session
    follows: str | None = None  # id of the question it follows up
    title: str = Field(min_length=1, max_length=500)
    body: str = ""  # shown with the question
    context: str = ""  # background, shown on demand ("### Context")
    sources: str = ""  # Markdown list of links/files the agent used ("### Sources")
    kind: Kind = "text"
    choices: tuple[str, ...] = ()
    recommended: tuple[str, ...] = ()
    why: str | None = None


_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def source_count(sources: str) -> int:
    """How many entries a `### Sources` list has (for the "n sources" hint)."""
    return sum(1 for line in sources.splitlines() if _LIST_ITEM.match(line))


class Answer(BaseModel):
    model_config = ConfigDict(frozen=True)

    question_id: str
    choices: tuple[str, ...] = ()  # picked choices (single/multi)
    text: str = ""  # free text: the answer of a text question, or "other"/note for choice questions
    delegated: bool = False  # "let the agent decide"
    answered_at: str
    sent_at: str | None = None  # None: a draft the user has not sent yet
    read_at: str | None = None  # when `grill wait` handed it to the agent
    changes: int = 0  # how often the user changed it after sending
    answered_by: str | None = None  # the actor who sent it (ADR 0011); None before names existed

    @property
    def empty(self) -> bool:
        return not self.choices and not self.text.strip() and not self.delegated

    @property
    def sent(self) -> bool:
        return self.sent_at is not None


class Round(BaseModel):
    """A batch of questions the agent sent together (its title and intro)."""

    model_config = ConfigDict(frozen=True)

    session_id: str
    number: int
    title: str | None = None
    intro: str = ""
    created_at: str
    submitted_at: str | None = None  # legacy: rounds used to be submitted as a whole


class GrillSession(BaseModel):
    """This slice's projection of a session (from `session.*` events)."""

    model_config = ConfigDict(frozen=True)

    session_id: str
    phase: str
    repo_path: str
    adr_path: str | None = None
    completed_at: str | None = None


class QuestionDraft(BaseModel):
    """A parsed question before it gets its id and place."""

    model_config = ConfigDict(frozen=True)

    title: str = Field(min_length=1, max_length=500)
    body: str = ""  # shown with the question
    context: str = ""  # background, shown on demand ("### Context")
    sources: str = ""  # Markdown list of links/files the agent used ("### Sources")
    kind: Kind = "text"
    choices: tuple[str, ...] = ()
    recommended: tuple[str, ...] = ()
    why: str | None = None
    after: str | None = Field(default=None, pattern=LABEL)  # the number of the question it follows, e.g. 2 or 2.1

    @model_validator(mode="after")
    def _check(self) -> QuestionDraft:
        if self.kind != "text" and len(self.choices) < 2:
            raise ValueError(f"question {self.title!r}: give at least two choices")
        if self.kind == "single" and len(self.recommended) > 1:
            raise ValueError(f"question {self.title!r}: recommend one choice (or add `multi: true`)")
        if self.kind != "text":
            unknown = [r for r in self.recommended if r not in self.choices]
            if unknown:
                raise ValueError(f"question {self.title!r}: recommended {unknown} is not one of the choices")
        return self


class RoundDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str | None = None
    intro: str = ""
    questions: tuple[QuestionDraft, ...] = Field(min_length=1, max_length=30)


class AnswerInput(BaseModel):
    """What the user sends for one question."""

    model_config = ConfigDict(frozen=True)

    choices: tuple[str, ...] = ()
    text: str = ""
    delegated: bool = False


# --- parsing the agent's Markdown ------------------------------------------------

_OPTION = re.compile(r"(choices|options|recommended|why|multi|after)\s*:", re.IGNORECASE)
_FENCE = re.compile(r"^\s*(```|~~~)")
_SECTIONS = {
    "context": "context",
    "background": "context",
    "sources": "sources",
    "links": "sources",
    "references": "sources",
}


def _split(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split("|") if part.strip())


def _heading(line: str) -> tuple[int, str]:
    """`## Title ##` -> (2, "Title"); (0, "") for a line that is no heading of level 1 to 3.

    String methods on purpose: a pattern for the whole line tries every way to share out a
    run of spaces, and one line of a few thousand spaces then holds the server for minutes.
    """
    level = len(line) - len(line.lstrip("#"))
    if not 1 <= level <= 3 or not line[level : level + 1].isspace():
        return 0, ""
    return level, line[level:].strip().rstrip("#").rstrip()


def parse_round(markdown: str) -> RoundDraft:
    """Parse a batch of questions written in the grammar above. Raises ValueError with a readable message."""
    title: str | None = None
    intro: list[str] = []
    questions: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    in_options = False
    in_fence = False
    section = "body"

    for line in markdown.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
        level, text = (0, "") if in_fence else _heading(line)
        if level == 2:
            current = {"title": text, "body": [], "context": [], "sources": [], "options": {}}
            section = "body"
            questions.append(current)
            in_options = True
            continue
        if level == 1 and current is None and title is None:
            title = text
            continue
        if current is None:
            intro.append(line)
            continue
        stripped = line.strip()
        option = _OPTION.match(stripped) if in_options and not in_fence else None
        if option:
            current["options"][option.group(1).lower()] = stripped[option.end() :].strip()  # type: ignore[index]
            continue
        in_options = False
        if level == 3 and text.lower() in _SECTIONS:
            section = _SECTIONS[text.lower()]
            continue
        current[section].append(line)  # type: ignore[union-attr]

    if not questions:
        raise ValueError("no questions: every question starts with a `## ` heading")

    drafts = []
    for q in questions:
        options: dict[str, str] = q["options"]  # type: ignore[assignment]
        choices = _split(options.get("choices") or options.get("options") or "")
        multi = options.get("multi", "").lower() in ("true", "yes", "1")
        kind: Kind = ("multi" if multi else "single") if choices else "text"
        recommended_raw = options.get("recommended", "")
        recommended = _split(recommended_raw) if kind != "text" else ((recommended_raw,) if recommended_raw else ())
        after_raw = options.get("after", "").lstrip("#").strip()
        if after_raw and not re.match(LABEL, after_raw):
            raise ValueError(
                f"question {q['title']!r}: `after:` takes a question number, e.g. `after: 3` or `after: 3.1`"
            )
        drafts.append(
            QuestionDraft(
                title=str(q["title"]),
                body="\n".join(q["body"]).strip(),  # type: ignore[arg-type]
                context="\n".join(q["context"]).strip(),  # type: ignore[arg-type]
                sources="\n".join(q["sources"]).strip(),  # type: ignore[arg-type]
                kind=kind,
                choices=choices,
                recommended=recommended,
                why=options.get("why") or None,
                after=after_raw or None,
            )
        )
    return RoundDraft(title=title, intro="\n".join(intro).strip(), questions=tuple(drafts))


# --- the order of questions --------------------------------------------------------


def ordered(questions: list[Question]) -> list[Question]:
    return sorted(questions, key=lambda q: q.sort_key)


def numbers(questions: list[Question]) -> dict[str, str]:
    """Question id -> its number. Numbers never shift: questions count 1, 2, 3; a follow-up
    is numbered after the question it follows (3.1, 3.2, and 3.1.1 for a follow-up to 3.1)."""
    labels: dict[str, str] = {}
    children: dict[str, int] = {}
    top = 0
    for q in ordered(questions):
        if q.follows and q.follows in labels:
            children[q.follows] = children.get(q.follows, 0) + 1
            labels[q.id] = f"{labels[q.follows]}.{children[q.follows]}"
        else:
            top += 1
            labels[q.id] = str(top)
    return labels


def is_open(question: Question, answers: dict[str, Answer]) -> bool:
    answer = answers.get(question.id)
    return answer is None or not answer.sent


def open_questions(questions: list[Question], answers: dict[str, Answer]) -> list[Question]:
    return [q for q in ordered(questions) if is_open(q, answers)]


def queue(questions: list[Question], answers: dict[str, Answer]) -> list[Question]:
    """The open questions in the order the user gets them: the newest batch first (what the
    agent just asked is the next question), each batch in the agent's order."""
    return sorted(open_questions(questions, answers), key=lambda q: (-q.round, q.position))


def answered(questions: list[Question], answers: dict[str, Answer], grilling: bool = True) -> list[Question]:
    """Questions with a sent answer: while grilling the most recently sent first (what the user
    just did is on top); afterwards in the questions' order, as a record to read."""
    sent = [q for q in ordered(questions) if not is_open(q, answers)]
    if not grilling:
        return sent
    return sorted(sent, key=lambda q: answers[q.id].sent_at or "", reverse=True)


def arrived_since_last_answer(questions: list[Question], answers: dict[str, Answer], rounds: list[Round]) -> set[str]:
    """Ids of open questions the agent asked after the user last sent an answer: new to the user."""
    last = max((a.sent_at for a in answers.values() if a.sent_at), default=None)
    if last is None:
        return set()
    asked = {r.number: r.created_at for r in rounds}
    return {q.id for q in questions if is_open(q, answers) and asked.get(q.round, "") > last}


def focus(
    questions: list[Question], answers: dict[str, Answer], wanted: str | None, grilling: bool = True
) -> Question | None:
    """The one question shown in full: the one the user is on, else the head of the queue.

    `after:<id>` (the user just sent that question) means the head of the queue without it.
    A new question never takes the focus from the one the user is working on. Once the
    grilling is over there is nothing to answer: the first question, to read.
    """
    sent_id = wanted.removeprefix("after:") if wanted and wanted.startswith("after:") else None
    if wanted and sent_id is None:
        for q in questions:
            if q.id == wanted:
                return q
    waiting = [q for q in queue(questions, answers) if q.id != sent_id]
    if waiting:
        return waiting[0]
    first = ordered(questions)[:1]
    return first[0] if first and not grilling else None


def _place(existing: list[Question], anchors: list[int | None]) -> list[float]:
    """Sort keys for new questions: right after place `anchor` (1-based in the current order) and
    before the one after it (several new ones at the same place keep their order), or last."""
    keys = sorted(q.sort_key for q in existing)
    last = keys[-1] if keys else 0.0
    placed: list[float] = []
    chained: dict[int, float] = {}  # anchor place -> key of the last question put after it
    for anchor in anchors:
        if anchor is None or anchor >= len(keys):
            last = max([last, *placed]) + 1.0
            placed.append(last)
            continue
        low = chained.get(anchor, keys[anchor - 1])
        key = (low + keys[anchor]) / 2  # keys[anchor] is the question right after the anchor
        chained[anchor] = key
        placed.append(key)
    return placed


# --- decisions -------------------------------------------------------------------


def require_grill_phase(grill: GrillSession | None, session_id: str) -> GrillSession:
    if grill is None:
        raise Refused(f"no session {session_id}")
    if grill.phase != "grill":
        raise Refused(f"session {session_id} is in the {grill.phase} phase; the grilling is over")
    return grill


def ask(
    grill: GrillSession | None,
    session_id: str,
    rounds: list[Round],
    existing: list[Question],
    draft: RoundDraft,
    question_ids: list[str],
    now: str,
    after: str | None = None,
    answers: dict[str, Answer] | None = None,
) -> tuple[Round, list[Question], Event]:
    """A new batch of questions; follow-ups go right after the question they follow (and its
    earlier follow-ups)."""
    require_grill_phase(grill, session_id)
    labels = numbers(existing)
    place_of = {labels[q.id]: i for i, q in enumerate(ordered(existing), start=1)}
    known = ", ".join(labels[q.id] for q in ordered(existing)) or "none yet"

    def position(label: str | None, title: str | None = None) -> int | None:
        if label is None:
            return None
        if label not in place_of:
            where = f"question {title!r}: " if title else ""
            raise Refused(f"{where}there is no question {label} to follow up (questions: {known})")
        # after the question and every follow-up already placed under it
        under = [place for other, place in place_of.items() if other.startswith(label + ".")]
        return max([place_of[label], *under])

    default_after = position(after)
    resolved = [position(d.after, d.title) if d.after is not None else default_after for d in draft.questions]
    anchors = [d.after if d.after is not None else after for d in draft.questions]
    draft = draft.model_copy(update={"questions": tuple(d.model_copy(update={"after": None}) for d in draft.questions)})
    number = max((r.number for r in rounds), default=0) + 1
    round_ = Round(session_id=session_id, number=number, title=draft.title, intro=draft.intro, created_at=now)
    by_label = {labels[q.id]: q for q in existing}
    keys = _place(existing, resolved)
    questions = []
    for index, (question_id, q, key, anchor) in enumerate(
        zip(question_ids, draft.questions, keys, anchors, strict=True)
    ):
        data = q.model_dump(exclude={"after"})
        follows = by_label[anchor].id if anchor in by_label else None
        questions.append(
            Question(
                id=question_id,
                session_id=session_id,
                round=number,
                position=index + 1,
                sort_key=key,
                follows=follows,
                **data,
            )
        )
    all_questions = [*existing, *questions]
    open_count = len(open_questions(all_questions, answers or {}))
    event = Event(
        kind="grill.round_asked",
        session_id=session_id,
        payload={
            "round": number,
            "questions": len(questions),
            "open": open_count,
            "summary": f"{len(questions)} new question{'s' if len(questions) != 1 else ''}, {open_count} open",
        },
    )
    return round_, questions, event


def _checked(question: Question, given: AnswerInput) -> None:
    unknown = [c for c in given.choices if c not in question.choices]
    if unknown:
        raise Refused(f"{unknown} is not a choice of this question")
    if question.kind == "single" and len(given.choices) > 1:
        raise Refused("this question takes one choice")


def draft_answer(grill: GrillSession | None, question: Question, given: AnswerInput, now: str) -> Answer:
    """What the user picked or typed so far (saved so a live refresh never loses it; the agent does not see it)."""
    require_grill_phase(grill, question.session_id)
    _checked(question, given)
    return Answer(
        question_id=question.id,
        choices=given.choices,
        text=given.text.strip(),
        delegated=given.delegated,
        answered_at=now,
    )


def send(
    grill: GrillSession | None,
    question: Question,
    questions: list[Question],
    answers: dict[str, Answer],
    given: AnswerInput,
    now: str,
    actor: str | None = None,
) -> tuple[Answer, Event]:
    """A person sends the answer to one question; the agent gets it with its context."""
    require_grill_phase(grill, question.session_id)
    _checked(question, given)
    previous = answers.get(question.id)
    changed = previous is not None and previous.sent
    sent = Answer(
        question_id=question.id,
        choices=given.choices,
        text=given.text.strip(),
        delegated=given.delegated,
        answered_at=now,
        sent_at=now,
        changes=previous.changes + 1 if changed and previous else 0,
        answered_by=actor,
    )
    if sent.empty:
        raise Refused("pick a choice, write an answer, or let the agent decide")
    remaining = open_questions(questions, {**answers, question.id: sent})
    number = numbers(questions)[question.id]
    event = Event(
        kind="grill.answered",
        session_id=question.session_id,
        actor=actor,
        payload={
            "question_id": question.id,
            "number": number,
            "changed": changed,
            "open": len(remaining),
            "summary": f"{'changed answer' if changed else 'answer'} to question {number}, {len(remaining)} open",
        },
    )
    return sent, event


def accept_recommendations(questions: list[Question], answers: dict[str, Answer]) -> list[tuple[Question, AnswerInput]]:
    """The recommended answers for every open question that has one."""
    return [(q, recommendation(q)) for q in open_questions(questions, answers) if q.recommended]


def recommendation(question: Question) -> AnswerInput:
    if not question.recommended:
        raise Refused("this question has no recommendation")
    if question.kind == "text":
        return AnswerInput(text=question.recommended[0])
    return AnswerInput(choices=question.recommended)


def complete(
    grill: GrillSession | None,
    session_id: str,
    questions: list[Question],
    answers: dict[str, Answer],
    rounds: list[Round],
    adr_path: str,
    now: str,
) -> tuple[GrillSession, Event]:
    current = require_grill_phase(grill, session_id)
    if current.adr_path:
        raise Refused(
            f"the ADR `{current.adr_path}` is already registered and waits for the user's review; "
            "after a rewrite run `bbq-me grill revise`, then `bbq-me grill wait`"
        )
    remaining = open_questions(questions, answers)
    if remaining:
        listed = ", ".join(str(numbers(questions)[q.id]) for q in remaining)
        raise Refused(f"questions {listed} are not answered yet; wait for them first (`bbq-me grill wait`)")
    if not adr_path.strip():
        raise Refused("give the path of the ADR you wrote (`--adr docs/adr/0007-x.md`)")
    done = current.model_copy(update={"adr_path": adr_path.strip(), "completed_at": now})
    event = Event(
        kind="grill.completed",
        session_id=session_id,
        payload={"adr_path": done.adr_path, "rounds": len(rounds), "summary": f"grilling done, ADR {done.adr_path}"},
    )
    return done, event


# --- the ADR as a document -------------------------------------------------------------

_FRONT_MATTER = re.compile(r"\A---[ \t]*\n(.*?)\n(?:---|\.\.\.)[ \t]*(?:\n|\Z)", re.DOTALL)
QUOTE_LIMIT = 1200


class AdrRevision(BaseModel):
    """The ADR as it was when the agent registered (1) or revised it (2, 3, …)."""

    model_config = ConfigDict(frozen=True)

    session_id: str
    revision: int
    content: str
    created_at: str


def front_matter(text: str) -> tuple[list[tuple[str, str]], str]:
    """YAML front matter (MADR: status, date, …) as pairs, and the text with those lines blanked:
    it is not part of the prose, but every line below keeps its number."""
    match = _FRONT_MATTER.match(text)
    if match is None:
        return [], text
    pairs = []
    for line in match.group(1).splitlines():
        key, colon, value = line.partition(":")
        if colon and key.strip() and not key.startswith((" ", "\t", "#", "-")) and value.strip():
            pairs.append((key.strip(), value.strip().strip("\"'")))
    return pairs, "\n" * text[: match.end()].count("\n") + text[match.end() :]


def anchor(source: str) -> str:
    """What identifies a line of the ADR beyond its number: its text (whitespace aside)."""
    return hashlib.sha1(" ".join(source.split()).encode(), usedforsecurity=False).hexdigest()[:8]


def line_marker(target: str) -> str | None:
    """`<line>:<anchor>` for an `adr:line:<line>:<anchor>` comment target."""
    match = re.fullmatch(r"adr:line:(\d+:[0-9a-f]{8})", target)
    return match.group(1) if match else None


def comment_target(blocks: list[tuple[int, str]], line: int) -> tuple[str, str]:
    """(comment target, quoted text) for the block at `line`; blocks are (first line, source)."""
    for first, source in blocks:
        if first == line:
            quote = source if len(source) <= QUOTE_LIMIT else source[:QUOTE_LIMIT].rstrip() + " …"
            return f"adr:line:{line}:{anchor(source)}", quote
    raise Refused(f"no line {line} to comment on; the ADR has changed, reload it")


def place_comments(blocks: list[tuple[int, str]], markers: list[str]) -> dict[int, list[tuple[str, bool]]]:
    """Where each commented line is now: first line of the block -> [(marker, moved on)].

    A comment stays with the block that still has its text (the nearest one, if the text
    repeats). If the agent rewrote that text, it sits at its old line number, flagged: the
    reader then sees what the comment was about next to what is there now.
    """
    placed: dict[int, list[tuple[str, bool]]] = {}
    if not blocks:
        return placed
    anchors = [(first, anchor(source)) for first, source in blocks]
    for marker in sorted(markers, key=lambda m: int(m.split(":")[0])):
        line, wanted = int(marker.split(":")[0]), marker.split(":")[1]
        same = [first for first, found in anchors if found == wanted]
        if same:
            placed.setdefault(min(same, key=lambda first: abs(first - line)), []).append((marker, False))
            continue
        before = [first for first, _ in anchors if first <= line]
        placed.setdefault(before[-1] if before else anchors[0][0], []).append((marker, True))
    return placed


def revised_lines(text: str, blocks: list[tuple[int, str]], earlier: list[tuple[str, list[str]]]) -> set[int] | None:
    """First lines of the blocks the agent's last rewrite added or changed; None: never rewritten.

    `earlier` holds the recorded revisions, newest first, as (content, block sources). The
    comparison is with the newest one that differs from the text shown, so the marks stay
    until the next rewrite (also when the agent edited the file without saying so).
    """
    for content, sources in earlier:
        if content != text:
            known = {anchor(source) for source in sources}
            return {first for first, source in blocks if anchor(source) not in known}
    return None


def revise(
    grill: GrillSession | None,
    session_id: str,
    revisions: list[AdrRevision],
    adr_path: str | None,
    content: str,
    now: str,
) -> tuple[GrillSession, AdrRevision, Event]:
    """The agent rewrote the ADR (after the user's comments): record it, so the UI shows the new
    text and marks what changed. `adr_path` only when the file moved."""
    if grill is None:
        raise Refused(f"no session {session_id}")
    if grill.adr_path is None:
        raise Refused("no ADR is registered yet; end the grilling first (`bbq-me grill done --adr <path>`)")
    path = (adr_path or "").strip() or grill.adr_path
    latest = max(revisions, key=lambda r: r.revision, default=None)
    if latest is not None and latest.content == content and path == grill.adr_path:
        raise Refused(f"`{path}` has not changed since revision {latest.revision}; edit the file first")
    revision = AdrRevision(
        session_id=session_id, revision=(latest.revision if latest else 0) + 1, content=content, created_at=now
    )
    event = Event(
        kind="grill.adr_revised",
        session_id=session_id,
        payload={
            "adr_path": path,
            "revision": revision.revision,
            "summary": f"ADR revised (revision {revision.revision}, {path})",
        },
    )
    return grill.model_copy(update={"adr_path": path}), revision, event


def in_review(grill: GrillSession) -> bool:
    """The ADR is registered and the user has not approved it yet (the plan waits for that)."""
    return grill.phase == "grill" and grill.adr_path is not None


def approve_adr(grill: GrillSession | None, session_id: str, actor: str | None = None) -> Event:
    """The user read the decision record and lets the agent plan on it (ends the grill phase)."""
    current = require_grill_phase(grill, session_id)
    if current.adr_path is None:
        raise Refused("there is no decision record to approve yet")
    return Event(
        kind="grill.adr_approved",
        session_id=session_id,
        actor=actor,
        payload={"adr_path": current.adr_path, "summary": f"ADR {current.adr_path} approved"},
    )


def render_revised(grill: GrillSession, revision: AdrRevision) -> str:
    then = "then `bbq-me grill wait` for the user's review." if in_review(grill) else "then go on where you were."
    return (
        f"ADR `{grill.adr_path}` recorded as revision {revision.revision}; the user sees the new text with the "
        "changed lines marked.\n\n"
        f'Next: reply to each comment you acted on (`bbq-me feedback reply <id> "..."`), {then}\n'
    )


ADR_COMMENTED = (
    "Next: read them with `bbq-me feedback`, rewrite the file, run `bbq-me grill revise`, reply to each comment "
    '(`bbq-me feedback reply <id> "..."`), then `bbq-me grill wait` again.\n'
)


def render_review(outcome: Literal["approved", "commented", "timeout"], adr_path: str | None, comments: int) -> str:
    """What `grill wait` says while (or once) the user reviews the ADR."""
    if outcome == "approved":
        return (
            f"The user approved the ADR `{adr_path}`; the session is in the plan phase.\n\n"
            "Next: submit the plan with `bbq-me plan submit plan.md` (grammar: `bbq-me plan grammar`).\n"
        )
    if outcome == "commented":
        noun = "comment" if comments == 1 else "comments"
        return f"The user left {comments} {noun} on the ADR `{adr_path}`.\n\n" + ADR_COMMENTED
    return f"The user is still reviewing the ADR `{adr_path}`. Run `bbq-me grill wait` again to keep waiting.\n"


def project(grill: GrillSession | None, kind: str, payload: dict[str, object]) -> GrillSession | None:
    """Apply a `session.*` event to this slice's projection."""
    if kind == "session.started":
        return GrillSession(
            session_id=str(payload["id"]), phase=str(payload["phase"]), repo_path=str(payload["repo_path"])
        )
    if grill is None:
        return None
    if kind in ("session.updated", "session.phase_changed"):
        return grill.model_copy(update={"phase": str(payload["phase"]), "repo_path": str(payload["repo_path"])})
    return None


# --- Markdown for the agent ----------------------------------------------------------


def _answer_lines(question: Question, answer: Answer | None) -> list[str]:
    if answer is None or not answer.sent:
        return ["**Answer:** _(not answered yet)_"]
    if answer.delegated:
        lines = ["**Answer:** _you decide_"]
        if answer.text:
            lines.append(f"**Note:** {answer.text}")
        return lines
    if question.kind == "text":
        followed = " _(your recommendation)_" if question.recommended and answer.text == question.recommended[0] else ""
        return [f"**Answer:** {answer.text}{followed}"]
    picked = ", ".join(answer.choices) if answer.choices else "_(own answer, see note)_"
    followed = " _(your recommendation)_" if answer.choices and answer.choices == question.recommended else ""
    lines = [f"**Answer:** {picked}{followed}"]
    if answer.text:
        lines.append(f"**Note:** {answer.text}")
    return lines


def _context_lines(question: Question, number_of: dict[str, int]) -> list[str]:
    lines = []
    if question.follows and question.follows in number_of:
        lines.append(f"_Follow-up to question {number_of[question.follows]}._")
    if question.choices:
        marked = [f"{c} (recommended)" if c in question.recommended else c for c in question.choices]
        lines.append(f"Choices{' (several allowed)' if question.kind == 'multi' else ''}: {' · '.join(marked)}")
    elif question.recommended:
        lines.append(f"Your recommendation: {question.recommended[0]}")
    return lines


def _state_lines(questions: list[Question], answers: dict[str, Answer]) -> list[str]:
    number_of = numbers(questions)
    remaining = open_questions(questions, answers)
    answered = len(questions) - len(remaining)
    lines = [f"## State: {answered} of {len(questions)} answered"]
    if remaining:
        lines += ["", "Still open (the user is answering them one by one):"]
        lines += [f"- {number_of[q.id]}. {q.title}" for q in remaining]
        lines += [
            "",
            "Next: follow up whenever an answer opens a new branch: `bbq-me grill ask followup.md` "
            "(put `after: N` under a question to place it right after question N). "
            "Then `bbq-me grill wait` for the next answer.",
        ]
    else:
        lines += [
            "",
            "Next: ask follow-ups (`bbq-me grill ask followup.md`) if a decision is still open; "
            "otherwise write the ADR and run `bbq-me grill done --adr <path>`.",
        ]
    return lines


def _by(answer: Answer, me: str | None) -> str:
    """Who sent an answer, told to the agent when it was not the person it works for (ADR 0011)."""
    other = answer.answered_by is not None and answer.answered_by != me
    who = person_name(answer.answered_by) if other and answer.answered_by else None
    if answer.changes:
        return f" (changed by {who or 'the user'})"
    return f" (answered by {who})" if who else ""


def render_new_answers(
    new: list[Answer], questions: list[Question], answers: dict[str, Answer], me: str | None = None
) -> str:
    """The answers the agent has not seen yet, each with its question's context, then the state.

    `me` is the person the agent works for; answers by anyone else name their person."""
    number_of = numbers(questions)
    by_id = {q.id: q for q in questions}
    count = len(new)
    lines = [f"# {count} new answer{'s' if count != 1 else ''}", ""]
    for answer in sorted(new, key=lambda a: number_of[a.question_id]):
        q = by_id[answer.question_id]
        label = _by(answer, me)
        lines += [f"## {number_of[q.id]}. {q.title}{label}", *_context_lines(q, number_of)]
        lines += [*_answer_lines(q, answer), ""]
    return "\n".join(lines + _state_lines(questions, answers)).rstrip() + "\n"


def render_transcript(questions: list[Question], answers: dict[str, Answer]) -> str:
    """Every question with its answer so far, in order."""
    number_of = numbers(questions)
    lines = ["# All questions and answers", ""]
    for q in ordered(questions):
        lines += [f"## {number_of[q.id]}. {q.title}", *_context_lines(q, number_of)]
        lines += [*_answer_lines(q, answers.get(q.id)), ""]
    if not questions:
        lines.append("No questions yet. Ask some with `bbq-me grill ask questions.md`.")
    return "\n".join(lines).rstrip() + "\n"


def render_idle(questions: list[Question], answers: dict[str, Answer]) -> str:
    return "No new answers.\n\n" + "\n".join(_state_lines(questions, answers)) + "\n"


def render_asked(new: list[Question], questions: list[Question], answers: dict[str, Answer], ui_url: str) -> str:
    number_of = numbers(questions)
    listed = ", ".join(str(number_of[q.id]) for q in new)
    remaining = len(open_questions(questions, answers))
    return (
        f"Asked {len(new)} question{'s' if len(new) != 1 else ''} (now numbered {listed}; "
        f"{remaining} of {len(questions)} open). The user answers them one at a time at {ui_url}\n\n"
        "Next: `bbq-me grill wait` (returns as soon as an answer arrives; exit code 3 = none yet, "
        "run it again).\n"
    )


def render_status(grill: GrillSession, questions: list[Question], answers: dict[str, Answer]) -> str:
    lines = [f"# Grilling of {grill.session_id}", ""]
    if not questions:
        lines.append("No questions yet.")
    else:
        remaining = len(open_questions(questions, answers))
        lines.append(f"{len(questions) - remaining} of {len(questions)} questions answered, {remaining} open.")
    if grill.adr_path:
        review = " (waiting for the user's review; `bbq-me grill wait`)" if in_review(grill) else ""
        lines += ["", f"ADR: `{grill.adr_path}`{review}"]
    elif grill.phase == "grill":
        lines += ["", "When you know enough: write the ADR, then `bbq-me grill done --adr <path>`."]
    return "\n".join(lines) + "\n"


def render_completed(grill: GrillSession, adr_dir: str) -> str:
    return (
        f"Grilling complete; ADR `{grill.adr_path}` registered (ADR directory: `{adr_dir}`).\n\n"
        "The user reviews it in the UI first: they comment on single lines (or the whole record) and approve it "
        "when it says what they decided. The plan phase starts with their approval.\n\n"
        "Next: `bbq-me grill wait` (returns when the user comments on the ADR or approves it; exit code 3 = "
        "still reviewing, run it again). Meanwhile you may explore the code for the plan.\n"
    )
