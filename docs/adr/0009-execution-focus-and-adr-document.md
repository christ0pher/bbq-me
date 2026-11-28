# 0009: One step in focus during execution; the ADR as a document with line comments

## Status

Accepted (2026-11-17).

## Context and Problem Statement

The execution page was one long timeline: every step with every commit, the step
the agent works on somewhere in the middle. The BBQing page had already shown
that one item in full beside a list reads better (ADR 0006). The decision record
was plain Markdown on the page background, flush left, with one comment box for
the whole file: the user could not point at the sentence they disagreed with,
and could not see what the agent changed after their comments.

## Decision Outcome

- **Execution: one step in focus.** The page shows one step in full (summary,
  commits, diffs, comments) and beside it the list of steps: Open (with the next
  one marked), Done (latest first), Skipped. Without a pick the focus follows the
  work: the review gate the agent waits at, else the step it is on or stuck at,
  else the step finished last (`execution.core.focus`). A click on a row (or
  J / K and Enter) picks a step; the pick travels with every live refresh (like
  the question in focus) until the user follows the agent again (the link in
  the agent's line, or "Reviewed, go on"). A comment's link in the Comments tab
  loads the step its target belongs to (`focus=commit:<sha>`).
- **The ADR as a document.** The record is shown as a sheet on a quiet stage,
  with its contents (headings) on the left and its YAML front matter as a row of
  pairs. It is split into its blocks (paragraphs, list items, headings, code,
  tables: `platform.web.markdown_blocks`); each is a line to comment on (its
  button, or J / K and Enter). Comments sit beside their line in the right margin
  (under it on narrow screens); the whole record still takes general comments.
  - The comment target is `adr:line:<line>:<anchor>`; the anchor is a short hash
    of the line's text. A comment stays with the line that still has its text
    when lines above move; if the agent rewrote that line, the comment stays at
    its old place and quotes the text it was about.
  - The agent reads line comments with `bbq-me feedback`, rewrites the file and
    runs `bbq-me grill revise` (CLI-026; `--adr` if the file moved). That records
    the text as a new revision (`grill_adr_revisions`, event `grill.adr_revised`);
    the first revision is the text registered with `grill done`. The page marks
    the lines the last rewrite added or changed with a bar and says when. An edit
    the agent did not report is still marked (the file is compared with the
    newest recorded revision that differs from it), just without a time.
  - The grill slice keeps which lines have open threads (projection of
    `feedback.*`), like the execution slice does for diff lines.

## Consequences

- Good: the execution page says at a glance what is happening, and older steps
  are one click away instead of one long scroll.
- Good: comments on the record are precise, and the user sees how the agent
  answered them in the text, not only in a reply.
- Bad: a rewrite that changes every line marks every line; there is no inline
  word diff (a deliberate limit: the bar says where to read again).
