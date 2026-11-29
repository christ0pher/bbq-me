# History before the release

The public repository starts from one commit: bbq-me as it was on 2026-11-28, when it was
prepared for its release as open source. What led there is written down here, **newest
first**, each commit with its full message and the files it changed (the first 40 of them
where a commit touched more). The `Co-Authored-By` trailers are left out. Later history is
this repository's `git log`.

These are the 41 commits of the private repository this one replaces, from 2026-11-10 to
2026-11-28. Their hashes exist only there. The project was called agent-plan until
2026-11-11; older messages use that name.

## 1d9c504 2026-11-28 README: a header, why bbq-me exists, screenshots as previews; development and main

```text
README: logo and centred header, the four parts as small screenshots
that open in full size, and why the project exists. The repository is
now christ0pher/bbq-me.

Branches and releases (ADR 0014): work happens on development, main is
what is released and changes only through a pull request, a release is
a v* tag on main. CI runs on those pull requests and tags. The rulesets
are files in .github/rulesets, applied with tools/rulesets.sh.
```

Files: `.claude-plugin/marketplace.json`, `.github/rulesets/development.json`, `.github/rulesets/main.json`, `.github/rulesets/release-tags.json`, `.github/workflows/ci.yml`, `CLAUDE.md`, `README.md`, `docs/adr/0001-stack-and-distribution.md`, `docs/adr/0014-branches-and-releases.md`, `docs/logo.svg`, `docs/screenshots/decisions.png`, `flake.nix`, `plugin/.claude-plugin/plugin.json`, `plugin/skills/bbq-me/SKILL.md`, `pyproject.toml`, `tools/rulesets.sh`

## 5035877 2026-11-26 Screenshots of the plan and the execution as they are now

```text
The tour's commits change the files its plan names, so the execution
shows the planned files as committed; its README screenshot comes from
that (31-execution-diffs). The tour waits for the banner that names the
colleague, not for the first of two places that say it.
```

Files: `README.md`, `docs/screenshots/execution.png`, `docs/screenshots/plan.png`, `tests/e2e/test_tour.py`, `tests/slices/execution/test_api.py`

## ee984c8 2026-11-26 The agent hears when nobody has the session open in a browser

```text
bbq-me knows whether a browser tab shows a session: a visible tab holds
its event stream, a hidden one says so once a minute (htmx pauses its
stream), a closed one says "left". Replies that hand the turn to the
user and waits that time out say when no tab shows the session; a
running grill, plan or exec wait ends (exit 3) when the last tab closes.
`session show` tells it at any time, and `bbq-me --session ID open`
opens that session's page. ADR 0013.

Closes #5
```

Files: `CLAUDE.md`, `docs/adr/0013-is-the-user-looking.md`, `docs/cli.md`, `plugin/skills/bbq-me-grill/SKILL.md`, `plugin/skills/bbq-me/SKILL.md`, `src/bbq_me/app.py`, `src/bbq_me/cli.py`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/platform/presence.py`, `src/bbq_me/platform/routes.py`, `src/bbq_me/platform/static/app.js`, `src/bbq_me/platform/web.py`, `src/bbq_me/slices/execution/web.py`, `src/bbq_me/slices/grill/web.py`, `src/bbq_me/slices/plan/web.py`, `src/bbq_me/slices/session/core.py`, `src/bbq_me/slices/session/templates/page.html`, `src/bbq_me/slices/session/web.py`, `tests/conftest.py`, `tests/e2e/test_ui.py`, `tests/platform/test_presence.py`, `tests/test_cli.py`, `tests/test_tab_presence.py`

## 1e43ce4 2026-11-26 Execution: every planned file says how far it is

```text
The files the plan names for a step are planned, being changed
(uncommitted in the working tree, read with every trailer scan) or
changed (in a linked commit, which now keeps the paths it changes).
Files changed without a plan are listed apart. The step's row and one
bar above the list say how far the execution is; the agent reads the
same comparison in `exec status`. ADR 0012.

Closes #3
```

Files: `CLAUDE.md`, `README.md`, `docs/adr/0012-following-the-execution.md`, `docs/cli.md`, `docs/events.md`, `plugin/skills/bbq-me/SKILL.md`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/styles/app.css`, `src/bbq_me/slices/execution/core.py`, `src/bbq_me/slices/execution/git.py`, `src/bbq_me/slices/execution/migrations/0006_file_progress.sql`, `src/bbq_me/slices/execution/queries.sql`, `src/bbq_me/slices/execution/service.py`, `src/bbq_me/slices/execution/store.py`, `src/bbq_me/slices/execution/templates/region.html`, `src/bbq_me/slices/execution/web.py`, `tests/e2e/test_ui.py`, `tests/slices/execution/test_api.py`, `tests/slices/execution/test_core.py`

## fa5377d 2026-11-26 Execution: an In review section, and a commit's changes in a larger view

```text
The step the agent waits at (its review gate) leaves Done for its own
section, first in the list and in the colour of "waiting for you"; the
agent's status calls it "in review".

A commit's diff opens in a dialog that takes nearly the whole window
(side by side where there is room), with the same line comments and
threads. The dialog is a generic widget: [data-open-wide].

Closes #4
Closes #2
```

Files: `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/static/app.js`, `src/bbq_me/platform/templates/base.html`, `src/bbq_me/platform/templates/macros.html`, `src/bbq_me/slices/execution/core.py`, `src/bbq_me/slices/execution/templates/region.html`, `src/bbq_me/slices/execution/templates/wide.html`, `src/bbq_me/slices/execution/web.py`, `tests/e2e/test_ui.py`, `tests/slices/execution/test_api.py`, `tests/slices/execution/test_core.py`

## ca1ef52 2026-11-23 Docs, skills and the tour for several people

```text
events.md: every event carries its actor; session events carry project,
owner and home. cli.md: bbq-me servers, the current session per person and
project, the user config. The skills say how other people's answers and
comments read, and that the ADR page shows only what grill revise reported.
The tour adds a colleague's pause and comment and the server switcher.

Plan-Step: docs
```

Files: `CLAUDE.md`, `docs/cli.md`, `docs/events.md`, `plugin/skills/bbq-me-grill/SKILL.md`, `plugin/skills/bbq-me/SKILL.md`, `tests/e2e/test_tour.py`

## ea1f995 2026-11-23 The header names who paused, like the banner

```text
The session remembers whose action made it wait (sessions.waiting_by, from
the event's actor), so the header chip and the session list say "Paused by
Bob Builder" instead of "Paused by you" when a colleague paused.

Plan-Step: exec-actor
```

Files: `src/bbq_me/platform/templates/macros.html`, `src/bbq_me/slices/session/core.py`, `src/bbq_me/slices/session/migrations/0005_waiting_by.sql`, `src/bbq_me/slices/session/queries.sql`, `src/bbq_me/slices/session/service.py`, `src/bbq_me/slices/session/store.py`, `src/bbq_me/slices/session/templates/header.html`, `src/bbq_me/slices/session/templates/list.html`, `tests/slices/session/test_core.py`

