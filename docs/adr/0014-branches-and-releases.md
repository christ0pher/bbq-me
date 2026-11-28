# 0014: Two branches, protected releases

## Status

Accepted (2026-11-28). Replaces the trunk-based flow of hard rule 7 (commits
straight to `main`, CI only on release tags).

## Context and Problem Statement

Until now every commit went to `main`, checked locally with `devenv test`, and
GitHub Actions ran only when a `v*` tag was pushed. That was right while the
repository was private and had one user. With a public repository `main` is
what people install: `uvx --from git+https://github.com/christ0pher/bbq-me`
and the Claude Code plugin marketplace both read the default branch. Every
everyday commit would be a release, nothing kept a tag from being moved or
`main` from being rewritten, and the check ran only after a tag existed.

## Decision Outcome

- **`development`** is where the work happens: small commits, pushed only
  after `devenv test` (= `check`) passed at that commit, locally. No CI.
- **`main`** is what is released, and stays the default branch. It changes
  only through a pull request from `development`, merged with a merge commit
  (so `development` never has to be rebased onto it).
- **A release** is a `v*` tag on `main`:
  1. On `development`: set the version in `pyproject.toml`,
     `src/bbq_me/__init__.py` and `plugin/.claude-plugin/plugin.json`
     (then `uv lock`), commit, push.
  2. Open the pull request `development` → `main`; merge it when the checks
     are green.
  3. Tag the merge commit `vX.Y.Z` and push the tag.
- **CI stays a release guardrail**, never the check for everyday work. It runs
  on pull requests into `main` and on `v*` tags: `devenv test`, the built CSS,
  the browser tests, `nix flake check`. For a tag it also checks that the
  commit is on `main` and that the tag names the version the code reports.
- **Rulesets** live in `.github/rulesets/*.json` and are applied with
  `tools/rulesets.sh` (GitHub allows rulesets on public repositories, or with
  GitHub Pro):
  - `main`: no deletion, no force push, changes only through a pull request
    (merge commits, review threads resolved, no approval needed: one
    maintainer), and the two CI jobs must pass.
  - `development`: no deletion, no force push.
  - tags `v*`: only repository admins create them; nobody moves or deletes
    one.

## Consequences

- Good: installing from the repository gives a released state, and a release
  cannot be changed after the fact.
- A release is three steps instead of one tag. That is the point: the check
  runs before the tag exists.
- No ruleset has a bypass for `main`: rewriting its history (a squash before
  the first public release, say) means doing it before the rulesets are
  applied, or disabling the `main` ruleset for that moment.
- Commits before this decision went straight to `main`; `development` starts
  from the same commit.
