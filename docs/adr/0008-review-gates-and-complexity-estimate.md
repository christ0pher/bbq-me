# 0008: Review gates and a complexity estimate

## Status

Accepted (2026-11-13).

## Context and Problem Statement

Approving a plan hands the agent every step at once. The user could pause the
execution by hand (ADR 0007), but had to be watching at the right moment to stop
it after the step they cared about. And nothing told them, before approving,
which steps would produce changes too large to review well: a step that touches
nine files and deletes one looked like any other card.

## Decision Outcome

- **Review gates.** In the plan the user marks steps as gates (the step's
  "Pause for a review after it" button, or `G` on the step in focus). A gate is
  drawn where it happens, as a copper line between its step and the next, and as
  a copper box in the graph. The agent may propose gates (`gate: yes`).
  - A gate says how the user wants to follow the work, not what gets built: it
    is set **in place** on the latest revision (`plan.gates_changed`), creates no
    new revision and does not wake the agent's `plan wait`. A gate stays on its
    step (by key) when the agent submits a new revision.
  - `plan.approved` carries `gate` per step. When the agent marks a gated step
    done, the execution pauses itself (`execution.paused` with `reason: gate`
    and the step's `key`); the session waits for the user's review
    (`waiting_for: review`). It is the same pause as the manual one: `exec next`,
    `exec start` and `exec finish` are refused with a pointer to `exec wait`,
    and only the user resumes ("Reviewed, go on"). A gate on the last step holds
    the session open until the user has looked. Skipped steps have no gate.
- **Complexity estimate.** A pure function of the plan (`plan.core.plan_complexity`)
  estimates how hard each step and the whole plan will be to review, from what
  the plan already says, plus one new optional line per step, `lines:` (the
  agent's estimate of changed lines). It is a transparent sum, not a model:
  - per step: size (files ≥ 5 / ≥ 8, lines ≥ 200 / ≥ 400, effort L; the
    strongest of the three counts), declared risk (medium 1, high 2), files
    deleted or renamed, files spread over ≥ 4 directories, ≥ 3 later steps that
    build on it. 2 points: "review carefully"; 4: "complex".
  - per plan: steps ≥ 12 / ≥ 20, size (files ≥ 15 / ≥ 25, lines ≥ 800 /
    ≥ 1500), any complex step, ≥ 3 steps to review carefully. 2 points: "review
    this plan carefully"; 4: "a lot to review at once".
  - The thresholds are constants in `plan/core.py`. Reviews get worse quickly
    beyond a few hundred changed lines; the numbers lean on that, and are meant
    to be tuned with use.
- **Every warning names its reasons** ("9 files, about 620 changed lines, high
  risk, deletes or renames 1 file"), never a bare score. The user sees one amber
  banner above the steps (the plan-level sentence, the flagged steps as links,
  and one button that sets a review gate after each of them), a "complex" /
  "review carefully" marker on the step, and the reasons in the open step. A step
  flagged only for the risk the agent declared shows just its risk marker.
- **The agent hears it first.** `plan submit` answers with the same warnings and
  asks it to split complex steps (or a plan that is a lot at once) before the
  user has to; where that is not possible, to propose a gate.

## Consequences

- The estimate knows only what the plan says. A plan that lists few files and no
  `lines:` looks small. The skill asks agents for honest `### Changes` and
  `lines:`; comparing the estimate with the actual diffs during the execution is
  left for later.
- Gates cannot be added once the plan is frozen; the manual Pause covers that.
