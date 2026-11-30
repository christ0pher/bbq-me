# Contributing to bbq-me

Changes are welcome: a fix, a better sentence in a reply the agent reads, a feature. This
file says how a change is made here and what a pull request needs. It holds for people and
for the coding agents they work with. Everyone taking part keeps to the
[code of conduct](CODE_OF_CONDUCT.md). A security problem is not reported in an issue or a
pull request: [SECURITY.md](SECURITY.md) says how.

bbq-me is opinionated, and the opinions are written down: every decision has its ADR in
[docs/adr](docs/adr). For anything larger than a fix, open an issue first and say what you
want to build and which decision it touches.

## The environment

The repository's own shell is [devenv](https://devenv.sh) (Nix). `devenv shell` gives the
pinned Python and uv, a Postgres for the tests, Tailwind, Chromium for the browser tests and
every tool the commands below call.

Without Nix you need Python 3.14 and [uv](https://docs.astral.sh/uv/): `uv sync --all-groups`,
then the commands of the `check` script in [devenv.nix](devenv.nix) one by one. The
integration tests run on SQLite always, and on Postgres when `BBQ_ME_TEST_POSTGRES_DSN` names
one.

## The checks

```sh
check                   # what a pull request must pass: ruff format and lint, the import
                        # contracts, the vendored files, the translations, the workflows'
                        # lint, the built CSS, all tests on SQLite and Postgres
uv run pytest -m e2e    # the browser tests (Playwright); run them when the UI changed
build-css               # after changing classes in a template: the built CSS is committed
```

CI runs the same commands in the same shell for every pull request.

## How a change is made

The hard rules are in [CLAUDE.md](CLAUDE.md); `lint-imports` enforces three of them. In short:

1. **Slices do not import each other.** `session`, `grill`, `plan`, `execution` and `feedback`
   talk through events only, and a handler runs in the transaction that emitted the event.
   A new event kind is documented in [docs/events.md](docs/events.md).
2. **The core is pure.** Decisions, parsing and rendering Markdown live in a slice's
   `core.py`, without IO, database or web; `service.py` loads, lets the core decide, saves
   and emits in one transaction. Core functions get unit tests, the HTTP surface gets tests
   that run on both databases.
3. **SQL is written by hand** in `queries.sql` and `migrations/*.sql`, in the subset SQLite
   and Postgres share. No ORM.
4. **The agent reads Markdown.** A CLI reply is Markdown (JSON only with `--json`), says
   what happened and ends with the next step. A new command is in [docs/cli.md](docs/cli.md),
   and the skills under `plugin/skills/` say when to use it.
5. **The server renders the UI.** HTML fragments, swapped by htmx and refreshed by SSE
   events; `static/app.js` holds generic widgets only, no application state.
6. **The UI is calm and readable** ([PRODUCT.md](PRODUCT.md)): colour only where it means
   something, keyboard for everything, WCAG AA. A UI change comes with screenshots from
   before and after it in the pull request, and its strings are translated (`en`, `de`).
7. **A decision gets its ADR.** A change of how bbq-me works adds the next file in
   `docs/adr/`, or amends the ADR it changes and says so.
8. **The texts move with the code.** A change a user will notice gets a line under
   `Unreleased` in [CHANGELOG.md](CHANGELOG.md); the README says what the code now does.

## What does not go in

- **No new dependency without the maintainer's yes.** Ask in an issue first. Python
  dependencies are pinned exactly (`pyproject.toml`, `uv.lock`), front-end files are vendored
  and hash-locked (`vendor.toml`, `vendor.lock.toml`).
- **No front-end build chain.** No bundler, no framework: htmx, server-rendered HTML and one
  file of generic widgets.
- **No personal data.** No e-mail address, no home path, no machine name in a file.

## Branches and pull requests

- **`develop`** is where the work happens, and where pull requests go.
- **`main`** holds releases only, and is the default branch: what people install is what was
  released. Merging `develop` into it is the release, and the tags `v*` point at it. A pull
  request into `main` from anything but this repository's `develop` or a branch of it named
  `release/...` or `hotfix/...` fails a check.

To send a change: fork the repository, make a branch from `develop`, commit, run `check`, and
open the pull request against `develop` (GitHub proposes `main`: change the base branch). The
template asks for what is said here. The maintainer reviews every pull request.

## Commits

Small commits, each holding code together with its tests. The subject is a sentence that
says what changed for the user, as the history does.

## Working with agents

Contributions made with coding agents are welcome, under the same rules as any other; the
project exists to make that kind of work reviewable. [AGENTS.md](AGENTS.md) is where an
agent starts. Whoever opens the pull request answers for it: read what the agent wrote and
run the checks.

## Licence

bbq-me is licensed under the [MIT licence](LICENSE). What comes in is licensed as what goes
out: by sending a contribution you agree that it is licensed under the same terms.
