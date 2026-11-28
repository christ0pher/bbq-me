# 0001: Stack, distribution and runtime model

## Status

Accepted (2026-11-10)

## Context and Problem Statement

bbq-me is a planning companion for coding agents: the agent grills the user,
builds an implementation plan with them and reports its execution, while the user
follows and steers everything in a live web UI. It has to run inside other
projects' devenv environments, from a git checkout with `uvx`, and be developed
with devenv itself. Which stack, how is it distributed and how does it run?

## Decision Drivers

- Reproducible, pinned toolchain (same policy as universal-uebersetzer).
- Hypermedia UI (HATEOAS) with live updates, little JavaScript.
- No runtime fetches from CDNs; works offline.
- Must start with zero configuration in any repository.

## Considered Options

- Web framework: FastAPI, plain Starlette, Litestar.
- Live updates: SSE, WebSockets, polling.
- Distribution: uvx from git, PyPI, flake only.

## Decision Outcome

- **Python 3.14**, exact pins in `pyproject.toml`, `uv.lock`, `exclude-newer = "4 days"`.
- **FastAPI + uvicorn + Jinja2 + Pydantic** on the server: one app serves HTML
  fragments (htmx), Markdown/JSON (CLI) and event streams. Typer for the CLI.
- **htmx 4 + its SSE extension**, **daisyUI 5** (themes `corporate` / `business`,
  following the OS, with a manual toggle), **diff2html** (+ highlight.js themes),
  **Mermaid** (dependency graph), **SortableJS** (reordering). SSE instead of
  WebSockets: the browser only needs to be told *that* something changed; every
  user action is an ordinary htmx request.
- **Vendoring:** `vendor.toml` lists every front-end file with version, URL and
  licence; `vendor.lock.toml` holds SHA-256 hashes; `vendor-sync [--check|--update]`.
  daisyUI is compiled with the Tailwind v4 CLI from nixpkgs (`build-css`); the
  built CSS is committed so `uvx` users need no Node.
- **i18n:** English and German gettext catalogs (Babel); compiled `.mo` files are
  committed; `i18n extract|update|compile|check`.
- **Distribution:**
  - `uvx --from git+https://github.com/christ0pher/bbq-me bbq-me serve`
  - the flake (uv2nix, `uv.lock` is the source of truth) exposes
    `packages.default` and `devenvModules.default`
    (`services.bbq-me.enable = true;`). No PyPI for now.
- **Runtime:** one server per project. State lives in `<main worktree>/.bbq-me/`
  (gitignored): `bbq-me.db` and `server.json` (url, port, pid, API token;
  mode 0600). The server binds to 127.0.0.1, prefers port 8765 and takes any free
  port otherwise, opens the browser through a one-time login URL (`--no-browser`
  to skip). Worktrees share the main worktree's state directory.
- **Configuration** (later wins): defaults, `[tool.bbq-me]` in
  `pyproject.toml`, `.bbq-me.toml`, `BBQ_ME_*` environment, CLI flags.
  Keys: `adr_dir` (default `docs/adr`), `port`, `host`, `database_url`, `language`.
- **Licence:** MIT.

### Consequences

- Good: zero-config start, offline UI, one pinned toolchain.
- Bad: vendored assets (Mermaid is 5 MB) and compiled CSS/translations are
  committed and must be kept in sync; CI checks all three.
- Multi-device access (phone, LAN) and real user accounts are out of scope; the
  database abstraction (ADR 0003) keeps that door open.
