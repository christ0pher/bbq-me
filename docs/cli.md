# bbq-me CLI

The agent's interface to bbq-me (ADR 0004). Every command is one HTTP
request to the project's server. Replies are **Markdown** (default) or JSON
(`--json`, global option before the command). Inputs that are documents (question
rounds, plans) are Markdown files or `-` for stdin.

Global options: `--json`, `--url` (`BBQ_ME_URL`), `--session`
(`BBQ_ME_SESSION`). Without a URL the CLI reads `.bbq-me/server.json`
of the repository (main worktree); without a session it uses the most recently
active open one of this person in this repository's project.

Settings, later wins: the user's config `~/.config/bbq-me/config.toml`
(`$XDG_CONFIG_HOME/bbq-me/config.toml`; one per machine), `[tool.bbq-me]` in
`pyproject.toml`, `.bbq-me.toml`, `BBQ_ME_*` environment, CLI flags. Who acts
through a server is `name` and `email` (`BBQ_ME_NAME`, `BBQ_ME_EMAIL`), by
default git's `user.name` and `user.email` (ADR 0011):

```toml
# ~/.config/bbq-me/config.toml
name = "Alice Example"
email = "alice@example.com"
shared_database_url = "postgresql://bbq@db.example.com/bbq"  # opt-in sharing (ADR 0011)
```

Exit codes: `0` ok · `1` unexpected error · `2` refused (validation, wrong
phase, not found; the reason is printed) · `3` a wait timed out, or the user
closed the session's browser tab meanwhile (the reply says which) — run the
same command again · `4` no server running.

Is the user looking? (ADR 0013) bbq-me knows whether a browser tab shows the
session; a tab in the background counts. Replies that hand the turn to the user
and waits that time out end with **No browser tab shows this session right
now** when none does, and a running `grill wait`, `plan wait` or `exec wait`
ends (exit `3`) when the last tab closes. Then tell the user in the chat, with
the link, or open it for them (CLI-002), and wait again.

## Server

| ID | Command | What it does |
|---|---|---|
| CLI-001 | `bbq-me serve [--port N] [--host H] [--no-browser] [--database-url URL] [--adr-dir DIR]` | Runs the server for this repository. First stdout line: `bbq-me listening on <url> …` (`{"event":"listening",…}` with `--json`). Writes `.bbq-me/server.json`; refuses to start a second server for the same repository. |
| CLI-002 | `bbq-me [--session ID] open [--print]` | Opens the UI through the one-time login URL (prints it); with `--session` (or `BBQ_ME_SESSION`), that session's page. |
| CLI-003 | `bbq-me status` | Version, project root, ADR directory, database dialect. |
| CLI-004 | `bbq-me watch [--topic T]… [--all] [--after ID]` | Streams events, one line each (`- [id] kind (session) summary`), until interrupted. Meant to run in the background. |
| CLI-005 | `bbq-me version` | Prints the version. |
| CLI-006 | `bbq-me servers` | The bbq-me servers running on this machine (one per repository, from `~/.local/state/bbq-me/servers`), each with the sessions waiting for the user. The UI's app bar links to the same servers. |

## Sessions

| ID | Command | What it does |
|---|---|---|
| CLI-010 | `bbq-me session start --title T [--repo PATH] [--branch B] [--skip-grill]` | Starts a session (repo/branch default to the current worktree). Prints the id, `export BBQ_ME_SESSION=…` and the UI link. |
| CLI-011 | `bbq-me session list` | Recent sessions. |
| CLI-012 | `bbq-me session show [ID]` | One session with its phase and next step, and whether a browser tab shows it right now (`watched` with `--json`). |
| CLI-013 | `bbq-me session current` | The most recently active open session of this person in this repository's project (ADR 0011): never a colleague's. |
| CLI-014 | `bbq-me session update [--title T] [--repo PATH] [--branch B]` | E.g. after moving to a worktree. |
| CLI-015 | `bbq-me session close` | Marks the session done. |

## Grilling

