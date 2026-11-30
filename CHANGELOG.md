# Changelog

All notable changes to bbq-me: the server and its web UI, the `bbq-me` CLI, and the Claude
Code plugin with its skills. They share one version. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/) (before 1.0, a minor version may change the CLI
and the formats). Each feature names the decision behind it in [docs/adr](docs/adr).

## [Unreleased]

## [0.1.1] - 2026-11-30

### Security

Found by the code scanning of the repository. All of it needs the server's token, which only
the user and their agent have, so this hardens bbq-me; nobody else could reach it.

- **A long line no longer stalls the server**: questions and plans were taken apart with
  patterns that needed minutes for one line of a few thousand spaces, and the server answered
  nobody meanwhile. The parsers now take time in proportion to the text.
- **The ADR lies in the repository**: `grill done --adr` and `grill revise --adr` refuse a
  path that leads out of it (`../`, an absolute path, a link). The text is stored and shown,
  and with a shared session to the team.
- **Login**: `next` only leads to a page of this server, and a token with letters outside
  ASCII is refused like any wrong token instead of failing with an error.

### Changed

- **The files of a plan are easier to tell apart**: in the Impact list of a step and in the
  list of all files in the graph view, each file has a rule above it in the colour of its
  change (new, modify, delete, rename). In the graph view the colour says what the plan
  leaves of the file. The amber badge of a rename is readable on the light page.

### Project

- **A merge into `main` is the release** (ADR 0015). `release.yml` runs for the merge, reads
  the version from the code, builds the package and makes the tag `v*` and the GitHub
  release; nobody tags by hand, and the tag is not signed any more. A pull request into
  `main` whose version is released already fails its check. `bump-version X.Y.Z` writes the
  next version into its three places, the changelog and the lock file.

### Fixed

- **Line numbers in the larger view of a diff** move with their lines. They stayed where
  they were while the diff scrolled under them, so a number no longer named its line.
- **The larger view** takes the whole window on any screen; it was capped, which left wide
  margins on a large monitor.
- **File paths are shown whole**: in a step of the plan and in the files of a step of the
  execution the path has the width of the card, and what happens to the file stands below
  it, in full. The header of a diff and the path of the ADR wrap instead of being cut off.

## [0.1.0] - 2026-11-29

The first release: everything below is new. It is a signed tag in the repository; nothing is
published to a registry, and the README gives the lines that install it from there.

### The workflow

- **Sessions** (ADR 0001, 0005): one server per repository (`bbq-me serve`), found by the
  CLI through `.bbq-me/server.json`. A session walks through grill, plan, execute, done;
  the browser follows every step live.
- **BBQing** (ADR 0006): the agent sends questions as Markdown (`grill ask`), the user
  answers one at a time with the keyboard (`1` to `9`, `0` lets the agent decide, `Enter`
  sends, untouched: the recommendation). Every answer reaches the agent at once
  (`grill wait`); follow-ups are numbered under their question (1.1, 1.2). A question may
  carry context and sources, folded away until opened.
- **Decisions** (ADR 0009, 0010): the agent writes an ADR into the repository
  (`grill done --adr`). The user reads it as a document, comments on single lines and
  approves it before the plan starts; after a rewrite (`grill revise`) the changed lines
  are marked.
- **Plan** (ADR 0005, 0008): a plan is Markdown, one `##` heading per step with a stable
  key, dependencies, risk, effort, expected files and example diffs. The user reorders
  (blocked when an order breaks a dependency), skips, comments and approves; every change is
  a revision the agent reads back (`plan show`, `plan diff`). bbq-me estimates how hard each
  step and the whole plan will be to review and says why, to the user before approval and
  to the agent when it submits. A **review gate** after a step pauses the execution there
  until the user has looked.
- **Execution** (ADR 0007, 0009, 0012): the agent links commits to steps (`exec commit`, or a
  `Plan-Step:` trailer the server finds), the user sees each diff as it arrives and comments
  on single lines. One step is shown in full beside the list of all steps; a step waiting at
  its gate has its own section, "In review". Every file the plan names says how far it is
  (planned, being changed in the working tree, committed), and files changed without a plan
  are listed. A diff opens in a larger view. The user can pause the agent at any time.
- **Comments** (ADR 0005): on the ADR and its lines, the plan and its steps, steps, commits
  and diff lines. The agent reads them (`feedback`), replies and resolves; the Comments tab
  counts the open threads.
- **Is the user looking?** (ADR 0013): bbq-me knows whether a browser tab shows the session.
  Replies that hand the turn to the user say when none does, and a waiting agent is told
  when the tab closes.
- **Several people** (ADR 0011): answers, comments, plan changes, approvals and pauses carry
  who made them; sessions belong to a project and an owner; an opt-in shared database lets
  colleagues follow and steer the same session, and several servers on one machine find
  each other.

### The agent's side

- **A Markdown CLI** (ADR 0004): every command is one request to the server; replies are
  Markdown that ends with the next step, JSON with `--json`. Exit codes say what happened:
  `0` ok, `2` refused, `3` a wait timed out, `4` no server. Every command is in
  [docs/cli.md](docs/cli.md).
- **A Claude Code plugin** with two skills, `bbq-me` (the whole flow) and `bbq-me-grill`
  (the questions and the ADR), installed from this repository's marketplace.

### Under the hood

- **Architecture** (ADR 0002, 0003): vertical slices (session, grill, plan, execution,
  feedback) that talk only through events in an outbox, handlers in the emitting
  transaction; a pure functional core per slice; hand-written SQL for SQLite (the default)
  and Postgres, no ORM. Import contracts enforce the boundaries.
- **The UI** (ADR 0001, 0007): server-rendered HTML fragments, swapped by htmx and refreshed
  by server-sent events; light and dark themes, three text sizes, English and German,
  keyboard for everything. No front-end build chain: the libraries are vendored and
  hash-locked.
- **Distribution** (ADR 0001): `uvx` from the repository, a Nix flake, and a devenv module
  (`services.bbq-me`) for other projects.

### Project

- **Branches and releases** (ADR 0014): the work happens on `develop`, `main` holds
  releases and is the default branch, a release is a signed tag `v*` on `main`. What GitHub
  is to enforce is in the repository as files, `.github/rulesets/` and `.github/settings/`,
  sent by `tools/github-settings.sh`, which changes nothing without `--apply`. CI runs for
  pull requests in the repository's own shell; `release.yml` checks a tag, builds the
  package and makes the GitHub release from this file. zizmor and actionlint lint the
  workflows, CodeQL scans them and the Python sources once the repository is public.
  [docs/RELEASING.md](docs/RELEASING.md) is the release checklist,
  [SECURITY.md](SECURITY.md) says what protects the repository and what does not,
  [CONTRIBUTING.md](CONTRIBUTING.md) how a change is made.
- **History**: the public repository starts from one commit; the commits that led there are
  written down in [docs/HISTORY.md](docs/HISTORY.md).
