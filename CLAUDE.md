# CLAUDE.md — bbq-me

bbq-me lets a coding agent grill the user, build an implementation plan with
them and report the execution, while the user follows and steers it in a live web
UI. Decisions: `docs/adr/` (start with 0001–0004; the grill works as in 0006, the layout and pause as in 0007, review gates and the complexity estimate as in 0008, the execution focus and the ADR as a document as in 0009, the ADR review before the plan as in 0010, several people on one bbq-me as in 0011, following the execution (in review, file progress, larger view) as in 0012, a closed browser tab as in 0013, branches and releases as in 0014, the merge into `main` as the release as in 0015). CLI reference: `docs/cli.md`.
Event contracts between slices: `docs/events.md`.

## Hard rules

1. **No ORM.** SQL is written by hand in `queries.sql` / `migrations/*.sql` and
   mapped to frozen Pydantic models in the slice's `store.py`. SQL must run on
   SQLite *and* Postgres (portable subset; `*.postgres.sql` overrides only when
   unavoidable). ([ADR 0003](docs/adr/0003-pure-sql-pluggable-database-event-outbox.md))
2. **Vertical slices, no cross-slice imports.** Slices talk only through events;
   handlers run in the emitting transaction. Only `bbq_me/app.py` and
   `bbq_me/cli.py` import slices.
   ([ADR 0002](docs/adr/0002-vertical-slices-functional-core.md))
3. **Functional core, imperative shell.** `core.py` is pure (no IO, no platform,
   no database, no web); decisions and Markdown parsing/rendering live there.
   `service.py` loads, lets the core decide, saves and emits in one transaction.
4. **Markdown first.** CLI replies and inputs are Markdown; JSON only with
   `--json`. Replies end with the next step.
5. **HATEOAS UI.** The server renders HTML fragments; htmx swaps them. Regions
   refresh on SSE events named `<topic>-changed`. `static/app.js` holds only
   generic widgets (theme, sortable, Mermaid, diff2html, dialogs).
6. **Everything pinned.** Python deps exact in `pyproject.toml` + `uv.lock`;
   front-end files in `vendor.toml`/`vendor.lock.toml`; tools via devenv.
7. **Two branches.** Small commits on `develop`; push only after
   `devenv test` (= `check`) passed at that commit, locally. `main` is what is
   released: it changes only through a pull request from `develop` (merge
   commit), and that merge is the release: `release.yml` makes the tag
   `v*` and the GitHub release from the version the code carries, which
   `bump-version X.Y.Z` sets on `develop` first
   ([docs/RELEASING.md](docs/RELEASING.md)). GitHub Actions run for pull
   requests and for the release as a guardrail, never as the check for
   everyday work.
   What GitHub enforces is in `.github/rulesets/` and `.github/settings/`,
   applied with `tools/github-settings.sh`. A change a user will notice gets a
   line under `Unreleased` in `CHANGELOG.md`.
   ([ADR 0014](docs/adr/0014-branches-and-releases.md),
   [ADR 0015](docs/adr/0015-a-merge-into-main-is-the-release.md))

`lint-imports` enforces 2, 3 and the platform's independence.

## Design context

Who uses the UI and how it should feel: `PRODUCT.md` (product register; calm,
precise, trustworthy; WCAG AA, keyboard and reduced motion). The themes
(`plan-light`, `plan-dark`), syntax and diff colours live in
`platform/styles/app.css`; icons in `platform/templates/macros.html`. Colour is
restrained: copper accent = "waiting for you", red/green/amber only for
error/done/caution. Reading comfort comes first (people read plans all day):
Atkinson Hyperlegible Next/Mono (vendored), 17px base with an S/M/L switch,
soft contrast, `prose` (not `prose-sm`) for anything read, `text-sm` as the floor. The vendored impeccable skill (`.claude/skills/impeccable`,
CLI `impeccable` in devenv) reviews and refines the UI; screenshots of every
tab in every state come from the tour:

```
BBQ_ME_SCREENSHOTS=/tmp/shots \
BBQ_ME_DETECTOR=$PWD/.claude/skills/impeccable/scripts/detector/detect-antipatterns-browser.js \
uv run pytest -m e2e tests/e2e/test_tour.py
```

## Layout

```
src/bbq_me/
  kernel.py          pure shared types (Event, Refused, NotFound)
  app.py, cli.py     composition roots (server, CLI)
  platform/          plumbing only: db port + adapters, events/feed, web, cli, i18n, config
  slices/<name>/     core.py store.py queries.sql migrations/ service.py web.py cli.py templates/
  locales/           gettext catalogs (en, de); .mo committed
tests/               mirrors src; integration tests run on SQLite and Postgres
tools/               vendor_sync.py, i18n.py, github-settings.sh, tailwind/ (daisyUI plugin, build only)
nix/devenv-module.nix  `services.bbq-me` for other projects (flake output)
plugin/              Claude Code plugin (skills: bbq-me, bbq-me-grill); marketplace in .claude-plugin/
.claude/skills/impeccable/  vendored design skill (from universal-uebersetzer); nix/impeccable-cli.nix its CLI
```

## Commands (inside `devenv shell`)

```
check                  ruff format --check, ruff, lint-imports, vendor-sync --check, i18n check, zizmor + actionlint, built CSS, pytest
devenv test            the same (CI)
devenv up              Postgres + bbq-me serving this repository
uv run bbq-me ...  the CLI
build-css              Tailwind + daisyUI -> src/bbq_me/platform/static/app.css (commit it; classes come from templates and app.js only)
vendor-sync --update   after bumping a version in vendor.toml (commit files + lock)
i18n extract && i18n update && (translate de) && i18n compile
uv run pytest -m e2e   Playwright browser tests
bump-version X.Y.Z     the next version: its three places, the changelog, uv.lock (merging develop into main releases it)
```

## Adding a slice

1. `slices/<name>/` with the files above; `SLICE = Slice(...)` in `web.py`.
2. Register it in `app.py` (`SLICES`) and its Typer app in `cli.py`.
3. Document new event kinds in `docs/events.md` and commands in `docs/cli.md`.
4. New UI strings: `_()` in templates, then the i18n steps above.
