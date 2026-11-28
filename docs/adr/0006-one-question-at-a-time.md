# 0006: One question at a time, answers stream to the agent

## Status

Accepted (2026-11-10). Replaces the "Grill" part of
[0005](0005-grill-plan-execute-workflow.md): rounds are no longer submitted as a whole.

## Context and Problem Statement

The goal of bbq-me is to get the conversation out of the terminal. A round
that shows every question with every option at once reads like a long terminal
transcript, and the agent learns nothing until the whole round is submitted, so
it cannot follow up on an answer while the user is still answering. People do
this many times a day; it has to be calm, legible and fast.

## Decision Drivers

- Always clear where you are and how many questions there are.
- An answer reaches the agent with its context the moment it is given.
- Follow-up questions appear where they belong, without pulling the user away.
- Keyboard first; large, legible text; no lost input on live refreshes.

## Considered Options

- Answer flow: send per question · auto-send on choice click · batch per round.
- Follow-ups: inserted after the question they follow · always appended.

## Decision Outcome

- **One question in focus, always in the same place.** Only the question the
  user is on is shown in full, as the card at the top left. Beside it (below it
  on narrow screens) is the one list of questions, which is also where the user
  sees where they are: **Open** (the current question, highlighted, then the
  rest with the newest batch first) and **Answered** (the most recently sent
  first; in the questions' order once the grilling is over, when it is a
  record), each with its count. A question the agent sends arrives right below
  the current one, marked new, and moves the others down; it never takes the
  focus from the question being answered. The row after the current one is what
  opens after sending. A click on a row (or J / K, then Enter) brings that
  question into focus. There is no separate "Question 3 of 7" bar: the list says it.
- **Send per question.** Keys 1–9 pick a choice, Enter sends (⌘/Ctrl+Enter from a
  text field). Picks and notes are saved as drafts (the agent does not see
  drafts). Sending emits `grill.answered`; the head of "Up next" comes into focus.
  "Send the recommendation" and "Accept the recommendations for N open
  questions" remain one-click paths. A sent answer can be changed and sent again;
  the agent sees it marked as changed.
- **Answers stream.** `bbq-me grill wait` returns as soon as there are sent
  answers the agent has not read, each with its context (choices, the
  recommendation, note), plus what is still open; it marks them read.
- **Questions can be added any time** (`bbq-me grill ask` no longer waits for
  a round to close). `after: N` (per question, or `--after N`) inserts a
  follow-up right after question N (and its earlier follow-ups); questions are
  ordered by a sort key. Numbers never shift: a follow-up to 3 is 3.1, to 3.1 is
  3.1.1. The question the user is on stays in focus across live refreshes (the
  region carries it), so a new question never moves the user.
- **Context on demand.** A question may carry `### Context` (background, trade-offs,
  excerpts) and `### Sources` (links and repository paths the agent used). The UI
  folds them under "Background & sources" below the question; links to the web
  open in a new tab, and the open/closed state survives live refreshes.
- `grill done` needs every question answered.

Rounds remain only as batches (their title and intro are shown with their
first question).

### Consequences

- The agent works in a loop (ask → wait → follow up → wait) instead of waiting
  for whole rounds; the `bbq-me-grill` skill describes that loop.
- `grill.round_submitted` is no longer emitted; the session's "waiting for your
  answers" follows the `open` count on `grill.round_asked` / `grill.answered`.
