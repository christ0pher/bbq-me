"""Planning: functional core. Pure functions, no IO (ADR 0002, ADR 0005).

The agent submits the plan as Markdown; every submission is a *revision*. The
user reorders steps and marks steps "skip" in the UI, which creates user
revisions. A revision may only be approved when its order respects every
dependency. Approval freezes the revision; `plan.approved` carries a snapshot
that the execution slice works from.

Two things help the user review (ADR 0008): a *review gate* on a step pauses the
execution after it, and `complexity` estimates from the plan alone how hard each
step and the whole plan will be to review.
"""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from bbq_me.kernel import Event, Refused, person_name

type Risk = Literal["low", "medium", "high"]
type Change = Literal["new", "modify", "delete", "rename"]
type Source = Literal["agent", "user"]

GRAMMAR = """\
# Plan format (bbq-me plan submit)

    # Plan: <title>

    Optional overview for the user (Markdown).

    ## <Step title> {#step-key}
    depends: other-key, another-key
    risk: low | medium | high
    effort: S | M | L
    lines: 120
    gate: yes
    files: src/a.py (new), src/b.py (modify)

    One short paragraph: what this step does and why (shown collapsed).

    ### Details
    Anything worth reading before approving (Markdown).

    ### Changes
    - `src/auth/token.py` (new): TokenService with issue/verify
    - `src/auth/session.py` (modify): use TokenService instead of jwt calls

    ### Example
    ```diff src/auth/session.py
    -    token = jwt.encode(claims, key)
    +    token = tokens.issue(claims)
    ```

Rules:
- Every `##` heading is a step, in execution order. `{#key}` gives it a stable
  key (letters, digits, `-`, `_`); without one the key is made from the title.
  Keep keys stable across revisions: comments and commits refer to them.
- `depends:` lists step keys that must come first (`-` or nothing for none).
- `lines:` is your rough estimate of the lines this step changes (added plus
  removed). With the files, risk and effort it feeds the complexity estimate:
  a step that will be hard to review is flagged to the user. Split such steps.
- `gate: yes` proposes a review gate: the execution pauses after this step
  until the user has looked at it. The user sets and removes gates in the UI;
  a gate stays on its step across revisions.
- Every `###` heading becomes a tab of the step. `Changes`/`Impact` list items
  (`path (new|modify|delete|rename): what`) become the step's expected impact.
- ```diff fences render as side-by-side diffs (the info string after `diff`
  names the file); other fences are highlighted code.
"""


