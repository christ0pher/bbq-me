# 0010: The user reviews the ADR before the plan; margin comments fold away

## Status

Accepted (2026-11-21). Changes [0005](0005-grill-plan-execute-workflow.md) (`grill done`
no longer opens the plan phase) and extends [0009](0009-execution-focus-and-adr-document.md).

## Context and Problem Statement

`bbq-me grill done` moved the session straight to the plan phase. The agent went on
planning while the user was still reading the decision record, so a comment on the
ADR reached an agent that had already built a plan on it. And a long thread in the
ADR's right margin covered the margin for the lines below it, with no way to put it
aside.

## Decision Outcome

- **ADR review.** `grill done` registers the ADR and keeps the session in the grill
  phase, waiting for the user's review (`waiting_for: adr`; the Decisions tab is
  marked and opens on load). The Decisions tab shows a copper bar, "Your review of
  the decision record", with **Approve, plan next**. Approval emits
  `grill.adr_approved`, which moves the session to the plan phase.
  - The agent waits with `bbq-me grill wait` (CLI-022): once the ADR is registered
    and no question is open, it returns when the user comments on the ADR (a few
    comments in a row are one answer) or approves it. After a comment the agent
    rewrites the file, runs `grill revise` (which asks the user to look again) and
    waits again.
  - `plan submit` stays refused until then. A second `grill done` is refused; the
    agent revises instead. Follow-up questions are still possible during the review.
- **Folding margin comments.** The comments beside a line sit in a `<details>`:
  "Collapse" folds them to a small "Comments" tab, which opens them again. Live
  refreshes keep the reader's choice (`data-keep-open`); a link from the Comments
  tab opens them.

## Consequences

- Good: the plan builds on a record the user agreed to; comments on it arrive
  while they can still change the plan's basis.
- Bad: one more stop for the user in every session. Approval is one click, and
  the agent may explore the code while it waits.
- The fold state lives only in the page; a reload shows all comments open.
