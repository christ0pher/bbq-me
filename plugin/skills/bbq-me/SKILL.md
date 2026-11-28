---
name: bbq-me
description: Plan an implementation together with the user in bbq-me's live web UI — grill them (one question at a time, answers stream back, ADR), submit a plan they reorder, comment on and approve, then report the execution commit by commit. Use when the user asks to plan a change with bbq-me, wants the planning/grilling in the browser, or invokes /bbq-me.
allowed-tools:
  - Bash(bbq-me *)
  - Bash(git *)
  - Read
  - Write
  - Edit
  - Glob
  - Grep
  - Skill(bbq-me:bbq-me-grill)
---

# bbq-me: grill → plan → execute with the user

bbq-me is a small server per repository with a web UI for the user and a
Markdown CLI for you. Everything you send appears live in the user's browser;
everything they do there (answers, reorders, skips, comments, approval) comes
back to you through the CLI. Replies are Markdown and end with the next step.

## 0. Connect

```sh
bbq-me status
```

- Exit code 4 = no server. If the project uses devenv, ask the user to run
  `devenv up`. Otherwise start it yourself in the background:
  `bbq-me serve` (run_in_background; it opens the browser). If
  `bbq-me` is not installed, use
  `uvx --from git+https://github.com/christ0pher/bbq-me bbq-me`
  in its place.
- Start the session and remember its id:

```sh
bbq-me session start --title "Auth rework"          # add --skip-grill if the user wants no questions
```

Shell variables do not survive between your Bash calls: pass
`--session <id>` to **every** later command. Point the user to the printed UI
link once.

Exit codes everywhere: 0 ok · 2 refused (the reason is printed — fix and
retry) · 3 a wait timed out (just run it again) · 4 no server.

**Is the user looking?** bbq-me knows whether a browser tab shows the session.
When a reply ends with "No browser tab shows this session right now", or a
wait ends with "The user closed the browser tab", the user does not see what
waits for them: say so in the chat in one line with the link from the reply
(or open it for them: `bbq-me --session $SID open`), then run the wait again.
A wait that started without a tab does not end by itself, so do this once, not
in a loop. `bbq-me --session $SID session show` tells you at any time.

## 1. Grill

Use the `bbq-me-grill` skill. It ends with `bbq-me grill done --adr <path>`
and `bbq-me grill wait` until the user approved the ADR.

## 2. Plan

1. Explore the code the change touches. The plan must name real files.
2. Write the plan to a file in your scratch directory, following
   `bbq-me plan grammar`. A good plan:
   - Steps small enough for one or a few commits each, in execution order.
   - Stable keys (`{#token-service}`): comments and commits refer to them;
     keep them identical when you resubmit.
   - Honest `depends:` — the UI blocks approval when the order breaks them.
   - `### Changes` lists every file with `(new|modify|delete|rename)` and what
     changes: the user reads the impact on the codebase from it.
   - A `### Example` with a ```diff fence for every non-obvious change — the
     user sees it as a real diff.
   - `risk:` where something can break, with the reason in `### Details`.
   - `lines:` with your honest estimate of the changed lines per step. bbq-me
     estimates from files, lines, risk and effort how hard each step is to
     review. `plan submit` prints the warnings the user will see: **split a
     step it calls complex** (and a plan it calls a lot at once) and submit
     again before the user has to ask. Where a step cannot be split, add
     `gate: yes` to propose a review gate after it.
   - A one-paragraph summary per step that a reviewer understands without
     opening it.
3. Submit and wait in the background:

```sh
bbq-me --session $SID plan submit plan.md
bbq-me --session $SID plan wait --timeout 0      # run_in_background
```

4. `plan wait` returns when the user approves, changes the plan or comments:
   - **changed**: `bbq-me --session $SID plan show` prints their order and
     skips (`plan diff` lists what changed). Their order and skips are
     decisions: build on them; never bring back a skipped step without asking.
   - **commented**: `bbq-me --session $SID feedback` prints the comments
     (and marks them read). Answer each one with
     `bbq-me --session $SID feedback reply <id> "what I changed / why not"`.
   - Edit the output of `plan show`, submit it as the next revision, wait again.
   - **approved**: continue with the execution. Approval freezes the plan.
     The reply names the user's **review gates**, if any.

## 3. Execute

For each step, in order:

```sh
bbq-me --session $SID exec next                  # the step to do, with its expected changes
# ... implement, run the tests ...
git commit -m "Add TokenService" -m "Plan-Step: token-service"
bbq-me --session $SID exec commit token-service HEAD   # optional with the trailer: links it at once
bbq-me --session $SID exec done token-service
```

- The user sees, per file your plan named, how far it is: planned, being
  changed (uncommitted in the working tree) or committed, and which files you
  changed that the plan did not name. `exec status` prints the same comparison
  (`files: …`): before `exec done`, check that nothing planned is left out and
  say in the commit message or a `--note` why a file was not in the plan.
- The user watches each commit's diff appear and may comment on single lines.
  Run `bbq-me --session $SID watch` in the background once, or check
  `bbq-me --session $SID feedback` before every step. Fix what comments
  ask for in a follow-up commit linked to the same step, then reply to the
  comment.
- **The user can pause you.** When `exec next` is refused with "paused", stop
  starting new work: finish and link the commit you are on, read the comments
  (`bbq-me --session $SID feedback`), fix or answer them, then run
  `bbq-me --session $SID exec wait --timeout 0` in the background. It
  returns with the next step once the user resumes.
- **Review gates.** The user may have marked steps to review before you go on
  (`exec next` says so). After `exec done <key>` on such a step the execution
  is paused: start nothing, run `bbq-me --session $SID exec wait --timeout 0`
  in the background, and when it returns read `bbq-me --session $SID feedback`
  before the next step.
- Steps the user skipped are marked skipped: do not implement them.
- Stuck? `bbq-me --session $SID exec block <key> --note "why"` and ask the
  user in the chat.
- When every step is done: `bbq-me --session $SID exec finish`.

## Other people

Answers, comments, plan changes, approvals and pauses carry who made them.
When it was not the person you work for, bbq-me names them:
`(changed by Bob Builder)`, `## On the plan by Bob Builder [c_…]`,
`Bob Builder approved plan revision 3`, `Bob Builder paused the execution`.
Build on the latest decision, and say whose it was when you reply.

## Keep the chat short

The UI is where the user reads and decides. In the chat, say in one line what
is waiting for them in the browser and what you are doing next.
