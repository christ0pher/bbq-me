# Events between slices

Slices never import each other (ADR 0002). Everything one slice needs to know
about another arrives as an event: a `kind` (`<topic>.<what>`), the session id
and a JSON payload. Handlers run in the emitting transaction. The payloads below
are contracts: change them only together with every consumer.

The UI receives `<topic>-changed` SSE events for every kind; `bbq-me watch`
prints them. Every payload may carry a human-readable `summary`.

Every event also carries `actor` (ADR 0011), outside the payload: who caused it.
`Name <email>` for a person (the person of the server it went through), `agent`
for the agent's replies, empty for the system (handlers, the trailer scanner,
review gates). The agent's waits name the person when it is not the one it
works for.

| kind | emitted by | payload | consumed by |
|---|---|---|---|
| `session.started` | session | `id, title, repo_path, branch, phase, project, owner, home` | grill, plan, execution (projections; execution keeps `home`: which server reads the repository) |
| `session.updated` | session | same as started | grill, plan, execution |
| `session.phase_changed` | session | same + `previous` | grill, plan, execution |
| `grill.round_asked` | grill | `round, questions, open` | session (waiting for answers) |
| `grill.answered` | grill | `question_id, number, changed, open` | session (agent's turn when `open` is 0); the agent's `grill wait` returns on it, naming the `actor` when it is someone else |
| `grill.completed` | grill | `adr_path, rounds` | session (waiting for the user's review of the ADR: `adr`) |
| `grill.adr_revised` | grill | `adr_path, revision` | session (in the grill phase: waiting for the review again); the Decisions tab marks the changed lines |
| `grill.adr_approved` | grill | `adr_path` | session (grill → plan, agent's turn); the agent's `grill wait` returns on it |
| `plan.revised` | plan | `revision, source (agent\|user), steps?` | session (waiting for approval); the agent waits on user revisions |
| `plan.gates_changed` | plan | `revision, gates: [key]` | — (the user set or removed a review gate; no new revision, the agent is not asked to react) |
| `plan.approved` | plan | `revision, title, steps: [{key, title, summary, position, depends, skipped, gate, impacts}]` | session (plan → execute, agent's turn), execution (snapshot; pauses after a step with `gate`) |
| `execution.step_changed` | execution | `key, status, note?` | — |
| `execution.commit_linked` | execution | `key, sha, subject, linked_by (cli\|trailer)` | — |
| `execution.files_changing` | execution | `key?, paths: [path]` | — (ADR 0012: the planned files of the step at work, `key`, that have uncommitted changes in the working tree; emitted only when that list changes) |
| `execution.paused` | execution | `reason (user\|gate), key?` | session (waiting for the user: `resume` after their own pause, `review` at a gate; `key` is the gated step); `exec next/start/finish` are refused |
| `execution.resumed` | execution | `summary` | session (agent's turn); the agent's `exec wait` returns on it |
| `execution.finished` | execution | `steps_done, commits` | session (execute → done) |
| `feedback.comment_added` | feedback | `id, target, label, author` | grill, plan, execution (open threads per ADR line / step / diff line), session (open threads for the Comments tab) |
| `feedback.reply_added` | feedback | `id, parent_id, target` | — |
| `feedback.comment_resolved` | feedback | `id, target` | grill, plan, execution, session |
| `feedback.comment_reopened` | feedback | `id, target` | grill, plan, execution, session |

Comment targets (`feedback`): `adr`, `plan`, `plan:step:<key>`,
`exec:step:<key>`, `exec:commit:<sha>`, `exec:line:<sha>:<old|new>:<line>:<path>`.
