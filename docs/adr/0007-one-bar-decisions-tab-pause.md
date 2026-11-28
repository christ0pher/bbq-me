# 0007: One thin bar, a Decisions tab, one way on, and a pause

## Status

Accepted (2026-11-11).

## Context and Problem Statement

On a 14" laptop the page header, the session header and the phase tabs took
about a fifth of the screen, so every part needed scrolling. The decision record
hid at the end of the grilling. Each part moved on differently ("Follow the
execution", "Go to the plan", nothing at all). Once the agent was executing, the
user could comment but not stop it, so comments raced the next commits. People
use this many times a day: navigation has to be the same everywhere and the
screen has to belong to the content.

## Decision Outcome

- **One sticky bar** (2.75rem): app name, the session title (a menu with repo,
  branch and id), the parts as tabs, what waits for the user, and one display
  menu (text size, theme, language). On narrow screens the tabs take a second row.
- **Parts as tabs**: Grilling › Decisions › Plan › Execution | Comments. A
  finished part carries a green check, the part waiting for the user a copper
  dot, the part the agent is in is bold, the shown part is underlined. WAI-ARIA
  tabs: ←/→ in the tab list, `[` and `]` anywhere outside text fields, and the
  shown part is in the URL (`#plan`).
- **The plan has its own sticky bar** (title, revision, Comment, Approve) with a
  **Steps | Graph** switch: the steps are the same one-at-a-time cards as the
  questions (J / K / O), the graph view shows the dependency DAG and the files
  the plan touches.
- **Decisions** is its own tab: the ADR the grilling ended with, with its comments.
- **One way on**: a finished part opens with the same bar: a check, one line on
  what is settled, and "Next: <part> ]". Parts that are not there yet say so and
  point back to where the user is needed.
- **Pause**: the user pauses the execution (`execution.paused`), the session
  waits for them (`waiting_for: resume`). The agent finishes and links the commit
  it is on, but `exec next`, `exec start` and `exec finish` are refused with a
  pointer to the comments and to `exec wait`, which returns when the user
  resumes (`execution.resumed`). ADR 0008 adds review gates: the same pause,
  set off by finishing a step the user marked in the plan.
- **Done is visible**: a drawn check and "All done" in the execution, "Done" in
  the bar, every part checked, and a ✓ in the browser title.
- **Dark theme a step lighter** (surfaces at 25–28.5% lightness instead of
  19.5–23%): less heaviness over a day of reading.

- **A part the agent is working on says so.** Every part has three states
  besides its content: not there yet (points back to where the user is needed),
  the agent is at work (animated dots and one sentence: preparing the first
  question, writing the decision record, writing the plan), and done. The
  execution names what it waits for in one line: the agent is about to start
  step N, works on step N, is blocked at step N, or closes the session. Regions
  also refresh on `session-changed`, so an open tab turns from "not yet" into
  "the agent is at work" the moment the phase changes.
- **Nothing is said twice.** One marker per tab (the copper dot where the user
  is needed, otherwise "now" on the agent's part); the revision is named by the
  revision picker, not again by the meta line and the Approve button; an open
  step does not repeat its dependencies and files in its summary row; the
  execution has one status sentence and one line of numbers above the timeline
  and no second progress bar, and writes a status word only where the dot is not enough (in progress,
  blocked, skipped); the Comments and Decisions tabs carry no heading repeating
  the tab; keys are shown on the controls and in the `?` sheet, not in sentences.

### Consequences

- Good: the content gets the screen; every part is reached the same way.
- Good: the user can stop the agent to think and comment without racing it.
- Bad: an agent that never calls `exec` commands notices a pause late; the skill
  tells it to check `exec next` before every step.