## a3a91c4 2026-11-23 Several servers on one machine find each other

```text
Every server registers in $XDG_STATE_HOME/bbq-me/servers/<pid>.json (mode
0600, removed on shutdown, stale entries dropped). bbq-me servers (CLI-006)
lists them with the number of sessions waiting for the user; the app bar
links to the other servers through their login. The UI cookie is named per
port (bbq_me_auth_<port>), so logging in to one server on 127.0.0.1 no
longer logs the user out of another; the old name is still accepted.

Plan-Step: server-registry
```

Files: `src/bbq_me/cli.py`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/discovery.py`, `src/bbq_me/platform/routes.py`, `src/bbq_me/platform/templates/base.html`, `src/bbq_me/platform/templates/servers.html`, `src/bbq_me/platform/web.py`, `tests/conftest.py`, `tests/platform/test_discovery.py`, `tests/test_cli.py`

## 1beee20 2026-11-23 Linked commits keep their diff; the scanner reads only its own repositories

```text
Linking a commit stores its diff (exec_commits.diff), and the diff view reads
it from there: a server without the repository shows it. Commits linked
before fall back to git, but only on the server at the session's home
(session.* events now carry home); elsewhere the page says why there is no
diff. The trailer scanner skips sessions whose home is another server.

Plan-Step: diffs-stored
```

Files: `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/slices/execution/core.py`, `src/bbq_me/slices/execution/migrations/0005_commit_diffs.sql`, `src/bbq_me/slices/execution/queries.sql`, `src/bbq_me/slices/execution/service.py`, `src/bbq_me/slices/execution/store.py`, `src/bbq_me/slices/execution/templates/diff.html`, `src/bbq_me/slices/execution/web.py`, `src/bbq_me/slices/session/core.py`, `tests/slices/execution/test_api.py`

## db8227a 2026-11-23 The ADR page shows what the agent registered, from the database

```text
The decision record is rendered from its latest stored revision (grill done
stores the first, grill revise the next) instead of the file. The file is
read only on those two commands: an edit the agent does not report no longer
shows by itself, and a server without the repository shows the ADR all the
same. Sessions without a stored revision still fall back to the file.

Plan-Step: adr-stored
```

Files: `src/bbq_me/slices/grill/service.py`, `src/bbq_me/slices/grill/web.py`, `tests/slices/grill/test_api.py`

## 0417a88 2026-11-23 The current session is yours, in this project

```text
GET /api/sessions/current returns the latest open session of the server's
person; with ?repo= (and ?remote=) only in that project. The CLI sends the
repository it runs in, so a missing --session never lands in a colleague's
session or another repository's.

Plan-Step: current-session
```

Files: `src/bbq_me/platform/cli.py`, `src/bbq_me/slices/session/queries.sql`, `src/bbq_me/slices/session/service.py`, `src/bbq_me/slices/session/store.py`, `src/bbq_me/slices/session/web.py`, `tests/slices/session/test_api.py`

## 9fb2b5d 2026-11-23 Sessions know their project, owner and home

```text
A session gets project (the normalised git remote, the same for the SSH and
HTTPS forms on every clone; else the directory name), owner (the actor who
started it) and home (host:/root of the server that reads its repository).
The CLI sends the remote with session start; the server reads it itself when
the UI starts a session. On every start the server fills in sessions from
before: their repository's remote, its own person and home.

Plan-Step: projects
```

Files: `src/bbq_me/platform/config.py`, `src/bbq_me/slices/session/cli.py`, `src/bbq_me/slices/session/core.py`, `src/bbq_me/slices/session/migrations/0004_project_owner.sql`, `src/bbq_me/slices/session/queries.sql`, `src/bbq_me/slices/session/service.py`, `src/bbq_me/slices/session/store.py`, `src/bbq_me/slices/session/web.py`, `tests/slices/session/test_api.py`, `tests/slices/session/test_core.py`

## da61530 2026-11-23 Pause and resume name the person who did them

```text
exec_sessions.paused_by records who paused; execution.paused and
execution.resumed carry the actor. exec next, exec status and the paused
banner say "paused by Bob Builder" when it was not the person the agent
works for.

