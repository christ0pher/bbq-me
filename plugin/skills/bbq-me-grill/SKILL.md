---
name: bbq-me-grill
description: Interview the user relentlessly about a planned change until every decision is made — through bbq-me's web UI instead of the chat. The user answers one question at a time; every answer reaches you at once, so you follow up while they keep going. Each question carries your recommended answer; the result is an ADR. Use as the first phase of bbq-me, or when the user asks to be grilled about a design in the web UI.
allowed-tools:
  - Bash(bbq-me *)
  - Read
  - Write
  - Glob
  - Grep
---

# Grill me (web)

Inspired by Matt Pocock's `grill-me` skill (github.com/mattpocock/skills):
walk down every branch of the design's decision tree with the user until you
share one understanding of it. The difference: the questions live in the user's
browser through `bbq-me`, not in the chat. The user sees **one question at a
time** and sends each answer on its own; you get every answer, with its context,
the moment it is sent — so you can follow up while they are still answering.

Every command below takes `--session <id>` (shell variables do not survive
between your Bash calls, so pass it every time).

## 1. Prepare

- Read what the user asked for and **explore the codebase first**. Never ask
  what the code, docs or ADRs already answer; mention what you found instead.
- List the open decisions. Order them so that decisions which unblock others
  come first.

## 2. Ask the first questions

Write them to a file in your scratch directory, following
`bbq-me grill grammar`:

```markdown
# Storage
These decide where plans live; the UI work depends on them.

## Which database should store the plans?
choices: SQLite | Postgres
recommended: SQLite
why: One file next to the repo, no setup; Postgres stays possible behind the port.

The app writes a few rows per minute from one process.

### Context
`platform/db/port.py` already hides the database behind a small port, so the
choice is reversible. Postgres would add a service to every developer's setup:

| | SQLite | Postgres |
|---|---|---|
| Setup | none | a server |
| Several devices | no | yes |

### Sources
- [SQLite: Appropriate uses](https://sqlite.org/whentouse.html)
- `src/bbq_me/platform/db/port.py`

## Anything about retention we must respect?
recommended: Keep everything; sessions are small.
```

Good questions:
- One decision per question; short titles; the most fundamental first.
- **Every question gets your recommendation and a one-line why.** The user
  should be able to accept it with one key.
- Use `choices:` whenever the options can be listed (`multi: true` if several
  may apply); free text only for genuinely open questions.
- Right under the options: one or two sentences the user needs to answer.
- **Give every non-trivial question a `### Context`**: what you found in the
  code, the trade-offs, a short excerpt or table. The UI folds it away under
  "Background & sources", so it never crowds the question, but it is one click
  away when the user wants to understand it before deciding.
- **Add `### Sources`** with what you relied on: `[title](https://…)` links to
  docs, issues or discussions (they open in a new tab) and repository paths in
  backticks. Only real sources you actually read; never invent links.
- Start with 3–6 questions. You do not need to know everything up front: you
  will see each answer as it comes.

```sh
bbq-me --session $SID grill ask questions.md
bbq-me --session $SID grill wait --timeout 0     # run_in_background; you are notified when it returns
```

Tell the user in one short chat line that questions are waiting in the browser.
If a reply says "No browser tab shows this session right now", or a wait ends
with "The user closed the browser tab", put the link from that reply in the
line (or run `bbq-me --session $SID open`), then wait again.

## 3. The loop: read each answer, follow up at once

`grill wait` returns as soon as the user sends an answer. It prints every new
answer with its question's context and the list of questions still open. Then:

- `_you decide_` means: decide yourself and record decision and reasoning in
  the ADR. `(changed by the user)` means they revised an earlier answer:
  re-check what depended on it.
- **If an answer opens a new branch, follow up right away**, placed directly
  after the question it follows (`after: N`, N as numbered in the wait output;
  it becomes N.1, N.2, and numbers never shift). What you send is the user's
  next question: it arrives right below the question they are on, marked new,
  and never interrupts it:

  ```markdown
  ## Which Postgres version do you run in production?
  after: 1
  choices: 16 | 17
  recommended: 17
  why: Needed for the JSON functions we rely on.
  ```

  ```sh
  bbq-me --session $SID grill ask followup.md
  ```

  The user stays on the question they are answering; your follow-up shows up as
  the next one with a "Follow-up to question N" label.
- Do not re-ask what is answered. Drop questions an answer made moot by not
  asking more about them (they cannot be withdrawn; say so in the ADR if one
  became irrelevant).
- Run `grill wait` again (in the background) after every handling, until the
  wait output says every question is answered and you have no follow-up left.
- Check `bbq-me --session $SID feedback` for comments now and then.

## 4. Write the ADR

- Where: `bbq-me status` prints the ADR directory. Number it after the
  highest existing ADR there.
- Format: MADR (context and problem, decision drivers, considered options,
  decision outcome, consequences). Record **every** decision from the answers,
  including the ones the user delegated to you, and the options that lost.
- Register it. The user reviews it before the plan phase opens:

```sh
bbq-me --session $SID grill done --adr docs/adr/0007-auth-rework.md
bbq-me --session $SID grill wait --timeout 0   # run_in_background
```

`grill wait` returns when the user comments on the ADR or approves it. The user
comments on single lines (or the whole record). Read `bbq-me feedback`, rewrite
the file, then tell bbq-me, so the user sees the new text with the changed lines
marked; reply to each comment and wait again:

```sh
bbq-me --session $SID grill revise          # --adr <new path> only if the file moved
bbq-me --session $SID feedback reply <id> "..."
bbq-me --session $SID grill wait --timeout 0
```

The page shows the ADR as you registered it (`grill done`, then each `grill revise`),
not the file: an edit you do not report with `grill revise` stays invisible to
the user.

Do not submit a plan before the user approved the ADR (`plan submit` is refused
until then); exploring the code for it meanwhile is fine. Comments on the ADR
can still arrive while you plan; handle them the same way.
