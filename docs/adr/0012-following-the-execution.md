# 0012: Following the execution: what is in review, how far the files are, a larger view

## Status

Accepted (2026-11-26).

## Context and Problem Statement

The execution page shows one step in full beside the list of steps (ADR 0009).
Three things were hard to see on it (issues #2, #3, #4):

- A step waiting for the user's review at its gate (ADR 0008) sat among the
  done steps, told apart only by a line of text.
- The plan names the files each step changes, but the page said nothing about
  them until a commit arrived, and then only as a diff. Between "the agent is
  working on this step" and the commit there was no sense of progress, and
  nothing compared what was changed with what was planned.
- A diff had the width of the step's card: side by side only on very wide
  screens, and long lines scrolled.

## Decision Outcome

- **In review.** The step the agent waits at leaves Done for its own section,
  "In review": first in the list, in the copper of "waiting for you", with its
  own mark. It is not a new status: the step is done and the execution is
  paused after it (`core.in_review`); "Reviewed, go on" moves it to Done. The
  agent's `exec status` calls it `in review`.
- **File progress.** Every file the plan names for a step is in one of three
  states, derived from git, never reported by hand:
  - *planned*: nothing yet;
  - *being changed*: the file has uncommitted changes in the working tree, and
    its step is the one at work (in progress, or next to start: an agent that
    edits before it says `exec start` is still seen);
  - *changed*: a commit linked to the step changes it.

  A linked commit keeps the paths it changes (`exec_commits.files`, from
  `git show --name-status`; older commits get them from their stored diff when
  the server starts). The server at the session's home reads the working tree
  with every trailer scan (`git --no-optional-locks status`, so it never
  competes with the agent for the index lock) and keeps the planned files of
  the step at work that are dirty (`exec_sessions.changing`). Only a change of
  that list is an event (`execution.files_changing`), so the feed is not
  flooded while the agent types. A plan path matches a file by name, as a
  directory (`src/auth/`), as a pattern (`tests/*.py`) or by either side of a
  rename (`old.py -> new.py`).

  The step in focus lists its files with their state and a small bar; files
  its commits changed that the plan did not name are listed apart ("Changed,
  but not in the plan"), without alarm. The step's row says "2 of 5 files"
  while it is at work. Above the list one bar says how far the whole execution
  is: finished steps, plus the share of its files the step at work has touched
  (never a whole step: a step is finished when the agent says so). The agent
  reads the same comparison in `exec status` (`files: 2/4 planned files
  changed; not yet: …; uncommitted: …; not in the plan: …`).
- **A larger view.** "Larger view" on a commit opens its changes in a dialog
  that takes nearly the whole window: the same diff (side by side where lines
  change), line comments and threads. The dialog is a generic widget
  (`[data-open-wide]`, `#wide-dialog`); the comment dialog opens on top of it.

## Consequences

- Good: progress is visible before the first commit of a step, and a step that
  drifts from its plan (files never touched, files nobody planned) shows it to
  the user and to the agent.
- Uncommitted changes that were in the working tree before the step began
  count as "being changed" when the plan names those files. Files the plan
  does not name show up only once they are committed.
- Only the server at the session's home sees the working tree (ADR 0011);
  other servers show what it stored.
- A plan without `### Changes` has no file progress; the bar then counts steps
  only.
