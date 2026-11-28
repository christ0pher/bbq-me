# 0011: Several people on one bbq-me

## Status

Proposed (2026-11-23). Extends [0001](0001-stack-and-distribution.md) (one server
per repository, which stays) and
[0003](0003-pure-sql-pluggable-database-event-outbox.md) (one database per
server; a server may now hold a second, shared one).

## Context and Problem Statement

bbq-me runs as one server per repository on one laptop, with its own SQLite file.
A team wants to follow and steer each other's sessions. Each repository must keep
its own server and CLI; only where a session is stored may differ. Today
everything assumes one person:

- a session lives in the repository's own database, which nobody else reaches;
- nobody has a name (comments are by `user` or `agent`, an approval by nobody);
- "current session" is the newest open session of the database;
- several repositories on one machine each run a server on some free port, and
  nothing lists them.

## Decision Drivers

- Local stays the default and zero-setup: one repository, SQLite, localhost.
- Sharing is an opt-in, per session.
- Every repository keeps its own server and CLI; no central server to run.
- Who answered, commented or approved must be visible to people and to the agent.
- Small team first: no accounts, no identity provider.

## Considered Options

- **Where sessions live:** one central server · every server on one shared
  database · local by default, a session moved to a shared database on request
  (**chosen**).
- **Sharing a session:** move it, it lives only in the shared database
  (**chosen**) · copy it and sync both ways · publish a read-only copy.
- **What is shared:** one session at a time (**chosen**) · everything of a
  repository · both.
- **ADR text and diffs for colleagues:** the session's own server stores them in
  the database (**chosen**) · the CLI sends them.
- **Who you are:** name and e-mail from git, the database password decides the
  team (**chosen**) · personal tokens checked by every server.
- **Several servers on one machine:** a registry in the user's state directory,
  `bbq-me servers` and links in the header (**chosen**) · fixed ports per
  repository · nothing extra.

## Decision Outcome

### Local by default, shared on request

- Every repository keeps its own server, CLI and local SQLite, exactly as today.
- A **shared database** (Postgres) is configured once per machine:
  `shared_database_url` in `~/.config/bbq-me/config.toml`. Without it bbq-me looks
  and behaves as today: no "Share" button, no "Shared" tab.
- With it, every server holds two databases: the local one (always) and the
  shared one. Both get the same migrations; a server migrates the shared one when
  it connects and refuses a shared schema newer than it knows.

### Sharing a session

- **One session at a time:** a "Share" button in the session and
  `bbq-me session share` (also `bbq-me session start --shared`).
- **Sharing moves the session.** All its rows (questions, answers, ADR revisions,
  plan, execution, comments, events) are copied to the shared database in one go
  and removed locally; the session keeps its id. From then on it lives only
  there, and every server, yours included, reads and writes the same rows. There
  is nothing to merge.
- No unsharing for now: others may have worked on it.
- Live refresh works as today: each server follows both databases' change feeds
  (notifications plus outbox polling), so a colleague's answer arrives on your
  page and in your agent's `grill wait`.

### Projects

- A session belongs to a **project**, named by the repository's normalised git
  remote (e.g. `github.com/acme/app`), the same on every clone. Without a remote
  the project is the repository's directory name.
- The main page has two tabs: **This repository** (local sessions) and
  **Shared**: this project's shared sessions first, then the team's other
  projects below, all openable from any server.

### ADR text and diffs

- The server the session's agent talks to reads its own repository as today:
  the ADR on `grill done` and `grill revise`, commits and `Plan-Step:` trailers
  via `git`. It stores the ADR text (`grill_adr_revisions`, as today) and, when it
  links a commit, its subject, message and diff in the database.
- Every other server shows only the stored copies; it never needs your
  repository.

### People

- **Everyone has a name**, also locally: from git (`user.name`, `user.email`),
  overridable in the user's config. The e-mail is the key; the name is what the
  UI shows.
- **The team is whoever has the shared database's password.** With a shared
  database anyone holding it can write any row; tokens checked by servers would
  protect nothing. Each server keeps its local token, which only guards its
  localhost CLI and browser.
- **Anyone on the team may steer a shared session:** answer, comment, reorder,
  set gates, approve, pause and resume.

### Several people on one session

- **The last one wins, and every action carries its person.** Answers, comments,
  plan changes, gates, approvals, pause and resume record who did them; events
  carry `actor`. The UI shows the name instead of "You" for other people.
- The agent is told who decided: `grill wait` reports
  `(changed by Bob; Alice answered "SQLite")`, `plan wait` and `feedback` name
  the person.
- Plan: consecutive edits of **one** person extend a user revision; another
  person starts a new one, so the history shows who reordered or skipped what.
- One-shot actions (approve the ADR, approve the plan, resume after a gate):
  the first click wins; a second sees the result.

### Finding the session

- The **owner** of a session is the person who started it.
- "Current session" is the latest open session **of this user in this project**,
  local or shared. It never lands in a colleague's session; agents keep passing
  `--session` as the skills say.

### Several servers on one machine

- Each repository's server takes a free port as today and, next to
  `.bbq-me/server.json`, registers itself in `~/.local/state/bbq-me/servers/`
  (one file per server, mode 0600, removed on shutdown, stale ones ignored).
- `bbq-me servers` lists them (repository, URL, sessions waiting for you).
- The UI header links to the other running servers; a link logs in with that
  server's token from its registry file.

## Consequences

- Good: a team follows and steers sessions together, while every repository
  keeps its own server and nothing central has to run.
- Good: local stays exactly as simple as it is; sharing is a deliberate step per
  session.
- Good: decisions have names; the agent knows whose answer it builds on.
- Bad: a server works with two databases; every load and save must go to the
  database the session lives in. The lookup "which database holds session X"
  happens once per request, in the shell; the slices' cores do not change.
- Bad: anyone with the database password can change any shared session. That is
  intended for a small team; per-project rules can follow when needed.
- Bad: servers of different bbq-me versions on one shared database: the newest
  migrates it, an older one refuses until it is updated.
- Bad: a shared session's diffs show only once its own server linked the commit;
  a colleague never sees uncommitted work.
- Migration: existing sessions stay local; they get their project from their
  `repo_path`'s remote and the local git user as owner and author of past user
  actions.