class Impact(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: str = Field(min_length=1)
    change: Change = "modify"
    description: str = ""


class Section(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    body: str


class Step(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str = Field(pattern=r"^[A-Za-z0-9][\w-]{0,79}$")
    title: str = Field(min_length=1, max_length=300)
    summary: str = ""
    depends: tuple[str, ...] = ()
    risk: Risk | None = None
    effort: str | None = None
    lines: int | None = Field(default=None, ge=0)  # expected changed lines (the agent's estimate)
    impacts: tuple[Impact, ...] = ()
    sections: tuple[Section, ...] = ()
    skipped: bool = False
    gate: bool = False  # review gate: the execution pauses after this step


class PlanDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str | None = None
    overview: str = ""
    steps: tuple[Step, ...] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _check(self) -> PlanDraft:
        keys = [s.key for s in self.steps]
        duplicates = sorted({k for k in keys if keys.count(k) > 1})
        if duplicates:
            raise ValueError(f"duplicate step keys: {', '.join(duplicates)}")
        known = set(keys)
        for step in self.steps:
            unknown = [d for d in step.depends if d not in known]
            if unknown:
                raise ValueError(f"step {step.key!r} depends on unknown steps: {', '.join(unknown)}")
            if step.key in step.depends:
                raise ValueError(f"step {step.key!r} depends on itself")
        cycle = find_cycle(self.steps)
        if cycle:
            raise ValueError(f"dependency cycle: {' -> '.join(cycle)}")
        return self


class Revision(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_id: str
    number: int
    title: str
    overview: str = ""
    source: Source
    note: str = ""
    created_at: str
    approved_at: str | None = None
    steps: tuple[Step, ...]
    author: str | None = None  # the actor of a user revision (ADR 0011); None for agent revisions and before names
    approved_by: str | None = None


class PlanSession(BaseModel):
    """This slice's projection of a session (from `session.*` events)."""

    model_config = ConfigDict(frozen=True)

    session_id: str
    title: str
    phase: str
    repo_path: str


# --- parsing ---------------------------------------------------------------------

_KEY = re.compile(r"\{#([A-Za-z0-9][\w-]*)\}")
_META = re.compile(r"(depends|risk|effort|lines|gate|files)\s*:", re.IGNORECASE)
_FENCE = re.compile(r"^\s*(```|~~~)")
_BULLET = re.compile(r"[-*+]\s+")
CHANGES = ("new", "modify", "delete", "rename")
IMPACT_SECTIONS = ("changes", "impact", "impacts", "expected changes")

# Lines are taken apart with string methods, and a pattern only matches a fixed start: a
# pattern for a whole line tries every way to share out a run of spaces, and one line of a
# few thousand spaces then holds the server for minutes.


def _heading(line: str) -> tuple[int, str]:
    """`## Title ##` -> (2, "Title"); (0, "") for a line that is no heading of level 1 to 3."""
    level = len(line) - len(line.lstrip("#"))
    if not 1 <= level <= 3 or not line[level : level + 1].isspace():
        return 0, ""
    return level, line[level:].strip().rstrip("#").rstrip()


def _keyed(text: str) -> tuple[str, str | None]:
    """`Title {#key}` -> ("Title", "key"); the key closes the heading."""
    start = text.rfind("{#")
    match = _KEY.fullmatch(text, start) if start >= 0 else None
    return (text[:start].strip(), match.group(1)) if match else (text.strip(), None)


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug or "step")[:60]


def _file(text: str) -> tuple[str, str] | None:
    """`` `src/x.py` (new) `` -> ("src/x.py", "new"); the backticks and the change are optional."""
    text, change = text.strip(), "modify"
    opening = text.rfind("(")
    if opening >= 0:  # a path has no bracket: this one holds the change, at the end
        if not text.endswith(")") or text[opening + 1 : -1] not in CHANGES:
            return None
        text, change = text[:opening].rstrip(), text[opening + 1 : -1]
    path = text.removeprefix("`").removesuffix("`")
    if "`" in path or "(" in path or not path.strip():
        return None
    return path.strip(), change


def _impacts_from_files(value: str) -> list[Impact]:
    files = (_file(part) for part in value.split(","))
    return [Impact(path=file[0], change=file[1]) for file in files if file]  # type: ignore[arg-type]


def _impacts_from_list(body: str) -> list[Impact]:
    """`- path (change): what happens to it`, one file per list item."""
    impacts = []
    for line in (raw.strip() for raw in body.splitlines()):
        bullet = _BULLET.match(line)
        if bullet is None:
            continue
        item, _, description = line[bullet.end() :].partition(":")
        file = _file(item)
        if file:
            impacts.append(Impact(path=file[0], change=file[1], description=description.strip()))  # type: ignore[arg-type]
    return impacts


def _lines(key: object, value: str) -> int | None:
    """`lines: 120`, `~120`, `100-150` (the upper end counts)."""
    if not value.strip() or value.strip() in ("-", "?"):
        return None
    numbers = [int(n) for n in re.findall(r"\d+", value.replace(",", "").replace(".", ""))]
    if not numbers:
        raise ValueError(f"step {key!r}: lines must be a number (your estimate of the changed lines)")
    return max(numbers)


def _gate(key: object, value: str) -> bool:
    word = value.strip().lower()
    if word in ("yes", "true", "y", "review"):
        return True
    if word in ("", "-", "no", "false", "n", "none"):
        return False
    raise ValueError(f"step {key!r}: gate must be yes or no")


def parse_plan(markdown: str) -> PlanDraft:
    """Parse a plan in the grammar above. Raises ValueError with a readable message."""
    title: str | None = None
    overview: list[str] = []
    steps: list[dict[str, object]] = []
    step: dict[str, object] | None = None
    section: dict[str, object] | None = None
    in_meta = False
    in_fence = False

    for line in markdown.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
        level, text = (0, "") if in_fence else _heading(line)
        if level == 1 and step is None and title is None:
            title = re.sub(r"^plan:\s*", "", text, flags=re.IGNORECASE)
            continue
        if level == 2:
            step_title, key = _keyed(text)
            step = {
                "key": key or slugify(step_title),
                "title": step_title,
                "summary": [],
                "meta": {},
                "sections": [],
            }
            steps.append(step)
            section = None
            in_meta = True
            continue
        if step is None:
            overview.append(line)
            continue
        if level == 3:
            section = {"name": text, "body": []}
            step["sections"].append(section)  # type: ignore[union-attr]
            in_meta = False
            continue
        stripped = line.strip()
        meta = _META.match(stripped) if in_meta and not in_fence else None
        if meta:
            step["meta"][meta.group(1).lower()] = stripped[meta.end() :].strip()  # type: ignore[index]
            continue
        if in_meta and not line.strip():
            in_meta = False
            continue
        in_meta = False
        (section["body"] if section else step["summary"]).append(line)  # type: ignore[index, union-attr]

    if not steps:
        raise ValueError("no steps: every step starts with a `## ` heading")

    parsed = []
    for s in steps:
        meta: dict[str, str] = s["meta"]  # type: ignore[assignment]
        depends_raw = meta.get("depends", "")
        depends = tuple(
            d.strip().lstrip("#") for d in depends_raw.split(",") if d.strip() and d.strip() not in ("-", "—", "none")
        )
        risk = meta.get("risk", "").lower() or None
        if risk is not None and risk not in ("low", "medium", "high"):
            raise ValueError(f"step {s['key']!r}: risk must be low, medium or high")
        sections = [
            Section(name=str(sec["name"]), body="\n".join(sec["body"]).strip())  # type: ignore[arg-type]
            for sec in s["sections"]  # type: ignore[attr-defined]
        ]
        impacts = _impacts_from_files(meta.get("files", ""))
        for sec in sections:
            if sec.name.strip().lower() in IMPACT_SECTIONS:
                impacts += [i for i in _impacts_from_list(sec.body) if i.path not in {x.path for x in impacts}]
        parsed.append(
            Step(
                key=str(s["key"]),
                title=str(s["title"]),
                summary="\n".join(s["summary"]).strip(),  # type: ignore[arg-type]
                depends=depends,
                risk=risk,  # type: ignore[arg-type]
                effort=meta.get("effort") or None,
                lines=_lines(s["key"], meta.get("lines", "")),
                impacts=tuple(impacts),
                sections=tuple(sections),
                gate=_gate(s["key"], meta.get("gate", "")),
            )
        )
    return PlanDraft(title=title, overview="\n".join(overview).strip(), steps=tuple(parsed))


# --- dependency rules --------------------------------------------------------------


def find_cycle(steps: tuple[Step, ...] | list[Step]) -> list[str] | None:
    graph = {s.key: list(s.depends) for s in steps}
    state: dict[str, int] = {}  # 1 = visiting, 2 = done
    path: list[str] = []

    def visit(key: str) -> list[str] | None:
        state[key] = 1
        path.append(key)
        for dep in graph.get(key, []):
            if state.get(dep) == 1:
                return [*path[path.index(dep) :], dep]
            if state.get(dep) is None and dep in graph:
                found = visit(dep)
                if found:
                    return found
        path.pop()
        state[key] = 2
        return None

    for key in graph:
        if state.get(key) is None:
            found = visit(key)
            if found:
                return found
    return None


class Problem(BaseModel):
    model_config = ConfigDict(frozen=True)

    step: str
    depends_on: str
    kind: Literal["order", "skipped_dependency"]

    def message(self) -> str:
        if self.kind == "order":
            return f"`{self.step}` comes before `{self.depends_on}`, which it depends on"
        return f"`{self.step}` depends on `{self.depends_on}`, which is skipped"


def problems(steps: tuple[Step, ...]) -> list[Problem]:
    """Order problems block approval; a skipped dependency of a kept step does too."""
    position = {s.key: i for i, s in enumerate(steps)}
    skipped = {s.key for s in steps if s.skipped}
    found = []
    for i, step in enumerate(steps):
        if step.skipped:
            continue
        for dep in step.depends:
            if dep in skipped:
                found.append(Problem(step=step.key, depends_on=dep, kind="skipped_dependency"))
            elif position.get(dep, -1) > i:
                found.append(Problem(step=step.key, depends_on=dep, kind="order"))
    return found


def suggested_order(steps: tuple[Step, ...]) -> list[str] | None:
    """The closest order that satisfies every dependency, or None if the current one already does
    (or none exists). Stable: steps keep their current relative order wherever the graph allows,
    so fixing the order moves as few steps as possible."""
    keys = [s.key for s in steps]
    known = set(keys)
    depends = {s.key: [d for d in s.depends if d in known] for s in steps}
    placed: list[str] = []
    remaining = list(keys)
    while remaining:
        ready = next((k for k in remaining if all(d in placed for d in depends[k])), None)
        if ready is None:
            return None  # a cycle: no order fixes it
        placed.append(ready)
        remaining.remove(ready)
    return None if placed == keys else placed


# --- complexity ------------------------------------------------------------------------

type Level = Literal["ok", "careful", "heavy"]
type SignalKind = Literal[
    "files", "lines", "effort", "risk", "removes", "spread", "dependents", "steps", "heavy_steps", "careful_steps"
]

# (value from which a signal counts one point, value from which it counts two)
STEP_FILES = (5, 8)
STEP_LINES = (200, 400)  # reviews get worse quickly beyond a few hundred changed lines
STEP_SPREAD = 4  # directories
STEP_DEPENDENTS = 3
PLAN_STEPS = (12, 20)
PLAN_FILES = (15, 25)
PLAN_LINES = (800, 1500)
PLAN_CAREFUL_STEPS = 3
CAREFUL, HEAVY = 2, 4  # points from which a step or a plan is "review carefully" / "a lot to review"


class Signal(BaseModel):
    """One reason a step or a plan is harder to review, with the number behind it."""

    model_config = ConfigDict(frozen=True)

    kind: SignalKind
    value: int
    points: int

    def text(self) -> str:
        n = self.value
        return {
            "files": f"{n} files",
            "lines": f"about {n} changed lines",
            "effort": "large effort",
            "risk": "high risk" if n > 1 else "medium risk",
            "removes": f"deletes or renames {n} file{'s' if n != 1 else ''}",
            "spread": f"spread over {n} directories",
            "dependents": f"{n} later steps build on it",
            "steps": f"{n} steps",
            "heavy_steps": f"{n} complex step{'s' if n != 1 else ''}",
            "careful_steps": f"{n} steps to review carefully",
        }[self.kind]


class Complexity(BaseModel):
    model_config = ConfigDict(frozen=True)

    level: Level = "ok"
    signals: tuple[Signal, ...] = ()

    @property
    def beyond_risk(self) -> bool:
        """Flagged for more than the risk the agent declared (which the step shows anyway)."""
        return self.level != "ok" and any(s.kind != "risk" for s in self.signals)

    def text(self) -> str:
        return ", ".join(s.text() for s in self.signals)


class PlanComplexity(Complexity):
    steps: dict[str, Complexity] = Field(default_factory=dict)  # step key -> its estimate

    def flagged(self) -> list[str]:
        """Keys of the steps that are not plainly fine, in plan order."""
        return [key for key, c in self.steps.items() if c.level != "ok"]


def _points(value: int, thresholds: tuple[int, int]) -> int:
    return 2 if value >= thresholds[1] else 1 if value >= thresholds[0] else 0


def _level(signals: list[Signal], size: tuple[SignalKind, ...]) -> Level:
    """Signals about the same thing (size: files, lines, effort) count once, the strongest."""
    sized = max((s.points for s in signals if s.kind in size), default=0)
    points = sized + sum(s.points for s in signals if s.kind not in size)
    return "heavy" if points >= HEAVY else "careful" if points >= CAREFUL else "ok"


def step_complexity(step: Step, dependents_count: int = 0) -> Complexity:
    """How hard the step will be to review, from what the plan says about it."""
    if step.skipped:
        return Complexity()
    removes = sum(1 for i in step.impacts if i.change in ("delete", "rename"))
    directories = len({i.path.rpartition("/")[0] for i in step.impacts})
    effort = (step.effort or "").strip().upper()
    risk = {"medium": 1, "high": 2}.get(step.risk or "", 0)
    candidates = [
        Signal(kind="files", value=len(step.impacts), points=_points(len(step.impacts), STEP_FILES)),
        Signal(kind="lines", value=step.lines or 0, points=_points(step.lines or 0, STEP_LINES)),
        Signal(kind="effort", value=0, points={"L": 1, "XL": 2, "XXL": 2}.get(effort, 0)),
        Signal(kind="risk", value=risk, points=risk),
        Signal(kind="removes", value=removes, points=1 if removes else 0),
        Signal(kind="spread", value=directories, points=1 if directories >= STEP_SPREAD else 0),
        Signal(kind="dependents", value=dependents_count, points=1 if dependents_count >= STEP_DEPENDENTS else 0),
    ]
    signals = [s for s in candidates if s.points]
    return Complexity(level=_level(signals, ("files", "lines", "effort")), signals=tuple(signals))


def plan_complexity(steps: tuple[Step, ...]) -> PlanComplexity:
    """The estimate for every step and for the plan as one piece of work to review."""
    needed_by: dict[str, int] = {}
    for s in steps:
        if not s.skipped:
            for dep in s.depends:
                needed_by[dep] = needed_by.get(dep, 0) + 1
    per_step = {s.key: step_complexity(s, needed_by.get(s.key, 0)) for s in steps}
    kept = [s for s in steps if not s.skipped]
    files = len({i.path for s in kept for i in s.impacts})
    lines = sum(s.lines or 0 for s in kept)
    heavy = sum(1 for c in per_step.values() if c.level == "heavy")
    careful = sum(1 for c in per_step.values() if c.level == "careful")
    candidates = [
        Signal(kind="steps", value=len(kept), points=_points(len(kept), PLAN_STEPS)),
        Signal(kind="files", value=files, points=_points(files, PLAN_FILES)),
        Signal(kind="lines", value=lines, points=_points(lines, PLAN_LINES)),
        Signal(kind="heavy_steps", value=heavy, points=2 if heavy else 0),
        Signal(kind="careful_steps", value=careful, points=1 if careful >= PLAN_CAREFUL_STEPS else 0),
    ]
    signals = [s for s in candidates if s.points]
    return PlanComplexity(level=_level(signals, ("files", "lines")), signals=tuple(signals), steps=per_step)


# --- decisions ---------------------------------------------------------------------


def _require_plan_phase(plan: PlanSession | None, session_id: str) -> PlanSession:
    if plan is None:
        raise Refused(f"no session {session_id}")
    if plan.phase == "grill":
        raise Refused(
            f"session {session_id} is still grilling; finish with `bbq-me grill done --adr <path>`, "
            "then `bbq-me grill wait` until the user approved the ADR"
        )
    if plan.phase != "plan":
        raise Refused(f"session {session_id} is in the {plan.phase} phase; the plan is approved and frozen")
    return plan


def submit(
    plan: PlanSession | None, session_id: str, latest: Revision | None, draft: PlanDraft, now: str
) -> tuple[Revision, Event]:
    current = _require_plan_phase(plan, session_id)
    number = (latest.number if latest else 0) + 1
    # A review gate belongs to the user: it stays on its step when the agent revises the plan.
    gated = {s.key for s in latest.steps if s.gate} if latest else set()
    revision = Revision(
        session_id=session_id,
        number=number,
        title=draft.title or current.title,
        overview=draft.overview,
        source="agent",
        created_at=now,
        steps=tuple(s.model_copy(update={"gate": True}) if s.key in gated else s for s in draft.steps),
    )
    changes = diff(latest, revision) if latest else None
    return revision, Event(
        kind="plan.revised",
        session_id=session_id,
        payload={
            "revision": number,
            "source": "agent",
            "steps": len(draft.steps),
            "summary": f"revision {number}: {len(draft.steps)} steps"
            + (f" ({changes.summary()})" if changes and not changes.empty else ""),
        },
    )


def _user_revision(latest: Revision, steps: tuple[Step, ...], note: str, now: str, author: str | None) -> Revision:
    """A person's edits extend their own latest user revision; after the agent's or another
    person's revision they start a new one, so the history shows who changed what (ADR 0011)."""
    if latest.source == "user" and latest.author == author:
        notes = [n for n in (latest.note, note) if n]
        return latest.model_copy(update={"steps": steps, "note": "; ".join(notes), "created_at": now})
    return Revision(
        session_id=latest.session_id,
        number=latest.number + 1,
        title=latest.title,
        overview=latest.overview,
        source="user",
        note=note,
        created_at=now,
        steps=steps,
        author=author,
    )


def reorder(
    plan: PlanSession | None, latest: Revision | None, order: list[str], now: str, actor: str | None = None
) -> tuple[Revision, Event] | None:
    """The user dragged steps into `order` (all keys). None when nothing moved."""
    if latest is None:
        raise Refused("there is no plan yet")
    _require_plan_phase(plan, latest.session_id)
    by_key = {s.key: s for s in latest.steps}
    if sorted(order) != sorted(by_key):
        raise Refused("the new order must list every step exactly once; reload the page")
    if order == [s.key for s in latest.steps]:
        return None
    old_index = {s.key: i for i, s in enumerate(latest.steps)}
    moved = [k for i, k in enumerate(order) if old_index[k] != i]
    # The step the user dragged is the one whose neighbours changed most; name the first moved.
    note = f"moved `{moved[0]}`" if moved else "reordered"
    revision = _user_revision(latest, tuple(by_key[k] for k in order), note, now, actor)
    return revision, Event(
        kind="plan.revised",
        session_id=latest.session_id,
        actor=actor,
        payload={"revision": revision.number, "source": "user", "summary": f"user reordered steps ({note})"},
    )


def set_skipped(
    plan: PlanSession | None, latest: Revision | None, key: str, skipped: bool, now: str, actor: str | None = None
) -> tuple[Revision, Event]:
    if latest is None:
        raise Refused("there is no plan yet")
    _require_plan_phase(plan, latest.session_id)
    if key not in {s.key for s in latest.steps}:
        raise Refused(f"no step {key!r}")
    steps = tuple(s.model_copy(update={"skipped": skipped}) if s.key == key else s for s in latest.steps)
    note = f"{'skipped' if skipped else 'unskipped'} `{key}`"
    revision = _user_revision(latest, steps, note, now, actor)
    return revision, Event(
        kind="plan.revised",
        session_id=latest.session_id,
        actor=actor,
        payload={"revision": revision.number, "source": "user", "summary": f"user {note}"},
    )


def set_gates(
    plan: PlanSession | None, latest: Revision | None, keys: list[str], gate: bool, actor: str | None = None
) -> tuple[Revision, Event] | None:
    """The user sets or removes the review gate after the steps `keys`. None when nothing changes.

    A gate says how the user wants to follow the execution, not what gets built: the latest
    revision keeps its number, and the agent is not asked to react (`plan.gates_changed`).
    """
    if latest is None:
        raise Refused("there is no plan yet")
    _require_plan_phase(plan, latest.session_id)
    known = {s.key for s in latest.steps}
    unknown = [k for k in keys if k not in known]
    if unknown:
        raise Refused(f"no step {unknown[0]!r}")
    steps = tuple(s.model_copy(update={"gate": gate}) if s.key in keys else s for s in latest.steps)
    if steps == latest.steps:
        return None
    revision = latest.model_copy(update={"steps": steps})
    named = ", ".join(f"`{k}`" for k in keys)
    return revision, Event(
        kind="plan.gates_changed",
        session_id=latest.session_id,
        actor=actor,
        payload={
            "revision": revision.number,
            "gates": [s.key for s in steps if s.gate],
            "summary": f"user {'set a review gate after' if gate else 'removed the review gate after'} {named}",
        },
    )


def gates(steps: tuple[Step, ...]) -> list[Step]:
    """The steps the execution pauses after (a skipped step is never reached)."""
    return [s for s in steps if s.gate and not s.skipped]


def approve(
    plan: PlanSession | None, latest: Revision | None, revision_number: int, now: str, actor: str | None = None
) -> tuple[Revision, Event]:
    if latest is None:
        raise Refused("there is no plan to approve")
    if latest.approved_at:  # one-shot: the first click wins, a second one learns by whom
        by = f" by {person_name(latest.approved_by)}" if latest.approved_by else ""
        raise Refused(f"revision {latest.number} is already approved{by}")
    _require_plan_phase(plan, latest.session_id)
    if revision_number != latest.number:
        raise Refused(f"revision {revision_number} is not the latest (that is {latest.number}); reload the page")
    found = problems(latest.steps)
    if found:
        raise Refused("fix the order first: " + "; ".join(p.message() for p in found))
    approved = latest.model_copy(update={"approved_at": now, "approved_by": actor})
    snapshot = {
        "revision": approved.number,
        "title": approved.title,
        "steps": [
            {
                "key": s.key,
                "title": s.title,
                "summary": s.summary,
                "position": i + 1,
                "depends": list(s.depends),
                "skipped": s.skipped,
                "gate": s.gate and not s.skipped,
                "impacts": [im.model_dump() for im in s.impacts],
            }
            for i, s in enumerate(approved.steps)
        ],
        "summary": f"plan revision {approved.number} approved",
    }
    return approved, Event(kind="plan.approved", session_id=latest.session_id, actor=actor, payload=snapshot)


def project(plan: PlanSession | None, kind: str, payload: dict[str, object]) -> PlanSession | None:
    if kind == "session.started":
        return PlanSession(
            session_id=str(payload["id"]),
            title=str(payload["title"]),
            phase=str(payload["phase"]),
            repo_path=str(payload["repo_path"]),
        )
    if plan is None or kind not in ("session.updated", "session.phase_changed"):
        return None
    return plan.model_copy(
        update={"title": str(payload["title"]), "phase": str(payload["phase"]), "repo_path": str(payload["repo_path"])}
    )


def comment_delta(kind: str, payload: dict[str, object]) -> tuple[str, int] | None:
    """(step key, +1/-1) for a `feedback.*` event on a plan step; open threads per step."""
    target = str(payload.get("target", ""))
    if not target.startswith("plan:step:"):
        return None
    key = target.removeprefix("plan:step:")
    if kind == "feedback.comment_added":
        return key, 1
    if kind == "feedback.comment_resolved":
        return key, -1
    if kind == "feedback.comment_reopened":
        return key, 1
    return None


# --- comparing revisions ---------------------------------------------------------------


class RevisionDiff(BaseModel):
    model_config = ConfigDict(frozen=True)

    old: int
    new: int
    added: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()
    moved: tuple[tuple[str, int, int], ...] = ()  # key, old position, new position (1-based)
    edited: tuple[tuple[str, tuple[str, ...]], ...] = ()  # key, changed fields
    skipped: tuple[str, ...] = ()
    unskipped: tuple[str, ...] = ()
    titles: dict[str, str] = Field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not (self.added or self.removed or self.moved or self.edited or self.skipped or self.unskipped)

    def summary(self) -> str:
        parts = []
        for label, items in (
            ("added", self.added),
            ("removed", self.removed),
            ("moved", self.moved),
            ("edited", self.edited),
            ("skipped", self.skipped),
            ("unskipped", self.unskipped),
        ):
            if items:
                parts.append(f"{len(items)} {label}")
        return ", ".join(parts) or "no changes"


_COMPARED = ("title", "summary", "depends", "risk", "effort", "lines", "gate", "impacts", "sections")


def _longest_increasing(values: list[int], keys: list[str]) -> list[str]:
    """Keys of a longest strictly increasing subsequence of `values` (O(n^2), plans are small)."""
    if not values:
        return []
    best = [1] * len(values)
    previous = [-1] * len(values)
    for i in range(len(values)):
        for j in range(i):
            if values[j] < values[i] and best[j] + 1 > best[i]:
                best[i], previous[i] = best[j] + 1, j
    i = max(range(len(values)), key=lambda n: best[n])
    result = []
    while i != -1:
        result.append(keys[i])
        i = previous[i]
    return result[::-1]


def diff(old: Revision, new: Revision) -> RevisionDiff:
    old_steps = {s.key: s for s in old.steps}
    new_steps = {s.key: s for s in new.steps}
    old_pos = {s.key: i + 1 for i, s in enumerate(old.steps)}
    new_pos = {s.key: i + 1 for i, s in enumerate(new.steps)}
    common = [k for k in new_steps if k in old_steps]
    # The fewest steps that explain the new order: everything outside the longest run that
    # kept its relative order moved (inserting a step does not "move" those below it).
    kept = set(_longest_increasing([old_pos[k] for k in common], common))
    moved = tuple((k, old_pos[k], new_pos[k]) for k in common if k not in kept)
    edited = []
    for k in common:
        fields = tuple(f for f in _COMPARED if getattr(old_steps[k], f) != getattr(new_steps[k], f))
        if fields:
            edited.append((k, fields))
    return RevisionDiff(
        old=old.number,
        new=new.number,
        added=tuple(k for k in new_steps if k not in old_steps),
        removed=tuple(k for k in old_steps if k not in new_steps),
        moved=moved,
        edited=tuple(edited),
        skipped=tuple(k for k in common if new_steps[k].skipped and not old_steps[k].skipped),
        unskipped=tuple(k for k in common if old_steps[k].skipped and not new_steps[k].skipped),
        titles={**{k: s.title for k, s in old_steps.items()}, **{k: s.title for k, s in new_steps.items()}},
    )


# --- rendering ------------------------------------------------------------------------


def node_id(key: str) -> str:
    """A Mermaid-safe node id for a step key (also used for the step's HTML id)."""
    return "s_" + re.sub(r"\W", "_", key)


def mermaid(revision: Revision) -> str:
    found = problems(revision.steps)
    bad_edges = {(p.depends_on, p.step) for p in found}
    lines = ["flowchart TD"]
    for i, s in enumerate(revision.steps, start=1):
        label = f"{i}. {s.title}".replace('"', "#quot;").replace("`", "")
        lines.append(f'  {node_id(s.key)}["{label}"]')
    edge_index = 0
    styles = []
    for s in revision.steps:
        for dep in s.depends:
            lines.append(f"  {node_id(dep)} --> {node_id(s.key)}")
            if (dep, s.key) in bad_edges:
                styles.append(f"  linkStyle {edge_index} stroke:#dc2626,stroke-width:3px")
            edge_index += 1
    lines += styles
    skipped = [node_id(s.key) for s in revision.steps if s.skipped]
    gated = [node_id(s.key) for s in gates(revision.steps)]
    problem_nodes = sorted({node_id(p.step) for p in found})
    lines.append("  classDef skipped stroke-dasharray:5 5,opacity:0.5")
    lines.append("  classDef gate stroke:#d97f2f,stroke-width:3px")
    lines.append("  classDef problem stroke:#dc2626,stroke-width:3px")
    if skipped:
        lines.append(f"  class {','.join(skipped)} skipped")
    if gated:
        lines.append(f"  class {','.join(gated)} gate")
    if problem_nodes:
        lines.append(f"  class {','.join(problem_nodes)} problem")
    return "\n".join(lines)


def dependents(revision: Revision) -> dict[str, list[str]]:
    """Step key -> keys of the steps that depend on it."""
    result: dict[str, list[str]] = {}
    for s in revision.steps:
        for dep in s.depends:
            result.setdefault(dep, []).append(s.key)
    return result


def files_overview(revision: Revision) -> list[tuple[str, list[tuple[int, str, str]]]]:
    """Every file the plan touches: (path, [(step number, step key, change)])."""
    files: dict[str, list[tuple[int, str, str]]] = {}
    for i, s in enumerate(revision.steps, start=1):
        if s.skipped:
            continue
        for impact in s.impacts:
            files.setdefault(impact.path, []).append((i, s.key, impact.change))
    return sorted(files.items())


def render_markdown(revision: Revision) -> str:
    """The revision in the input grammar: the agent can edit and resubmit it."""
    lines = [f"# Plan: {revision.title}", ""]
    state = f"approved {revision.approved_at}" if revision.approved_at else "not approved"
    lines += [f"<!-- revision {revision.number} by {revision.source}, {state} -->", ""]
    if revision.overview:
        lines += [revision.overview, ""]
    for s in revision.steps:
        lines.append(f"## {s.title} {{#{s.key}}}")
        lines.append(f"depends: {', '.join(s.depends) if s.depends else '-'}")
        if s.risk:
            lines.append(f"risk: {s.risk}")
        if s.effort:
            lines.append(f"effort: {s.effort}")
        if s.lines is not None:
            lines.append(f"lines: {s.lines}")
        if s.gate:
            lines.append("gate: yes")
        has_changes = any(sec.name.strip().lower() in IMPACT_SECTIONS for sec in s.sections)
        if s.impacts and not has_changes:
            lines.append("files: " + ", ".join(f"{i.path} ({i.change})" for i in s.impacts))
        if s.skipped:
            lines.append("<!-- skipped by the user: do not implement -->")
        lines.append("")
        if s.summary:
            lines += [s.summary, ""]
        for sec in s.sections:
            lines += [f"### {sec.name}", sec.body, ""]
    return "\n".join(lines).rstrip() + "\n"


def render_diff(changes: RevisionDiff) -> str:
    if changes.empty:
        return f"No changes between revision {changes.old} and {changes.new}.\n"
    t = changes.titles
    lines = [f"# Changes from revision {changes.old} to {changes.new}", ""]
    lines += [f"- added `{k}` ({t.get(k, k)})" for k in changes.added]
    lines += [f"- removed `{k}` ({t.get(k, k)})" for k in changes.removed]
    lines += [f"- moved `{k}` from {a} to {b}" for k, a, b in changes.moved]
    lines += [f"- edited `{k}`: {', '.join(fields)}" for k, fields in changes.edited]
    lines += [f"- skipped `{k}` (do not implement)" for k in changes.skipped]
    lines += [f"- unskipped `{k}`" for k in changes.unskipped]
    return "\n".join(lines) + "\n"


def render_submitted(revision: Revision, latest_before: Revision | None, ui_url: str) -> str:
    lines = [f"Revision {revision.number} with {len(revision.steps)} steps is shown to the user at {ui_url}"]
    found = problems(revision.steps)
    if found:
        lines += ["", "Order problems (block approval):", *(f"- {p.message()}" for p in found)]
    lines += render_complexity(revision)
    lines += [
        "",
        "Next: `bbq-me plan wait` (returns when the user approves, changes the plan or comments).",
    ]
    return "\n".join(lines) + "\n"


_LEVEL_TEXT: dict[Level, str] = {"ok": "fine", "careful": "to review carefully", "heavy": "complex"}


def render_complexity(revision: Revision) -> list[str]:
    """What the user is warned about, so the agent can split steps before they have to ask."""
    estimate = plan_complexity(revision.steps)
    flagged = estimate.flagged()
    if estimate.level == "ok" and not flagged:
        return []
    lines = ["", "Complexity (the user sees these warnings):"]
    if estimate.level != "ok":
        whole = "a lot to review at once" if estimate.level == "heavy" else "to review carefully"
        lines.append(f"- the plan is {whole}: {estimate.text()}")
    lines += [f"- `{k}` is {_LEVEL_TEXT[estimate.steps[k].level]}: {estimate.steps[k].text()}" for k in flagged]
    lines.append(
        "Split complex steps into smaller ones the user can review one by one (and a plan that is a lot at once "
        "into several), then submit again. Where that is not possible, propose a review gate (`gate: yes`)."
    )
    return lines


def attributed(summary: str, actor: str | None, me: str | None) -> str:
    """An event summary (`user reordered …`) with the person's name when it was not `me` (ADR 0011)."""
    if actor is None or actor in (me, "agent") or not summary.startswith("user "):
        return summary
    return f"{person_name(actor)} {summary.removeprefix('user ')}"


def render_wait(
    outcome: str,
    summaries: list[str],
    latest: Revision | None,
    me: str | None = None,
    actors: list[str | None] | None = None,
) -> str:
    """What `plan wait` tells the agent; `actors` (one per summary) name people other than `me`."""
    if outcome == "approved":
        number = latest.number if latest else "?"
        skipped = [s.key for s in latest.steps if s.skipped] if latest else []
        by = latest.approved_by if latest else None
        who = person_name(by) if by and by != me else "The user"
        lines = [f"{who} approved plan revision {number}."]
        if skipped:
            lines.append(f"Skipped by the user (do not implement): {', '.join(f'`{k}`' for k in skipped)}.")
        gated = [s.key for s in gates(latest.steps)] if latest else []
        if gated:
            lines.append(
                f"Review gates: the execution pauses after {', '.join(f'`{k}`' for k in gated)} until the user "
                "has reviewed. `bbq-me exec done <key>` tells you; then wait with `bbq-me exec wait`."
            )
        lines += [
            "",
            "Next: implement the steps in order. After each commit: `bbq-me exec commit <step-key> <sha>`"
            " (or add a `Plan-Step: <step-key>` trailer). `bbq-me exec status` shows progress.",
        ]
        return "\n".join(lines) + "\n"
    if outcome == "timeout":
        return "Nothing from the user yet. Run `bbq-me plan wait` again to keep waiting.\n"
    named = [attributed(s, a, me) for s, a in zip(summaries, actors or [None] * len(summaries), strict=True)]
    lines = ["The user reacted to the plan:", "", *(f"- {s}" for s in named), ""]
    if outcome == "changed" or any("reordered" in s or "skipped" in s for s in summaries):
        lines.append("See the user's revision with `bbq-me plan show` and `bbq-me plan diff`.")
    if any(not s.startswith("user ") for s in summaries) or outcome == "commented":
        lines.append("Read the comments with `bbq-me feedback`.")
    lines += ["", "Then submit a new revision if needed and `bbq-me plan wait` again."]
    return "\n".join(lines) + "\n"