| ID | Command | What it does |
|---|---|---|
| CLI-020 | `bbq-me grill grammar` | The Markdown format of questions (with `after: N` for follow-ups). |
| CLI-021 | `bbq-me grill ask FILE\|- [--after N]` | Sends questions; also while others are open. `--after N` (or `after:` per question; N like `3` or `3.1`) places follow-ups right after question N, numbered under it (3.1, 3.2). Refused outside the grill phase. |
| CLI-022 | `bbq-me grill wait [--timeout S]` | Blocks until the user sends an answer; prints every new answer with its context and what is still open (marks them read). Once the ADR is registered and nothing is open: waits for the user's review instead, and returns when they comment on the ADR or approve it (then the plan phase starts). Exit 3 on timeout. |
| CLI-023 | `bbq-me grill answers` | Every question with the answer sent so far. |
| CLI-024 | `bbq-me grill status` | Questions answered/open and the ADR. |
| CLI-025 | `bbq-me grill done --adr PATH` | Registers the ADR (path relative to the repository; the file must exist inside it; every question answered). The user reviews it first; the session moves to the plan phase when they approve it (`grill wait` says so). Refused when an ADR is already registered. |
| CLI-026 | `bbq-me grill revise [--adr PATH]` | After the user's comments on the ADR: you rewrote the file; records the new text, and the UI marks the lines you changed. `--adr` only if the file moved. Refused when nothing changed. |

## Plan

| ID | Command | What it does |
|---|---|---|
| CLI-030 | `bbq-me plan grammar` | The Markdown format of a plan. |
| CLI-031 | `bbq-me plan submit FILE\|-` | Submits the whole plan as a new revision; lists order problems and the complexity warnings the user sees (steps to split). Review gates the user set stay on their steps. |
| CLI-032 | `bbq-me plan show [--revision N]` | The plan in the submit format, including the user's order, skips and review gates (`gate: yes`). |
| CLI-033 | `bbq-me plan diff [--from N] [--to M]` | Added, removed, moved, edited, skipped steps between revisions. |
| CLI-034 | `bbq-me plan wait [--timeout S]` | Blocks until the user approves, changes the plan or comments (setting a review gate does not end it). On approval it names the review gates. Exit 3 on timeout. |

## Execution

| ID | Command | What it does |
|---|---|---|
| CLI-040 | `bbq-me exec status` | Every step of the approved plan with status and commits. Once a step has changes, a `files:` line compares them with the plan: planned files changed, not yet changed, uncommitted, and files changed that the plan did not name (ADR 0012). A step waiting at its review gate is `in review`. |
| CLI-041 | `bbq-me exec next` | The next step to work on (first open step whose dependencies are done). Says when the step is a review gate. Refused while the execution is paused (by the user, or at a gate). |
| CLI-042 | `bbq-me exec start KEY` | Marks a step in progress. |
| CLI-043 | `bbq-me exec commit KEY SHA…` | Links commits to a step (shown live with their diff). |
| CLI-044 | `bbq-me exec done KEY [--note TEXT]` | Marks a step done. After a review gate the execution pauses until the user has reviewed: wait with `exec wait`. |
| CLI-045 | `bbq-me exec block KEY --note TEXT` | Marks a step blocked, with the reason. |
| CLI-046 | `bbq-me exec scan` | Links commits with a `Plan-Step: KEY` trailer on the session branch now, and reads the working tree for planned files with uncommitted changes (the server also does both periodically). |
| CLI-047 | `bbq-me exec finish` | Ends the session (phase done). Refused while paused. |
| CLI-048 | `bbq-me exec wait [--timeout S]` | Blocks while the execution is paused (by the user, or at a review gate); prints the next step once they resume. Exit 3 = still paused. |

## Feedback

| ID | Command | What it does |
|---|---|---|
| CLI-060 | `bbq-me feedback [--peek] [--wait [--timeout S]]` | New comments from the user since the last call (marks them read). With `--wait`: blocks until there is one. |
| CLI-061 | `bbq-me feedback all` | Every comment thread with replies and state. |
| CLI-062 | `bbq-me feedback reply ID TEXT` | Answers a comment (shown under it in the UI). |
| CLI-063 | `bbq-me feedback resolve ID` | Marks a thread resolved. |
