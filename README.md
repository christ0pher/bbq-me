<p align="center">
  <img src="docs/logo.svg" width="84" height="84" alt="">
</p>

<h1 align="center">bbq-me</h1>

<p align="center">
  <strong>Think a feature through with your coding agent before it writes a line of code.</strong><br>
  Questions, decisions, plan and execution in a live web UI next to your terminal.
</p>

<p align="center">
  <a href="#why">Why</a> ·
  <a href="#set-up-2-minutes">Set up</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#the-formats-the-agent-writes">Formats</a> ·
  <a href="docs/cli.md">CLI</a> ·
  <a href="docs/adr">Decisions</a>
</p>

<table>
  <tr>
    <td width="25%" align="center" valign="top">
      <a href="docs/screenshots/bbqing.png?raw=true"><img src="docs/screenshots/bbqing.png" width="100%" alt="BBQing: one question at a time, with the agent's recommendation; beside it the list of open and answered questions"></a><br>
      <sub><b>1. BBQing</b><br>One question at a time</sub>
    </td>
    <td width="25%" align="center" valign="top">
      <a href="docs/screenshots/decisions.png?raw=true"><img src="docs/screenshots/decisions.png" width="100%" alt="Decisions: the ADR as a document, a comment beside the line it is about, rewritten lines marked"></a><br>
      <sub><b>2. Decisions</b><br>The ADR, line by line</sub>
    </td>
    <td width="25%" align="center" valign="top">
      <a href="docs/screenshots/plan.png?raw=true"><img src="docs/screenshots/plan.png" width="100%" alt="Plan: steps with effort, risk and files; reorder, skip, comment, approve"></a><br>
      <sub><b>3. Plan</b><br>Reorder, skip, approve</sub>
    </td>
    <td width="25%" align="center" valign="top">
      <a href="docs/screenshots/execution.png?raw=true"><img src="docs/screenshots/execution.png" width="100%" alt="Execution: one step in full with its planned files and how far each is, live diffs, comments on single lines; beside it the list of steps and the progress"></a><br>
      <sub><b>4. Execution</b><br>Commits and diffs, live</sub>
    </td>
  </tr>
</table>

<p align="center"><sub>Click a screenshot to see it in full size.</sub></p>

## Why

bbq-me is the natural next step from "grill me", where the agent interviews you
about a change before it builds anything. Here the interview moves out of the
chat into a web UI, and it does not stop at the questions: the agent **BBQs**
you one question at a time, writes the decisions down as an ADR, proposes a
**plan** you reorder and approve, and then **executes** it commit by commit
while you watch the diffs and comment.

I built it to spend less time reviewing:

- **Plan more, review less.** A change that was planned step by step arrives as
  small commits you already expect. bbq-me warns you before you approve when a
  step will be hard to review.
- **Think the feature through first.** The agent asks until the open decisions
  are made, each with a recommendation and its sources, so the surprises come
  up before the code exists.
- **Documentation as a by-product.** Every session ends in an ADR in your
  repository: what was decided, which options were on the table, and why.

