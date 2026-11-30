# 0014: Two branches, signed releases, settings as files

## Status

Accepted (2026-11-29). Replaces the trunk-based flow of hard rule 7 (commits straight to
`main`, CI only on release tags). How a release is made was changed by
[ADR 0015](0015-a-merge-into-main-is-the-release.md): the merge into `main` is the release,
the tag is the workflow's and not signed, and the ruleset `tags-creation` is gone. What is
said about those below is how it was decided here.

## Context and Problem Statement

Until now every commit went to `main`, checked locally with `devenv test`, and GitHub
Actions ran only when a `v*` tag was pushed. That was right while the repository was private
and had one user. A public repository changes three things:

- `main` is what people install. `uvx --from git+https://github.com/christ0pher/bbq-me`, the
  Claude Code plugin marketplace and the flake all read the default branch: every everyday
  commit would be a release.
- Other people send changes. Their pull requests cannot be checked on the maintainer's
  machine first.
- Nothing kept a tag from being moved or `main` from being rewritten, and what was set on
  GitHub lived only in GitHub's settings pages.

The same questions were answered for christ0pher/simple-effects first; this decision takes
that answer over, where bbq-me does not have a reason of its own to differ.

## Decision Outcome

- **`develop`** is where the work happens: small commits, pushed by the maintainer only
  after `devenv test` (= `check`) passed at that commit, locally. Pull requests from others
  go there.
- **`main`** is what is released, and stays the default branch (simple-effects makes
  `develop` the default; here the default branch is what gets installed). It changes only
  through a pull request from `develop`, or from a branch named `release/...` or
  `hotfix/...`, merged with a merge commit.
- **A release** is a signed tag `vX.Y.Z` on `main`. The steps are in
  [docs/RELEASING.md](../RELEASING.md): the version in three places and its section in
  `CHANGELOG.md` on `develop`, the pull request into `main`, the tag, `main` back into
  `develop`. `release.yml` checks the tag (on `main`, the version the code carries, in the
  changelog), builds the package and makes the GitHub release from the changelog. Nothing
  is published to a registry.
- **CI guards what is merged, never the maintainer's everyday work.** It runs for pull
  requests into `develop` and `main`, not for pushes: `devenv test`, the built CSS, the
  browser tests and the workflows' lint in the repository's own shell, `nix flake check`,
  and a job that fails a pull request into `main` from anywhere but `develop`, `release/...`
  or `hotfix/...`. CodeQL scans the workflows and the Python sources (once the repository
  is public). `check` lints the workflows too (zizmor, actionlint).
- **What GitHub enforces is in the repository as files**, sent by
  `tools/github-settings.sh OWNER/REPO --apply` (without `--apply` it prints what it would
  send and reads the settings back). GitHub's free plan has most of it for a public
  repository only.
  - `.github/rulesets/`: `main` (no deletion, no forced push, pull requests only, merge
    commits, every check required, no bypass); `develop` (no deletion, no forced push, no
    bypass); `develop-pull-requests` (pull requests with the checks, which the admin role
    bypasses: the maintainer pushes); `tags` (a tag `v*` is never moved or deleted, no
    bypass); `tags-creation` (only the admin role creates one).
  - `.github/settings/`: the default branch and merge methods, secret scanning with push
    protection, which actions may run (GitHub's own and the ones named, pinned to a commit),
    a read-only workflow token, approval before a fork's workflows run.
  - `tests/test_release.py` holds the required checks to the jobs' names, every action to a
    pinned commit, and the three places of the version and the changelog to each other.
- **The public repository starts from one commit.** The commits before it are written down
  in [docs/HISTORY.md](../HISTORY.md), with their messages and files and without personal
  data.
- For contributors: [CONTRIBUTING.md](../../CONTRIBUTING.md), the code of conduct, issue
  forms, a pull request template, `CODEOWNERS`, Dependabot (weekly, a week's cooldown,
  into `develop`). [SECURITY.md](../../SECURITY.md) says what protects the repository and
  what does not.

## Consequences

- Good: installing from the repository gives a released state, and a release cannot be
  changed after the fact.
- A release is several steps instead of one tag. That is the point: the checks run before
  the tag exists.
- The maintainer's commits reach `develop` without CI. A `develop` that does not pass CI
  cannot be released: the pull request into `main` has no bypass.
- GitHub proposes `main` as the base of a new pull request, because it is the default
  branch. The template says to choose `develop`, and the check on `main` refuses the rest.
- The rulesets name CI's jobs: a renamed job needs the script applied again (the test says
  so first).
