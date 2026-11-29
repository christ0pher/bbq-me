<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/banner-dark.svg">
    <img src="docs/banner-light.svg" width="100%" alt="bbq-me: think a feature through with your coding agent before it writes a line of code. Questions, decisions, plan and execution in a live web UI next to your terminal.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/christ0pher/bbq-me/releases"><img src="https://img.shields.io/github/v/release/christ0pher/bbq-me?label=release&color=b45000" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-b45000" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.14-1e5ba1" alt="Python 3.14">
  <a href="#quick-start"><img src="https://img.shields.io/badge/Claude%20Code-plugin-1e5ba1" alt="Claude Code plugin"></a>
  <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-welcome-2f7d4f" alt="Pull requests welcome"></a>
</p>

<p align="center">
  <a href="#why">Why</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#what-you-get">What you get</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="docs/cli.md">CLI</a> ·
  <a href="docs/adr">Decisions</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

<p align="center">
  <a href="docs/screenshots/tour.webp?raw=true"><img src="docs/screenshots/tour.webp" width="100%" alt="A tour of bbq-me: a question with the agent's recommendation, the decision record with a comment beside its line, the plan with a review gate and its dependency graph, and the execution with planned files, live diffs and a review in progress"></a>
</p>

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

## Quick start

You need [uv](https://docs.astral.sh/uv/) and [Claude Code](https://claude.com/claude-code).

**1. Install the Claude Code plugin** (it teaches Claude the workflow):

```text
/plugin marketplace add christ0pher/bbq-me
/plugin install bbq-me@bbq-me
```

**2. Start bbq-me in your project** (any git repository):

```sh
uvx --from git+https://github.com/christ0pher/bbq-me bbq-me serve
```

It opens the web UI. Keep it on a second screen.

**3. Ask Claude:** "plan this with bbq-me: ..." (or run `/bbq-me`).

That is all. Your data stays on your machine, in `.bbq-me/` in your repository
(SQLite). The server listens on `127.0.0.1` only.

> [!TIP]
> Another agent? The skills in [plugin/skills](plugin/skills) are plain Markdown,
> and the agent's whole interface is the `bbq-me` command line
> ([docs/cli.md](docs/cli.md)). Any agent that can run a shell command can use it;
> [AGENTS.md](AGENTS.md) is where it starts.

## What you get

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>🔥 BBQing</h3>
      One question at a time, each with choices, a recommendation and its sources.
      Answer with one key. Every answer reaches the agent at once, and follow-ups
      arrive right below the question they belong to.
    </td>
    <td width="33%" valign="top">
      <h3>📜 Decisions</h3>
      The agent writes an ADR into your repository. You read it as a document,
      comment on single lines and approve it before any planning starts. After a
      rewrite the changed lines are marked.
    </td>
    <td width="33%" valign="top">
      <h3>🗺️ Plan</h3>
      Steps with dependencies, risk, effort and the files they touch. Reorder,
      skip, comment, approve. bbq-me tells you which steps will be hard to
      review, and why, before you say yes.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h3>👀 Execution</h3>
      Commits arrive step by step with their diffs. Every planned file says how
      far it is: planned, being changed, committed. Comment on a line, or pause
      the agent while you think.
    </td>
    <td valign="top">
      <h3>🚦 Review gates</h3>
      Mark the steps you want to see before the agent goes on. It stops there,
      the step moves to "In review", and nothing new starts until you say
      "Reviewed, go on".
    </td>
    <td valign="top">
      <h3>⌨️ Made for reading</h3>
      Keyboard for everything (<code>?</code> shows every key), light and dark,
      three text sizes, English and German. Several people can follow and steer
      the same session.
    </td>
  </tr>
</table>

## How it works

bbq-me is a small server per repository. You talk to it in the browser, the
agent talks to it through a Markdown command line, and everything either of you
does shows up for the other at once.

```mermaid
sequenceDiagram
    autonumber
    participant You as You (browser)
    participant B as bbq-me
    participant Agent as Agent (CLI)
    Agent->>B: grill ask (questions)
    B-->>You: one question at a time
    You->>B: answers
    B-->>Agent: every answer, as it is sent
    Agent->>B: grill done (the ADR)
    You->>B: comment on lines, approve
    Agent->>B: plan submit
    You->>B: reorder, skip, set gates, approve
    loop every step
        Agent->>B: exec commit, exec done
        B-->>You: the diff, live
        You->>B: comment, pause, "Reviewed, go on"
    end
```

| Part | You | The agent |
|---|---|---|
| **BBQing** | Answer one question at a time: `1` to `9` pick, `0` lets the agent decide, `↵` sends (on an untouched question: the recommendation). Open "Background & sources" when you need it. The question you are on stays put; the list beside it shows where you are. | Gets every answer at once, follows up (numbered 1.1, 1.2), writes the ADR. |
| **Decisions** | Read the ADR as a document; comment on any line (`J`/`K`, `↵`). After a rewrite the changed lines are marked. | Rewrites the ADR after your comments (`grill revise`), builds the plan on it. |
| **Plan** | `J`/`K` walk the steps, `O` opens one; reorder (drag or `↑`/`↓`), skip, comment, approve. `G` sets a **review gate** after a step. Steps and plans that will be hard to review are flagged. | Revises until you approve; the plan is then frozen. |
| **Execution** | The step the agent works on is shown in full, the others in a list beside it. Each file the plan names says how far it is, and files changed without a plan are listed. "Larger view" gives a diff the whole window; **Pause** stops the agent while you think. At a review gate the step moves to "In review". | Commits step by step, answers your comments, stops at your gates. |

`[` and `]` step between the parts. A green check marks what is finished, a
copper dot what is waiting for you, and the Comments tab counts the open
threads. When you close the tab, the agent is told, so it does not wait for
someone who is not looking.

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

## The formats the agent writes

The agent talks to bbq-me through the `bbq-me` CLI, in Markdown. Two documents
matter; `bbq-me grill grammar` and `bbq-me plan grammar` print them in full.

<details>
<summary><b>Questions</b> (<code>bbq-me grill ask questions.md</code>)</summary>
<br>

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

</details>

<details>
<summary><b>Plan</b> (<code>bbq-me plan submit plan.md</code>)</summary>
<br>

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

</details>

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

## Develop

```sh
devenv shell            # the pinned Python, uv, Postgres for the tests, every tool
check                   # format, lint, import contracts, vendored files, i18n, workflow lint, all tests
uv run pytest -m e2e    # the browser tests (Playwright)
devenv up               # Postgres and bbq-me, serving this repository
```

- Every CLI command: [docs/cli.md](docs/cli.md). The events between the slices:
  [docs/events.md](docs/events.md).
- The decisions behind the design: [docs/adr](docs/adr). The commits from before
  the release: [docs/HISTORY.md](docs/HISTORY.md).
- The rules of the codebase, for people and agents: [CLAUDE.md](CLAUDE.md),
  [AGENTS.md](AGENTS.md). Releasing: [docs/RELEASING.md](docs/RELEASING.md).

## Contributing

Changes are welcome, from people and from the agents they work with. The work
happens on the `develop` branch and pull requests go there; `main` holds
releases. [CONTRIBUTING.md](CONTRIBUTING.md) says how a change is made and what
stays out. The [code of conduct](CODE_OF_CONDUCT.md) is the Contributor
Covenant. A security problem is reported privately, as
[SECURITY.md](SECURITY.md) says.

## Licence

[MIT](LICENSE). Vendored front-end libraries keep their own licences
(`src/bbq_me/platform/static/vendor/*/LICENSE*`).
