# 0002: Vertical slices, functional core / imperative shell

## Status

Accepted (2026-11-10)

## Context and Problem Statement

The application has a few clearly separated capabilities (sessions, grilling,
planning, execution, feedback). How do we keep them independent, testable and
easy to change?

## Decision Outcome

**Vertical slices** under `bbq_me/slices/<name>/`, each owning its tables,
SQL, templates, HTTP routes and CLI commands:

```
slices/<name>/
  core.py          functional core: frozen Pydantic models, pure functions
                   (decisions, validation, Markdown parsing/rendering)
  store.py         SQL <-> data objects            (shell)
  queries.sql      named SQL queries
  migrations/      plain SQL migrations
  service.py       use cases: load -> core decides -> save + emit, one transaction
  web.py           /api router (Markdown/JSON) + /ui router (HTML) + SLICE
  cli.py           Typer command group (HTTP client)
  templates/
```

Rules, enforced by import-linter (`lint-imports`, pre-commit, CI):

1. **Slices never import each other.**
2. **Slices interact only through events** (ADR 0003). Each slice keeps its own
   projection of what it needs from others (e.g. execution stores the approved
   plan snapshot carried by `plan.approved`). Event payloads are plain JSON and
   documented in `docs/events.md`; a consumer validates them into its own model.
3. **Handlers run in the emitting transaction**: a phase change commits together
   with the event that caused it, or not at all.
4. **Cores are pure**: a `core.py` imports only `bbq_me.kernel` (shared pure
   types), Pydantic and the standard library — no platform, database, web,
   subprocess.
5. **The platform knows no slice.** `bbq_me/platform/` is a shared kernel of
   plumbing (database port, events, web helpers, CLI helpers, i18n) without
   business logic. Only the composition roots (`bbq_me/app.py`,
   `bbq_me/cli.py`) import slices.
6. **UI composition is hypermedia**, not imports: a page includes another slice's
   region by URL (`hx-get="/ui/sessions/<id>/plan"`).

### Consequences

- Good: each slice can be read, tested and changed alone; cores are tested
  without a database; the architecture is checked mechanically.
- Bad: some duplication (each slice has its own small projection tables), and
  cross-slice behaviour must be traced through events.
