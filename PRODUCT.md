# Product

## Register

product

## Users

Developers driving a coding agent (Claude Code). The bbq-me page sits in a
browser on a second screen next to the terminal and is glanced at between
prompts, then read closely at decision points. Jobs, by phase:

- **Grill**: answer a round of questions quickly, often by accepting the
  agent's recommendations, sometimes by writing a sharper answer.
- **Plan**: judge whether the plan is right: order, dependencies, risk, which
  files it touches. Reorder or skip steps, comment, approve.
- **Execution**: follow commits as they land, read the diffs, comment on a line
  when something is off.

## Product Purpose

bbq-me turns the agent's planning conversation into a structured, live
workspace: decisions end up in an ADR, the plan is something the user can
manipulate, and execution is traceable commit by commit. Success: the user
steers the agent at the moments that matter without reading a terminal
transcript, and trusts what was agreed because it is visible and frozen.

## Brand Personality

**Calm, precise, trustworthy.** Like a good code-review tool: quiet chrome,
dense but legible, confident in its information. The UI never competes with
the content (questions, steps, diffs). Delight lives in small, earned moments:
a step settling into place after a drag, the plan locking in on approval, a
commit sliding into the timeline.

## Anti-references

- Jira / ticket-tracker clutter: badge soup, dense toolbars, form-heavy admin feel.
- Generic SaaS dashboards: hero metrics, identical card grids, gradient accents.
- Chat-bot UIs: not a transcript of messages; it is a structured workspace.

## Design Principles

1. **Content first, chrome last.** Questions, steps and diffs carry the page;
   controls appear where the decision is made and recede otherwise.
2. **Glanceable state.** From across the desk, the user can tell what is
   waiting for them (an open round, an unapproved plan, an unread comment).
3. **Decisions feel deliberate.** Approving, skipping and submitting are
   explicit, reversible until frozen, and confirmed with a visible change.
4. **Live, never jumpy.** Updates stream in without moving what the user is
   reading or erasing what they are typing.
5. **Precision over decoration.** Exact file paths, keys, SHAs and line numbers
   are first-class; ornament earns its place or goes.

## Accessibility & Inclusion

WCAG 2.2 AA: 4.5:1 body contrast in light and dark themes, full keyboard
operation (including reordering without drag and answering questions with
keys), visible focus, `prefers-reduced-motion` honored for every animation.
English and German UI.

Reading comfort is a requirement, not polish: users read and answer many
plans a day. A typeface designed for legibility, a generous base size the user
can raise, soft (not stark) contrast, short lines, and one thing at a time.
