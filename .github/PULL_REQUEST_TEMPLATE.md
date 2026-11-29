<!--
Pull requests go to `develop`; `main` receives releases only. How a change is made here:
https://github.com/christ0pher/bbq-me/blob/main/CONTRIBUTING.md
-->

## What changes, and why

<!-- What someone who uses bbq-me (in the browser, or as an agent through the CLI) will notice, and the issue it belongs to. -->

## Checklist

- [ ] This pull request targets `develop`.
- [ ] `check` passes (inside `devenv shell`), and `uv run pytest -m e2e` when the UI changed.
- [ ] The change keeps the hard rules of `CLAUDE.md`: no ORM, no imports between slices, a
      pure `core.py`, Markdown-first CLI replies that end with the next step.
- [ ] A decision that changes how bbq-me works has its ADR in `docs/adr/`.
- [ ] New CLI commands are in `docs/cli.md`, new event kinds in `docs/events.md`, and the
      skills under `plugin/skills/` say what the agent now does.
- [ ] New UI strings are translated (`i18n extract && i18n update`, translate `de`,
      `i18n compile`), and `build-css` was run when classes changed.
- [ ] A UI change comes with screenshots from before and after it, attached below.
- [ ] `CHANGELOG.md` has a line under `Unreleased` for what a user will notice.
- [ ] No new dependency, or the maintainer agreed to it in an issue.

## Screenshots and notes

<!-- Before and after for UI changes; anything a reviewer should know. -->
