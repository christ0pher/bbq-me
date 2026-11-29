# AGENTS.md: bbq-me

bbq-me lets a coding agent ask the user its questions, build an implementation plan with
them and report the execution, while the user follows and steers it in a live web UI. This
file is for coding agents of any kind; it is short on purpose and points to the texts that
hold the detail.

## Working on bbq-me

Read [CLAUDE.md](CLAUDE.md) first: the hard rules (no ORM, vertical slices that talk through
events only, a pure functional core, Markdown-first CLI, server-rendered UI, everything
pinned, two branches), the layout and the commands. It applies to every agent, not only to
Claude. The decisions are in [docs/adr](docs/adr), the CLI in [docs/cli.md](docs/cli.md), the
events between slices in [docs/events.md](docs/events.md).

Changes go to the `develop` branch; `main` holds releases only.
[CONTRIBUTING.md](CONTRIBUTING.md) says what a pull request needs, for agents as for people.

```sh
devenv shell            # the pinned Python, uv, Postgres for the tests, every tool
check                   # ruff, import contracts, vendored files, i18n, workflow lint, tests
uv run pytest -m e2e    # the browser tests (Playwright)
```

## Planning with a user through bbq-me

That is what the project is for. The skills under [plugin/skills](plugin/skills) are plain
Markdown and usable by any agent that can run a shell command: `bbq-me` (the whole flow:
connect, grill, plan, execute) and `bbq-me-grill` (the questions and the ADR). Every command
is in [docs/cli.md](docs/cli.md); `bbq-me grill grammar` and `bbq-me plan grammar` print the
formats of the two documents an agent writes.
