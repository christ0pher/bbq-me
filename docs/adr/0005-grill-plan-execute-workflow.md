# 0005: The grill → plan → execute workflow

## Status

Accepted (2026-11-10)

## Context and Problem Statement

What exactly happens in each phase, what can the user do in the UI, and what does
the agent see?

## Decision Outcome

**Sessions** are started explicitly (`bbq-me session start`, or in the UI)
and move one way: `grill → plan → execute → done` (`--skip-grill` starts at
`plan`). The Claude Code session id is stored when available.

**Grill** (slice `grill`) — superseded by [0006](0006-one-question-at-a-time.md): one question at a time, answers stream to the agent.
- The agent sends *rounds* of questions as Markdown (`bbq-me grill grammar`):
  free text, single choice or multiple choice, each optionally with the agent's
  recommended answer and a one-line why. One open round at a time.
- The user answers in the UI (drafts are saved as they type), can accept all
  recommendations at once or answer "you decide", and submits the round.
- `bbq-me grill wait` blocks until the round is submitted and prints the
  answers.
- The agent writes the ADR itself (MADR, into the configured `adr_dir`) and
  registers it with `bbq-me grill done --adr <path>`; the UI renders it and
  the user comments on it.

**Plan** (slice `plan`)
- The agent submits the whole plan as Markdown (`bbq-me plan grammar`):
  steps with stable keys, dependencies, risk, effort, expected file impact and
  free tabs (details, examples with ```diff snippets, tests …). Every submission
  is a revision.
- The UI shows collapsed step cards (expand for tabs), a Mermaid dependency
  graph and the files the plan touches. The user comments on steps or the plan,
  drags steps into another order and marks steps "skip"; these create a user
  revision (consecutive user edits extend it). Revisions can be compared.
- An order that puts a step before one of its dependencies (or keeps a step
  whose dependency is skipped) is allowed but flagged, and blocks approval.
- `bbq-me plan wait` returns when the user approves, changes the plan or
  comments. The user approves with a button; approval freezes the revision and
  `plan.approved` hands a snapshot to the execution.

**Execute** (slice `execution`)
- The agent links commits to steps: `bbq-me exec commit <key> <sha>`, or a
  `Plan-Step: <key>` trailer, which the server picks up from the session branch.
  A step may have several commits.
- The UI shows each step's commits with message and diff (diff2html), live. The
  user comments on a step, a commit or a single diff line.
- `bbq-me exec finish` ends the session.

**Feedback** (slice `feedback`) owns all comments. The agent reads unread ones
with `bbq-me feedback` (marks them read), replies and resolves threads.

### Consequences

- The agent always works from one approved, frozen plan revision; later plan
  changes need a new session (or a future "reopen plan").
- Everything the user does is an event, so `bbq-me watch` can run in the
  background and report it.
