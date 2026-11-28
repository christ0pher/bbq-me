# 0004: A Markdown-first CLI as the agent interface

## Status

Accepted (2026-11-10)

## Context and Problem Statement

Claude needs to submit questions, plans and progress, and read the user's answers
and comments. MCP was considered; a CLI in the style of `flx ctl` (one command,
one request, one reply; blocking waits; event streams) is simpler to use from any
agent shell, scriptable and testable.

## Decision Outcome

- `bbq-me <group> <command>`; every command is one HTTP request to the
  project's server; the server renders the reply.
- **Markdown by default** (cheap for agents to read and write), `--json` for
  scripts. Plans and question rounds are *submitted* as Markdown too, following
  grammars printed by `bbq-me grill grammar` / `bbq-me plan grammar`.
- Replies end with the **next step** (hypermedia for the agent).
- Server and session lookup: `--url` / `BBQ_ME_URL` / `.bbq-me/server.json`
  (searched from the main worktree); `--session` / `BBQ_ME_SESSION` / the most
  recently active open session.
- **Exit codes:** 0 ok, 1 unexpected, 2 refused (validation, wrong phase, not
  found), 3 wait timed out (run it again), 4 no server.
- **Waits** (`grill wait`, `plan wait-approval`) block server-side up to
  `--timeout` (default 600 s) using the change feed.
- `bbq-me watch` streams events (one line each) for running in the
  background.
- Every command has an ID (`CLI-NNN`) in `docs/cli.md`; tests refer to them.
- The repository ships a Claude Code plugin with skills that teach the workflow
  (`bbq-me`, `bbq-me-grill`).
