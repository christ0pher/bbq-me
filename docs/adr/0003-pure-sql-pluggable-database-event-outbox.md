# 0003: Pure SQL, pluggable database, event outbox and change feed

## Status

Accepted (2026-11-10)

## Context and Problem Statement

State lives in SQLite today, but the same application should be able to run on
Postgres to serve several devices or instances later. The UI and the agent need
to learn about changes as they happen. How do we access the database and
propagate changes?

## Decision Drivers

- **Hard rule: no ORM.** SQL is written by hand and returns data objects.
- Same behaviour on SQLite and Postgres.
- Live updates without polling the UI.

## Decision Outcome

- **Database port** (`platform/db/port.py`): `transaction()`, `fetch_all`,
  `fetch_one`, `fetch_value`, `execute`, `listen`/`notify`, `run_script`.
  Adapters: **aiosqlite** (one connection, a lock, WAL) and **asyncpg** (pool,
  LISTEN/NOTIFY).
- **Named queries** in `queries.sql` (`-- name: x`), loaded by our own ~100-line
  loader. Parameters are `:name` everywhere; the Postgres adapter rewrites them to
  `$n`. A `queries.postgres.sql` file may redefine single queries when the
  dialects really differ. SQL stays in the portable subset (`RETURNING`,
  `ON CONFLICT`, `CAST(:x AS TEXT) IS NULL`, ISO-8601 text timestamps, JSON as
  text).
- **Rows -> data objects** explicitly in each slice's `store.py`
  (`Model.model_validate(row)`), frozen Pydantic models.
- **Migrations**: numbered plain SQL per slice (`0001_x.sql`, optional
  `0001_x.postgres.sql`), tracked per slice in `schema_migrations`, each applied
  atomically.
- **Event outbox**: every change writes its events to `events` in the same
  transaction (`tx.emit`). In-process handlers of other slices run in that
  transaction (ADR 0002).
- **Change feed**: one listener per process follows the database notifications
  (in-process for SQLite, LISTEN/NOTIFY for Postgres) and wakes waiters, which
  then read the outbox; a 2 s re-read covers writers the notifications miss.
  SSE streams use the event id as `id:`, so reconnects resume via
  `Last-Event-ID`. Blocking CLI waits use the same feed.
- **Tests run against both databases** from the start (devenv `services.postgres`,
  Postgres service container in CI).

### Consequences

- Good: plain, reviewable SQL; Postgres is a configuration change
  (`database_url`), not a rewrite.
- Bad: we maintain the portable-SQL discipline ourselves; the test matrix doubles.