Plan-Step: exec-actor
```

Files: `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/slices/execution/core.py`, `src/bbq_me/slices/execution/migrations/0004_paused_by.sql`, `src/bbq_me/slices/execution/queries.sql`, `src/bbq_me/slices/execution/service.py`, `src/bbq_me/slices/execution/templates/region.html`, `src/bbq_me/slices/execution/web.py`, `tests/slices/execution/test_core.py`

## 1995845 2026-11-23 Plan edits and the approval name the person who made them

```text
plan_revisions.author and approved_by record the actor; a person's edits
extend only their own user revision, so another person starts a new one.
plan.revised, plan.gates_changed and plan.approved carry the actor.
plan wait names other people ("Bob Builder skipped `api`", "Bob Builder
approved plan revision 3"); a second approval is refused with who approved.

Plan-Step: plan-author
```

Files: `src/bbq_me/slices/plan/core.py`, `src/bbq_me/slices/plan/migrations/0003_author.sql`, `src/bbq_me/slices/plan/queries.sql`, `src/bbq_me/slices/plan/service.py`, `src/bbq_me/slices/plan/web.py`, `tests/slices/plan/test_core.py`

## 0d75301 2026-11-23 Comments name the person who wrote them

```text
comments.author_name records the actor of a user comment (author stays
user | agent); feedback events carry the actor, agent replies "agent".
bbq-me feedback says "by Bob" for comments of anyone the agent does not work
for, and the UI thread shows their name instead of "You". Templates get `me`
(the server's person) and person_name.

Plan-Step: comment-author
```

Files: `src/bbq_me/platform/web.py`, `src/bbq_me/slices/feedback/core.py`, `src/bbq_me/slices/feedback/migrations/0002_author_name.sql`, `src/bbq_me/slices/feedback/queries.sql`, `src/bbq_me/slices/feedback/service.py`, `src/bbq_me/slices/feedback/templates/thread.html`, `src/bbq_me/slices/feedback/web.py`, `tests/slices/feedback/test_feedback.py`

## ead70d6 2026-11-23 Answers and the ADR approval name the person who gave them

```text
grill_answers.answered_by records the actor; grill.answered and
grill.adr_approved carry it. grill wait names the person when it is not the
one the agent works for (the server's person): "(answered by Bob)",
"(changed by Bob)". Answers sent before names existed render as before.

Plan-Step: answered-by
```

Files: `src/bbq_me/kernel.py`, `src/bbq_me/slices/grill/core.py`, `src/bbq_me/slices/grill/migrations/0005_answered_by.sql`, `src/bbq_me/slices/grill/queries.sql`, `src/bbq_me/slices/grill/service.py`, `src/bbq_me/slices/grill/store.py`, `src/bbq_me/slices/grill/web.py`, `tests/slices/grill/test_core.py`

## f73a987 2026-11-23 Events carry who caused them

```text
Event.actor is "Name <email>" for a person, "agent" for the agent, or empty
for the system; the outbox stores it (events.actor) and the change feed hands
it out. Nothing sets it yet; the slices follow.

Plan-Step: event-actor
```

Files: `src/bbq_me/kernel.py`, `src/bbq_me/platform/events.py`, `src/bbq_me/platform/migrations/0002_event_actor.sql`, `src/bbq_me/platform/queries.sql`, `tests/platform/test_events.py`

## 96acf5f 2026-11-23 A user config per machine, and a person behind every server

```text
Settings read ~/.config/bbq-me/config.toml ($XDG_CONFIG_HOME) before the
repository's settings, with the new fields shared_database_url, name and email.
Name and e-mail default to git's user.name and user.email; Settings.person is
who acts through this server ("user" when nothing is known). Tests never read
the developer's user config.

Plan-Step: user-config
```

Files: `docs/cli.md`, `src/bbq_me/platform/config.py`, `tests/conftest.py`, `tests/platform/test_config.py`

## 1df3310 2026-11-23 ADR 0011: several people on one bbq-me

```text
Local by default; one session at a time can move to a shared Postgres
configured in the user's config. Names on every action, projects by git
remote, the ADR and diffs stored in the database, a registry of the servers
on one machine. Grilled and approved in bbq-me itself.
```

Files: `docs/adr/0011-several-people-one-bbq-me.md`

## ba86fe9 2026-11-23 The user reviews the ADR before the plan; margin comments collapse

```text
grill done no longer starts the plan: the session waits for the user's review
of the decision record. Comments on its lines go back to the agent (grill wait
returns them; grill revise, then wait again), and "Approve, plan next" moves the
session to the plan phase (grill.adr_approved). Margin notes on the ADR can be
collapsed and stay so across live refreshes. ADR 0010.
```

Files: `CLAUDE.md`, `docs/adr/0010-adr-review-before-the-plan.md`, `docs/cli.md`, `docs/events.md`, `plugin/skills/bbq-me-grill/SKILL.md`, `plugin/skills/bbq-me/SKILL.md`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/styles/app.css`, `src/bbq_me/platform/templates/macros.html`, `src/bbq_me/slices/grill/core.py`, `src/bbq_me/slices/grill/service.py`, `src/bbq_me/slices/grill/templates/adr.html`, `src/bbq_me/slices/grill/web.py`, `src/bbq_me/slices/plan/core.py`, `src/bbq_me/slices/session/core.py`, `src/bbq_me/slices/session/templates/header.html`, `src/bbq_me/slices/session/templates/page.html`, `tests/e2e/test_tour.py`, `tests/e2e/test_ui.py`, `tests/slices/grill/test_api.py`, `tests/slices/session/test_core.py`

## f91a170 2026-11-17 Execution shows one step in focus; the ADR reads as a document with line comments

```text
Execution: the step the agent works on is shown in full (commits, diffs,
comments), the other steps as a list beside it (Open / Done / Skipped, J/K).
The focus follows the agent unless the user picks a step; at a review gate it
is the step to review. Comment links load the step they belong to.

Decisions: the ADR is a sheet on a quiet stage with its contents (the section
being read is marked) and front matter as pairs. Every block is a line to
comment on (hover button or J/K + Enter); comments sit beside their line in
the margin and stay with its text when lines above move. The agent rewrites
the file and runs `bbq-me grill revise` (CLI-026, event grill.adr_revised);
the lines the last rewrite changed carry a bar that grows in once.

ADR 0009; events, CLI reference, grill skill, README and German updated.
```

Files: `CLAUDE.md`, `README.md`, `docs/adr/0009-execution-focus-and-adr-document.md`, `docs/cli.md`, `docs/events.md`, `plugin/skills/bbq-me-grill/SKILL.md`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/static/app.js`, `src/bbq_me/platform/styles/app.css`, `src/bbq_me/platform/templates/base.html`, `src/bbq_me/platform/web.py`, `src/bbq_me/slices/execution/core.py`, `src/bbq_me/slices/execution/templates/region.html`, `src/bbq_me/slices/execution/web.py`, `src/bbq_me/slices/feedback/core.py`, `src/bbq_me/slices/feedback/templates/form.html`, `src/bbq_me/slices/feedback/templates/thread.html`, `src/bbq_me/slices/feedback/web.py`, `src/bbq_me/slices/grill/cli.py`, `src/bbq_me/slices/grill/core.py`, `src/bbq_me/slices/grill/migrations/0004_adr_document.sql`, `src/bbq_me/slices/grill/queries.sql`, `src/bbq_me/slices/grill/service.py`, `src/bbq_me/slices/grill/store.py`, `src/bbq_me/slices/grill/templates/adr.html`, `src/bbq_me/slices/grill/web.py`, `tests/e2e/test_tour.py`, `tests/e2e/test_ui.py`, `tests/slices/execution/test_api.py`, `tests/slices/execution/test_core.py`, `tests/slices/grill/test_api.py`, `tests/slices/grill/test_core.py`

## 580d86f 2026-11-13 Review gates in the plan; a complexity estimate that warns before approval

```text
Review gates (ADR 0008): the user marks steps in the plan (button on the
step, or G on the step in focus); the execution pauses itself after such a
step until the user says "Reviewed, go on". A gate is set in place on the
latest revision (plan.gates_changed: no new revision, the agent's plan wait
is not woken), stays on its step across revisions, and travels to the
execution in plan.approved. execution.paused carries reason user|gate; the
session then waits for "review". The agent may propose gates (gate: yes).

Complexity estimate: a pure, transparent sum over what the plan says (files,
the new optional lines: estimate, effort, risk, deletions, spread, steps
that build on it; per plan: steps, files, lines, complex steps). The user
gets an amber banner with the reasons and one button that gates the flagged
steps, a marker on the step and the reasons inside it; plan submit tells
the agent the same so it can split steps first.
```

Files: `CLAUDE.md`, `README.md`, `docs/adr/0007-one-bar-decisions-tab-pause.md`, `docs/adr/0008-review-gates-and-complexity-estimate.md`, `docs/cli.md`, `docs/events.md`, `plugin/skills/bbq-me/SKILL.md`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/static/app.js`, `src/bbq_me/platform/templates/base.html`, `src/bbq_me/platform/templates/macros.html`, `src/bbq_me/slices/execution/core.py`, `src/bbq_me/slices/execution/migrations/0003_review_gates.sql`, `src/bbq_me/slices/execution/queries.sql`, `src/bbq_me/slices/execution/service.py`, `src/bbq_me/slices/execution/store.py`, `src/bbq_me/slices/execution/templates/region.html`, `src/bbq_me/slices/execution/web.py`, `src/bbq_me/slices/plan/core.py`, `src/bbq_me/slices/plan/migrations/0002_gates_and_lines.sql`, `src/bbq_me/slices/plan/queries.sql`, `src/bbq_me/slices/plan/service.py`, `src/bbq_me/slices/plan/store.py`, `src/bbq_me/slices/plan/templates/region.html`, `src/bbq_me/slices/plan/web.py`, `src/bbq_me/slices/session/core.py`, `src/bbq_me/slices/session/templates/header.html`, `tests/e2e/test_tour.py`, `tests/e2e/test_ui.py`, `tests/slices/execution/test_api.py`, `tests/slices/execution/test_core.py`, `tests/slices/plan/test_api.py`, `tests/slices/plan/test_core.py`, `tests/slices/session/test_core.py`

## 293d252 2026-11-13 A part the agent is working on says so; tabs follow the phase live

```text
- Regions also refresh on `session-changed`. Before, an open Plan tab
  kept saying "The plan follows once the BBQing is done" after the
  BBQing was done (and Execution "starts once the plan is approved"
  after approval) until the first plan / execution event arrived.
- One shape for "the agent is at work, nothing to do": preparing the
  first question, writing the decision record (every question answered,
  no ADR yet), writing the plan.
- Execution names what it waits for in one sentence above the timeline:
  the agent is about to start step N, works on step N, is blocked at
  step N (it needs the user), or closes the session.
```

Files: `docs/adr/0007-one-bar-decisions-tab-pause.md`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/templates/macros.html`, `src/bbq_me/slices/execution/core.py`, `src/bbq_me/slices/execution/templates/region.html`, `src/bbq_me/slices/execution/web.py`, `src/bbq_me/slices/grill/templates/adr.html`, `src/bbq_me/slices/grill/templates/region.html`, `src/bbq_me/slices/plan/templates/region.html`, `src/bbq_me/slices/session/templates/page.html`, `tests/e2e/test_tour.py`, `tests/e2e/test_ui.py`, `tests/slices/execution/test_api.py`, `tests/slices/execution/test_core.py`, `tests/slices/grill/test_api.py`

## b25dc72 2026-11-13 The question list shows where you are; nothing is said twice

```text
BBQing
- The list beside the question is the one place for "where am I": the
  current question, highlighted, at the top of "Open", then what comes
  next; "Answered" below; counts in the headings. The "Question 2 · 5
  questions · 1 answered · 4 open" bar and its progress bar are gone.
- Keys are on the choices and on the Send button (↵, ⌘↵); a "?" button
  opens the sheet instead of a sentence repeating them.
- aria-current reaches the page now (it was escaped), with a test.

Sweep for things said twice
- Tabs: one marker each (the copper dot, else "now").
- Plan: the revision picker names the revision (not the meta line and
  the Approve button too); no "Waiting for your review" line under the
  "Your approval" badge; an open step does not repeat its dependencies
  and files in its summary row; the hint only says how to reorder.
- Execution: one line of numbers and Pause above the timeline (no second
  progress bar, no "Now:" link, no "Working on it"); status words only
  for in progress / blocked / skipped.
- Comments and Decisions: no heading repeating the tab; no second
  "Comment on the plan" button; comment labels link only from the
  Comments tab, not next to their own target.
- Sessions list: the waiting badge or the phase, not both.
```

Files: `README.md`, `docs/adr/0006-one-question-at-a-time.md`, `docs/adr/0007-one-bar-decisions-tab-pause.md`, `docs/screenshots/bbqing.png`, `docs/screenshots/execution.png`, `docs/screenshots/plan.png`, `plugin/skills/bbq-me-grill/SKILL.md`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/styles/app.css`, `src/bbq_me/slices/execution/templates/region.html`, `src/bbq_me/slices/execution/web.py`, `src/bbq_me/slices/feedback/templates/region.html`, `src/bbq_me/slices/feedback/templates/thread.html`, `src/bbq_me/slices/grill/templates/adr.html`, `src/bbq_me/slices/grill/templates/region.html`, `src/bbq_me/slices/plan/templates/region.html`, `src/bbq_me/slices/session/templates/list.html`, `tests/e2e/test_tour.py`, `tests/e2e/test_ui.py`, `tests/slices/grill/test_api.py`

## 5e0a942 2026-11-13 BBQing: the question in focus stays put; new ones arrive at the top of "Up next"

```text
- Only the question the user is on is shown in full, always in the same
  place. Beside it (below on narrow screens) two quiet lists: "Up next"
  (newest batch first; its first row is what opens after sending) and
  "Answered" (most recently sent first; in question order once the
  grilling is over, when it is a record).
- A question the agent sends arrives at the top of "Up next", marked
  new, and moves the others down; it never takes the focus. Replaces the
  accordion and the "Open before this one" pointer.
- A click on a row (or J / K, then Enter) brings that question into
  focus. On narrow screens the question bar names the next one.
- Eye comfort: the "recommended" chip sits next to its choice, the side
  lists carry no bold, "new" is a copper dot plus dark text, the bar
  keeps its height so the card never shifts, a progress bar replaces the
  per-question segments.
- A finished grilling reads as a record: no key hints or empty controls.
```

Files: `README.md`, `docs/adr/0006-one-question-at-a-time.md`, `docs/screenshots/bbqing.png`, `plugin/skills/bbq-me-grill/SKILL.md`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/static/app.js`, `src/bbq_me/platform/templates/base.html`, `src/bbq_me/slices/grill/core.py`, `src/bbq_me/slices/grill/service.py`, `src/bbq_me/slices/grill/templates/region.html`, `src/bbq_me/slices/grill/web.py`, `tests/e2e/test_tour.py`, `tests/e2e/test_ui.py`, `tests/slices/grill/test_api.py`, `tests/slices/grill/test_core.py`

## 33fdd72 2026-11-12 Keyboard focus on the whole card; SQLite survives cancelled requests

```text
- Questions and plan steps show keyboard focus (J / K, Tab) as a ring on
  the closed card instead of on the summary row, so no stray outline is
  left inside a card that was just opened with Enter.
- SQLite: a request cancelled while awaiting BEGIN (a closed tab, an
  aborted wait) left the shared connection inside a transaction, and
  every later request failed with "cannot start a transaction within a
  transaction". A transaction now rolls back such an orphan first.
```

Files: `src/bbq_me/platform/db/sqlite.py`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/styles/app.css`, `src/bbq_me/slices/plan/templates/region.html`, `tests/platform/test_sqlite.py`

## e3c513a 2026-11-12 Plan: its own sticky bar with a Steps | Graph switch; steps open like questions

```text
- The plan's title, revision, Comment and Approve move into a sticky bar
  under the top bar, like the BBQing's question bar, with a Steps | Graph
  switch (kept across live refreshes, remembered per browser).
- Steps are the same cards as the questions: a numbered circle, one open
  at a time, the title grows when open; J / K / O as before. Expand all
  goes (one step at a time, like the questions).
- Graph view: the dependency DAG at full width plus the files the plan
  touches; clicking a box switches to the steps and opens that step.
```

Files: `docs/adr/0007-one-bar-decisions-tab-pause.md`, `docs/screenshots/plan.png`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/static/app.js`, `src/bbq_me/platform/styles/app.css`, `src/bbq_me/platform/templates/macros.html`, `src/bbq_me/slices/plan/templates/region.html`, `tests/e2e/test_tour.py`, `tests/e2e/test_ui.py`

## 6f0ac8d 2026-11-11 Keys, choice 0, comment count, links to comment targets

```text
- Plan: J / K walk the steps, O opens or closes one (visible focus).
- ? (or the display menu) opens a keyboard sheet with every key.
- "Let the agent decide" is the last choice row, key 0.
- The Comments tab counts open threads (the session projects them from
  feedback events); each comment's label leads to its step, commit or
  line and opens it.
- The phase the agent is in shows a quiet "now" instead of bold text.
- Arrival motion only for what arrives live, not on page load.

Closes #1.
```

Files: `README.md`, `docs/events.md`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/static/app.js`, `src/bbq_me/platform/styles/app.css`, `src/bbq_me/platform/templates/base.html`, `src/bbq_me/slices/feedback/templates/thread.html`, `src/bbq_me/slices/grill/templates/region.html`, `src/bbq_me/slices/plan/templates/region.html`, `src/bbq_me/slices/session/core.py`, `src/bbq_me/slices/session/migrations/0003_open_comments.sql`, `src/bbq_me/slices/session/queries.sql`, `src/bbq_me/slices/session/service.py`, `src/bbq_me/slices/session/store.py`, `src/bbq_me/slices/session/templates/header.html`, `src/bbq_me/slices/session/templates/page.html`, `src/bbq_me/slices/session/web.py`, `tests/e2e/test_ui.py`, `tests/slices/feedback/test_feedback.py`

## ac9cbd3 2026-11-11 Issue #1 pass: stable question numbers, readable diffs, honest progress

```text
- Question numbers never shift: follow-ups are numbered under the
  question they follow (1.1, 1.2, 1.1.1); `after:` takes such numbers.
  "Open before this one: 1.1" in the question bar when a follow-up lands
  above the question the user is on.
- Enter sends only from inside the open question; on an untouched
  question it takes the recommendation.
- Diffs: colours mixed in oklab (no drift to blue), the reading mono font
  at 0.875rem; the line-comment hint once per page. Mermaid follows the
  text size and loses its drop shadows.
- Plan: two-line step summaries, Expand all / Collapse all, impact as
  "new · step 3" (no letter legend), one "waiting" cue when a problem
  banner shows.
- Execution: "1 of 3 steps done · 1 skipped"; a skipped step strikes its
  title, not its status.
- README screenshots refreshed.
```

Files: `docs/adr/0006-one-question-at-a-time.md`, `docs/cli.md`, `docs/screenshots/bbqing.png`, `docs/screenshots/execution.png`, `docs/screenshots/plan.png`, `plugin/skills/bbq-me-grill/SKILL.md`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/static/app.js`, `src/bbq_me/platform/styles/app.css`, `src/bbq_me/slices/execution/templates/diff.html`, `src/bbq_me/slices/execution/templates/region.html`, `src/bbq_me/slices/grill/cli.py`, `src/bbq_me/slices/grill/core.py`, `src/bbq_me/slices/grill/service.py`, `src/bbq_me/slices/grill/templates/region.html`, `src/bbq_me/slices/grill/web.py`, `src/bbq_me/slices/plan/templates/region.html`, `tests/e2e/test_tour.py`, `tests/e2e/test_ui.py`, `tests/slices/grill/test_api.py`, `tests/slices/grill/test_core.py`, `tests/test_cli.py`

## 5efc673 2026-11-11 README: setup in three steps, screenshots, the formats agents write; 16px phone gutter

Files: `README.md`, `docs/screenshots/bbqing.png`, `docs/screenshots/execution.png`, `docs/screenshots/plan.png`, `src/bbq_me/platform/static/app.css`, `src/bbq_me/platform/templates/base.html`, `src/bbq_me/slices/session/templates/page.html`

## e872b44 2026-11-11 UI: BBQing instead of grilling

Files: `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/templates/macros.html`, `src/bbq_me/slices/grill/templates/adr.html`, `src/bbq_me/slices/grill/templates/region.html`, `src/bbq_me/slices/plan/templates/region.html`, `src/bbq_me/slices/session/templates/list.html`, `tests/e2e/test_tour.py`

## 527d7ad 2026-11-11 Rename agent-plan to bbq-me

```text
The app, CLI (`bbq-me`), Python package (`bbq_me`), environment
variables (`BBQ_ME_*`), data directory (`.bbq-me/`), config
(`.bbq-me.toml`, `[tool.bbq-me]`), cookie and browser storage keys,
devenv/nix module (`services.bbq-me`), database names and the Claude
Code plugin: skills `bbq-me` and `bbq-me-grill` (was grill-me-web).
GitHub URLs keep pointing at agent-planning-interface until the
repository is renamed.
```

Files: `.claude-plugin/marketplace.json`, `.gitattributes`, `.github/workflows/ci.yml`, `.gitignore`, `.impeccable/critique/2026-11-10T07-59-32Z__src-agent-plan-all-tabs.md`, `.impeccable/critique/2026-11-10T09-03-01Z__src-agent-plan-all-tabs.md`, `CLAUDE.md`, `PRODUCT.md`, `README.md`, `devenv.nix`, `docs/adr/0001-stack-and-distribution.md`, `docs/adr/0002-vertical-slices-functional-core.md`, `docs/adr/0004-markdown-first-cli-for-agents.md`, `docs/adr/0005-grill-plan-execute-workflow.md`, `docs/adr/0006-one-question-at-a-time.md`, `docs/cli.md`, `docs/events.md`, `flake.nix`, `nix/devenv-module.nix`, `plugin/.claude-plugin/plugin.json`, `plugin/skills/bbq-me-grill/SKILL.md`, `plugin/skills/bbq-me/SKILL.md`, `pyproject.toml`, `src/agent_plan/__init__.py`, `src/agent_plan/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/__init__.py`, `src/bbq_me/__main__.py`, `src/bbq_me/app.py`, `src/bbq_me/cli.py`, `src/bbq_me/kernel.py`, `src/bbq_me/locales/de/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/de/LC_MESSAGES/messages.po`, `src/bbq_me/locales/en/LC_MESSAGES/messages.mo`, `src/bbq_me/locales/en/LC_MESSAGES/messages.po`, `src/bbq_me/locales/messages.pot`, `src/bbq_me/platform/__init__.py`, `src/bbq_me/platform/cli.py`, `src/bbq_me/platform/config.py`, `src/bbq_me/platform/db/__init__.py`, `src/bbq_me/platform/db/migrate.py` and 112 more

## 2293138 2026-11-11 One thin bar, a Decisions tab, one way on, pause, visible done

```text
- The page header, session header and phase tabs collapse into one sticky
  2.75rem bar (title menu, parts as tabs, what waits, display menu); the
  parts are no longer framed, so a 14" screen holds a whole question.
- Parts: Grilling › Decisions › Plan › Execution | Comments. Checks on
  finished parts, a copper dot where the user is needed; ARIA tabs with
  ←/→, [ and ] anywhere, and the part in the URL hash.
- The ADR gets its own Decisions tab.
- Every finished part opens with the same "Next: <part> ]" bar; parts
  not reached yet point back to where the user is needed.
- Pause / Resume in the execution (execution.paused/resumed, session
  waits for "resume"); exec next/start/finish are refused while paused,
  `exec wait` (CLI-048) blocks until the user resumes.
- Done: a drawn check, "All done", "Done" in the bar, ✓ in the title.
- Dark theme a step lighter. ADR 0007.
```

Files: `CLAUDE.md`, `docs/adr/0007-one-bar-decisions-tab-pause.md`, `docs/cli.md`, `docs/events.md`, `plugin/skills/agent-plan/SKILL.md`, `src/agent_plan/locales/de/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/de/LC_MESSAGES/messages.po`, `src/agent_plan/locales/en/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/en/LC_MESSAGES/messages.po`, `src/agent_plan/locales/messages.pot`, `src/agent_plan/platform/static/app.css`, `src/agent_plan/platform/static/app.js`, `src/agent_plan/platform/styles/app.css`, `src/agent_plan/platform/templates/base.html`, `src/agent_plan/platform/templates/macros.html`, `src/agent_plan/slices/execution/cli.py`, `src/agent_plan/slices/execution/core.py`, `src/agent_plan/slices/execution/migrations/0002_pause.sql`, `src/agent_plan/slices/execution/queries.sql`, `src/agent_plan/slices/execution/service.py`, `src/agent_plan/slices/execution/templates/region.html`, `src/agent_plan/slices/execution/web.py`, `src/agent_plan/slices/grill/templates/adr.html`, `src/agent_plan/slices/grill/templates/region.html`, `src/agent_plan/slices/grill/web.py`, `src/agent_plan/slices/plan/templates/region.html`, `src/agent_plan/slices/session/core.py`, `src/agent_plan/slices/session/templates/header.html`, `src/agent_plan/slices/session/templates/page.html`, `tests/e2e/test_tour.py`, `tests/e2e/test_ui.py`, `tests/slices/execution/test_api.py`, `tests/slices/execution/test_core.py`, `tests/slices/grill/test_api.py`, `tests/slices/plan/test_api.py`

## 523af36 2026-11-11 Grill questions carry background and sources on demand

```text
A question may add `### Context` (trade-offs, tables, excerpts) and
`### Sources` (links, repo paths). The UI folds both into a
"Background & sources" disclosure that live refreshes keep open; web
links open in a new tab. The grill skill asks for context on every
non-trivial question and real sources only.
```

Files: `docs/adr/0006-one-question-at-a-time.md`, `plugin/skills/grill-me-web/SKILL.md`, `src/agent_plan/locales/de/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/de/LC_MESSAGES/messages.po`, `src/agent_plan/locales/en/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/en/LC_MESSAGES/messages.po`, `src/agent_plan/locales/messages.pot`, `src/agent_plan/platform/static/app.css`, `src/agent_plan/platform/static/app.js`, `src/agent_plan/platform/web.py`, `src/agent_plan/slices/grill/core.py`, `src/agent_plan/slices/grill/migrations/0003_question_context.sql`, `src/agent_plan/slices/grill/queries.sql`, `src/agent_plan/slices/grill/templates/region.html`, `src/agent_plan/slices/grill/web.py`, `tests/slices/grill/test_api.py`, `tests/slices/grill/test_core.py`

## 961a0a3 2026-11-10 Grill one question at a time with streaming answers; reading comfort

```text
ADR 0006 (replaces the grill part of 0005):
- One question open at a time (exclusive <details> accordion); a sticky bar
  says "Question 3 of 7 · 2 answered · 5 open" with one segment per question.
- Each answer is sent on its own (keys 1-9 pick, Enter sends; drafts are
  saved but not shown to the agent). `grill wait` returns as soon as there are
  unread answers, each with its context, plus what is still open.
- `grill ask` works while questions are open; `after: N` / `--after N` places
  follow-ups right after question N. The open question survives live
  refreshes (regions carry [data-carry] state), so follow-ups never move the
  user; "after:<id>" keeps a send and its racing refresh in agreement.
- Session "waiting for your answers" follows the open count.

Reading comfort (PRODUCT.md): Atkinson Hyperlegible Next/Mono vendored, 17px
base with an S/M/L text-size switch, softer light/dark contrast, prose at full
size, text-sm as the floor, bigger buttons; tabs mark finished phases.

impeccable critique: 21 -> 27/40 (.impeccable/critique/); remaining findings
go into a GitHub issue.
```

Files: `.impeccable/critique/2026-11-10T09-03-01Z__src-agent-plan-all-tabs.md`, `CLAUDE.md`, `PRODUCT.md`, `README.md`, `docs/adr/0005-grill-plan-execute-workflow.md`, `docs/adr/0006-one-question-at-a-time.md`, `docs/cli.md`, `docs/events.md`, `plugin/skills/agent-plan/SKILL.md`, `plugin/skills/grill-me-web/SKILL.md`, `src/agent_plan/locales/de/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/de/LC_MESSAGES/messages.po`, `src/agent_plan/locales/en/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/en/LC_MESSAGES/messages.po`, `src/agent_plan/locales/messages.pot`, `src/agent_plan/platform/static/app.css`, `src/agent_plan/platform/static/app.js`, `src/agent_plan/platform/static/vendor/fonts/LICENSE-atkinson-hyperlegible-mono`, `src/agent_plan/platform/static/vendor/fonts/LICENSE-atkinson-hyperlegible-next`, `src/agent_plan/platform/static/vendor/fonts/atkinson-hyperlegible-mono-latin-wght-normal.woff2`, `src/agent_plan/platform/static/vendor/fonts/atkinson-hyperlegible-next-latin-wght-italic.woff2`, `src/agent_plan/platform/static/vendor/fonts/atkinson-hyperlegible-next-latin-wght-normal.woff2`, `src/agent_plan/platform/styles/app.css`, `src/agent_plan/platform/templates/base.html`, `src/agent_plan/slices/execution/templates/diff.html`, `src/agent_plan/slices/execution/templates/region.html`, `src/agent_plan/slices/feedback/templates/form.html`, `src/agent_plan/slices/feedback/templates/thread.html`, `src/agent_plan/slices/grill/cli.py`, `src/agent_plan/slices/grill/core.py`, `src/agent_plan/slices/grill/migrations/0002_one_question_at_a_time.sql`, `src/agent_plan/slices/grill/queries.sql`, `src/agent_plan/slices/grill/service.py`, `src/agent_plan/slices/grill/store.py`, `src/agent_plan/slices/grill/templates/region.html`, `src/agent_plan/slices/grill/web.py`, `src/agent_plan/slices/plan/templates/region.html`, `src/agent_plan/slices/session/core.py`, `src/agent_plan/slices/session/service.py`, `src/agent_plan/slices/session/templates/header.html` and 9 more

## 58b4f58 2026-11-10 UI review, improve and delight pass on every tab (impeccable)

```text
Critique 21/40 (snapshot in .impeccable/critique/) -> fixes:

- Own themes plan-light/plan-dark: restrained ink-blue primary, copper accent
  only for "waiting for you", same shape in both; syntax and diff colours from
  theme tokens (light-dark()), replacing the invert filter that broke dark
  diffs and the github highlight stylesheets.
- Glanceable state: the session projects waiting_for (answers/approval) from
  grill/plan events; list, header, tab dots and the browser title show it.
- Grill: no nested cards, notes behind "Add a note", "Let the agent decide",
  accept/send together in a sticky bar, saved ticks, inline Markdown titles.
- Plan: meta line instead of badge soup, keyboard reordering (handle + arrows,
  Earlier/Later), "Fix the order" from a stable topological sort, approval
  with its scope and a confirmation, frozen state, change letters with legend,
  Mermaid drawn when its tab opens and in theme colours.
- Execution: status said once, quieter actions, one-column diffs for new
  files and phones, focusable line numbers, closing recap.
- Comments: no side stripe, clearer resolve/seen state and copy.
- Inline SVG icons instead of emoji; reduced motion honoured; German updated.
- tests/e2e/test_tour.py: screenshots of every tab in every state (light,
  dark, phone), optionally with impeccable's browser detector.
```

Files: `.impeccable/critique/2026-11-10T07-59-32Z__src-agent-plan-all-tabs.md`, `CLAUDE.md`, `docs/events.md`, `src/agent_plan/locales/de/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/de/LC_MESSAGES/messages.po`, `src/agent_plan/locales/en/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/en/LC_MESSAGES/messages.po`, `src/agent_plan/locales/messages.pot`, `src/agent_plan/platform/static/app.css`, `src/agent_plan/platform/static/app.js`, `src/agent_plan/platform/static/vendor/highlight/github-dark.min.css`, `src/agent_plan/platform/static/vendor/highlight/github.min.css`, `src/agent_plan/platform/styles/app.css`, `src/agent_plan/platform/templates/base.html`, `src/agent_plan/platform/templates/macros.html`, `src/agent_plan/platform/web.py`, `src/agent_plan/slices/execution/templates/diff.html`, `src/agent_plan/slices/execution/templates/region.html`, `src/agent_plan/slices/feedback/templates/form.html`, `src/agent_plan/slices/feedback/templates/region.html`, `src/agent_plan/slices/feedback/templates/saved.html`, `src/agent_plan/slices/feedback/templates/thread.html`, `src/agent_plan/slices/grill/templates/region.html`, `src/agent_plan/slices/plan/core.py`, `src/agent_plan/slices/plan/templates/region.html`, `src/agent_plan/slices/plan/web.py`, `src/agent_plan/slices/session/core.py`, `src/agent_plan/slices/session/migrations/0002_add_waiting_for.sql`, `src/agent_plan/slices/session/queries.sql`, `src/agent_plan/slices/session/service.py`, `src/agent_plan/slices/session/store.py`, `src/agent_plan/slices/session/templates/header.html`, `src/agent_plan/slices/session/templates/list.html`, `src/agent_plan/slices/session/templates/page.html`, `src/agent_plan/slices/session/web.py`, `tests/e2e/test_tour.py`, `tests/e2e/test_ui.py`, `tests/slices/plan/test_api.py`, `tests/slices/plan/test_core.py`, `tests/slices/session/test_api.py` and 3 more

## 1e975ea 2026-11-10 Vendor the impeccable design skill; PRODUCT.md; devenv test fixes

```text
- .claude/skills/impeccable copied from universal-uebersetzer, with its pinned
  CLI (nix/impeccable-cli.nix) and Node in the dev shell.
- PRODUCT.md: users, personality and principles from the impeccable init
  interview (product register; calm, precise, trustworthy; WCAG AA).
- The Postgres test DSN uses PGHOST (devenv's short socket path), and check
  creates the test database when an existing data directory skipped
  initialDatabases.
```

Files: `.claude/skills/impeccable/SKILL.md`, `.claude/skills/impeccable/reference/adapt.md`, `.claude/skills/impeccable/reference/animate.md`, `.claude/skills/impeccable/reference/audit.md`, `.claude/skills/impeccable/reference/bolder.md`, `.claude/skills/impeccable/reference/brand.md`, `.claude/skills/impeccable/reference/clarify.md`, `.claude/skills/impeccable/reference/codex.md`, `.claude/skills/impeccable/reference/colorize.md`, `.claude/skills/impeccable/reference/craft.md`, `.claude/skills/impeccable/reference/critique.md`, `.claude/skills/impeccable/reference/delight.md`, `.claude/skills/impeccable/reference/distill.md`, `.claude/skills/impeccable/reference/document.md`, `.claude/skills/impeccable/reference/extract.md`, `.claude/skills/impeccable/reference/harden.md`, `.claude/skills/impeccable/reference/hooks.md`, `.claude/skills/impeccable/reference/init.md`, `.claude/skills/impeccable/reference/interaction-design.md`, `.claude/skills/impeccable/reference/layout.md`, `.claude/skills/impeccable/reference/live.md`, `.claude/skills/impeccable/reference/onboard.md`, `.claude/skills/impeccable/reference/optimize.md`, `.claude/skills/impeccable/reference/overdrive.md`, `.claude/skills/impeccable/reference/polish.md`, `.claude/skills/impeccable/reference/product.md`, `.claude/skills/impeccable/reference/quieter.md`, `.claude/skills/impeccable/reference/shape.md`, `.claude/skills/impeccable/reference/typeset.md`, `.claude/skills/impeccable/scripts/command-metadata.json`, `.claude/skills/impeccable/scripts/context-signals.mjs`, `.claude/skills/impeccable/scripts/context.mjs`, `.claude/skills/impeccable/scripts/critique-storage.mjs`, `.claude/skills/impeccable/scripts/detect-csp.mjs`, `.claude/skills/impeccable/scripts/detect.mjs`, `.claude/skills/impeccable/scripts/detector/browser/injected/index.mjs`, `.claude/skills/impeccable/scripts/detector/cli/main.mjs`, `.claude/skills/impeccable/scripts/detector/detect-antipatterns-browser.js`, `.claude/skills/impeccable/scripts/detector/detect-antipatterns.mjs`, `.claude/skills/impeccable/scripts/detector/engines/browser/detect-url.mjs` and 55 more

## bfea9dd 2026-11-10 Claude Code plugin, CLI tests, HTML auth errors

```text
- plugin/: skills `agent-plan` (whole workflow) and `grill-me-web`
  (rounds of questions with recommendations, ADR); the repository is
  its marketplace
- CLI tests against a live server: Markdown output and exit codes
- Unauthenticated UI requests get an HTML hint instead of JSON
```

Files: `.claude-plugin/marketplace.json`, `CLAUDE.md`, `README.md`, `plugin/.claude-plugin/plugin.json`, `plugin/skills/agent-plan/SKILL.md`, `plugin/skills/grill-me-web/SKILL.md`, `src/agent_plan/app.py`, `tests/slices/session/test_api.py`, `tests/test_cli.py`

## 39978e7 2026-11-10 Browser tests and UI fixes from them

```text
- Playwright E2E test of grill -> plan (drag & drop, order problem,
  approval) -> execution (live diff, line comment), with screenshots
- Execution: full-width timeline, CSS-only commit toggles that do not
  clip wide diffs and survive morph swaps
- SSE streams resume from the event id a page was rendered at
- Mermaid render races with live refreshes are tolerated
- Plan cards: no duplicated summary when open, clearer badges
```

Files: `src/agent_plan/locales/de/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/de/LC_MESSAGES/messages.po`, `src/agent_plan/locales/en/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/en/LC_MESSAGES/messages.po`, `src/agent_plan/platform/routes.py`, `src/agent_plan/platform/static/app.css`, `src/agent_plan/platform/static/app.js`, `src/agent_plan/platform/styles/app.css`, `src/agent_plan/slices/execution/templates/region.html`, `src/agent_plan/slices/plan/templates/region.html`, `src/agent_plan/slices/session/templates/list.html`, `src/agent_plan/slices/session/templates/page.html`, `src/agent_plan/slices/session/web.py`, `tests/e2e/__init__.py`, `tests/e2e/test_ui.py`

## 590ccf2 2026-11-10 Execution slice; CI only on release tags

```text
- Execution: approved-plan snapshot, step status, commits linked via
  `agent-plan exec commit` or `Plan-Step:` trailers (background scan),
  live diffs with diff2html, comments on commits and single diff lines
- Feedback threads by target prefix (all line comments of a commit)
- GitHub Actions now run only on `v*` tags as a release guardrail;
  everyday work is checked locally with `devenv test`
- git hooks skip vendored, compiled and lock files; nixfmt applied
```

Files: `.github/workflows/ci.yml`, `CLAUDE.md`, `devenv.nix`, `pyproject.toml`, `src/agent_plan/app.py`, `src/agent_plan/cli.py`, `src/agent_plan/locales/de/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/de/LC_MESSAGES/messages.po`, `src/agent_plan/locales/en/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/en/LC_MESSAGES/messages.po`, `src/agent_plan/locales/messages.pot`, `src/agent_plan/platform/slice.py`, `src/agent_plan/platform/static/app.css`, `src/agent_plan/slices/execution/__init__.py`, `src/agent_plan/slices/execution/cli.py`, `src/agent_plan/slices/execution/core.py`, `src/agent_plan/slices/execution/git.py`, `src/agent_plan/slices/execution/migrations/0001_create_execution.sql`, `src/agent_plan/slices/execution/queries.sql`, `src/agent_plan/slices/execution/service.py`, `src/agent_plan/slices/execution/store.py`, `src/agent_plan/slices/execution/templates/diff.html`, `src/agent_plan/slices/execution/templates/region.html`, `src/agent_plan/slices/execution/web.py`, `src/agent_plan/slices/feedback/queries.sql`, `src/agent_plan/slices/feedback/service.py`, `src/agent_plan/slices/feedback/store.py`, `src/agent_plan/slices/feedback/web.py`, `tests/slices/execution/__init__.py`, `tests/slices/execution/test_api.py`, `tests/slices/execution/test_core.py`

## 8d413d3 2026-11-10 Foundation: platform, sessions, grilling, planning and feedback

```text
- devenv (Python 3.14, uv, Tailwind v4, Postgres, Playwright browsers,
  git hooks), flake with uv2nix and a devenv module for other projects
- Vendored, hash-locked front-end assets (htmx 4 + SSE, daisyUI 5,
  diff2html, highlight.js, Mermaid, SortableJS) and a committed CSS build
- Platform: pure-SQL database port with SQLite and Postgres adapters,
  per-slice migrations, event outbox with same-transaction handlers,
  change feed for SSE and blocking CLI waits, i18n (en, de)
- Slices: session, grill, plan, feedback, each with a functional core,
  SQL store, Markdown/JSON API, htmx UI and Typer commands
- import-linter contracts for slice independence and pure cores
- ADRs 0001-0005, CLI spec, event contracts; CI workflow
```

Files: `.gitattributes`, `.github/workflows/ci.yml`, `.gitignore`, `.python-version`, `CLAUDE.md`, `LICENSE`, `README.md`, `babel.cfg`, `devenv.lock`, `devenv.nix`, `devenv.yaml`, `docs/adr/0001-stack-and-distribution.md`, `docs/adr/0002-vertical-slices-functional-core.md`, `docs/adr/0003-pure-sql-pluggable-database-event-outbox.md`, `docs/adr/0004-markdown-first-cli-for-agents.md`, `docs/adr/0005-grill-plan-execute-workflow.md`, `docs/cli.md`, `docs/events.md`, `flake.lock`, `flake.nix`, `nix/devenv-module.nix`, `pyproject.toml`, `src/agent_plan/__init__.py`, `src/agent_plan/__main__.py`, `src/agent_plan/app.py`, `src/agent_plan/cli.py`, `src/agent_plan/kernel.py`, `src/agent_plan/locales/de/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/de/LC_MESSAGES/messages.po`, `src/agent_plan/locales/en/LC_MESSAGES/messages.mo`, `src/agent_plan/locales/en/LC_MESSAGES/messages.po`, `src/agent_plan/locales/messages.pot`, `src/agent_plan/platform/__init__.py`, `src/agent_plan/platform/cli.py`, `src/agent_plan/platform/config.py`, `src/agent_plan/platform/db/__init__.py`, `src/agent_plan/platform/db/migrate.py`, `src/agent_plan/platform/db/port.py`, `src/agent_plan/platform/db/postgres.py`, `src/agent_plan/platform/db/queries.py` and 97 more