bbq-me is opinionated. Its ideas come from real product development, above all
from building [Universal Translator](https://universal-translator.io), where I
use it every day.

## Set up (2 minutes)

You need [uv](https://docs.astral.sh/uv/) and [Claude Code](https://claude.com/claude-code).

**1. Install the Claude Code plugin** (teaches Claude the workflow):

```text
/plugin marketplace add christ0pher/bbq-me
/plugin install bbq-me@bbq-me
```

**2. Start bbq-me in your project** (any git repository):

```sh
uvx --from git+https://github.com/christ0pher/bbq-me bbq-me serve
```

It opens the web UI. Keep it on a second screen.

**3. Ask Claude:** "plan this with bbq-me: …" (or run `/bbq-me`).

That's it. Data lives in `.bbq-me/` in your repository (SQLite).

## How it works

| Part | You | The agent |
|---|---|---|
| **BBQing** | Answer one question at a time: `1`–`9` pick, `0` lets the agent decide, `↵` sends (on an untouched question: the recommendation). Open "Background & sources" when you need it. The question you are on stays put; the list beside it shows where you are, and new questions arrive right below the current one. | Gets every answer at once, follows up (numbered 1.1, 1.2), writes the ADR. |
| **Decisions** | Read the ADR as a document; comment on any line (`J`/`K`, `↵`). After a rewrite the changed lines are marked. | Rewrites the ADR after your comments (`grill revise`), builds the plan on it. |
| **Plan** | `J`/`K` walk the steps, `O` opens one; reorder (drag or `↑`/`↓`), skip, comment, approve. `G` sets a **review gate** after a step. Steps and plans that will be hard to review are flagged. | Revises until you approve; the plan is then frozen. |
| **Execution** | The step the agent works on is shown in full, the others in a list beside it (`J`/`K`, `↵`). Each file the plan names says how far it is (planned, being changed, committed), and files changed without a plan are listed. Watch commits and diffs arrive ("Larger view" gives a diff the whole window); comment on a line; **Pause** to stop the agent while you think. At a review gate the step moves to "In review" and the agent waits for your "Reviewed, go on". | Commits step by step, answers your comments, stops at your gates. |

`[` and `]` step between the parts, `?` shows every key. A green check marks
what is finished, a copper dot what is waiting for you, and the Comments tab
counts the open threads.

## The formats the agent writes

The agent talks to bbq-me through the `bbq-me` CLI, in Markdown. Two documents
matter; `bbq-me grill grammar` and `bbq-me plan grammar` print them in full.

### Questions (`bbq-me grill ask questions.md`)

Every `##` heading is a question:

```markdown
## Which database should store the plans?
choices: SQLite | Postgres | Both
recommended: SQLite
why: One file, no setup; Postgres can follow later.

One or two sentences the user needs to answer.

### Context
Trade-offs, a code excerpt or a small table (folded away until opened).

### Sources
- [SQLite: Appropriate uses](https://sqlite.org/whentouse.html)
- `src/bbq_me/platform/db/sqlite.py`
```

`multi: true` allows several choices, no `choices` means free text, and
`after: 2` places a follow-up right after question 2.

### Plan (`bbq-me plan submit plan.md`)

Every `##` heading is a step, in execution order:

````markdown
# Plan: Recurring todos

Implements ADR 0002: a fixed interval in days or weeks.

## Parse intervals {#parse-every}
depends: -
risk: low
effort: S
lines: 60
files: todo/recur.py (new), tests/test_recur.py (new)

A pure `parse_every("3d" | "2w") -> int` returning days.

### Details
Anything worth reading before approving.

### Changes
- `todo/recur.py` (new): parse_every
- `tests/test_recur.py` (new): days, weeks, rejected input

### Example
```diff todo/recur.py
+def parse_every(text: str) -> int:
+    ...
```
````

- `{#key}` is the step's stable key; commits and comments refer to it.
- `depends:` lists the keys that must come first. It drives the dependency graph
  and blocks approval of an order that breaks it.
- `risk:` (`low | medium | high`), `effort:` (`S | M | L`) and `files:` show on
  the step's card. `lines:` is the agent's estimate of changed lines.
- From these, bbq-me **estimates how hard each step and the whole plan will be
  to review** and warns you before you approve, with the reasons ("9 files,
  about 620 changed lines, high risk"). The agent gets the same warning when it
  submits, so it can split a step first.
- `gate: yes` proposes a **review gate**: the agent pauses after that step until
  you have looked at it. You set and remove gates yourself in the plan.
- Every `###` becomes a tab of the step. `### Changes` items
  (`path (new|modify|delete|rename): what`) become the expected impact on the
  codebase, and a ```` ```diff ```` fence renders as a real diff.

When you reorder or skip steps, the agent reads your version back with
`bbq-me plan show` (same format) and submits the next revision. After approval
it links each commit to a step with a `Plan-Step: <key>` trailer.

## Configure (optional)

`.bbq-me.toml`, or `[tool.bbq-me]` in `pyproject.toml`:

```toml
adr_dir = "docs/adr"      # where the ADR goes
port = 8765               # preferred port; any free port if taken
language = "de"           # UI language: en, de
database_url = "postgresql:///bbq_me"   # default: SQLite in .bbq-me/
```

Prefer devenv? `imports = [ inputs.bbq-me.devenvModules.default ];` and
`services.bbq-me.enable = true;` (input:
`github:christ0pher/bbq-me`). Then `devenv up` runs it.

## More

- Every CLI command: [docs/cli.md](docs/cli.md)
- Decisions behind the design: [docs/adr](docs/adr)
- Develop: `devenv shell`, then `check` (see [CLAUDE.md](CLAUDE.md)). Work happens on
  `development`; `main` is what is released
  ([ADR 0014](docs/adr/0014-branches-and-releases.md))

MIT. Vendored front-end libraries keep their own licences
(`src/bbq_me/platform/static/vendor/*/LICENSE*`).
