# Security

## Supported versions

Fixes go into the newest release only; before 1.0 there are no back-ported fixes.

## Reporting a problem

Please report a vulnerability **privately**, not in a public issue: on GitHub, open the
repository's **Security** tab and choose **Report a vulnerability** (GitHub's private
vulnerability reporting), or use
<https://github.com/christ0pher/bbq-me/security/advisories/new>. Say what is affected, how to
reproduce it and what it allows. The maintainer aims to answer within a week; a fix and an
advisory follow when one is ready, crediting you unless you ask otherwise.

What counts: bbq-me is a server on your own machine (it listens on `127.0.0.1`, the CLI
talks to it with a token from `.bbq-me/server.json`, the browser with a cookie set by a
one-time login link). Anything that gets around that is a vulnerability: a web page or
another user of the machine acting on the server without the token; text an agent or a
colleague sends (questions, plans, ADRs, comments, commit messages, diffs) that runs as
script in the browser; a request that reads or writes files outside the session's
repository, or runs a command.

## What protects the repository

Two kinds of protection. The workflows are what they are as soon as they are in the
repository. The settings on GitHub are files under `.github/settings/` and
`.github/rulesets/` that `tools/github-settings.sh` sends; they are in force only once the
maintainer has applied the script, which needs a public repository
([docs/RELEASING.md](docs/RELEASING.md)): GitHub's free plan has most of them for a public
repository only. Until then this section says what is set up, not what GitHub enforces.

**The workflows**

- Every workflow's token is read-only. Two jobs ask for more, each for one thing: the upload
  of CodeQL's findings and the creation of the GitHub release. The job that creates the
  release builds and runs nothing of the project.
- Every action is pinned to a commit, and no workflow runs a fork's code with more than a
  read-only token (`pull_request_target` is not used). No expression is pasted into a
  script, so text a pull request's author chooses does not become part of one.
- Runner images are named by their version, and every job has a time limit. The jobs run in
  the repository's own shell: Python, uv and every tool at the versions `devenv.lock` pins,
  the Python dependencies at the versions and hashes `uv.lock` pins, the vendored front-end
  files checked against `vendor.lock.toml`.
- zizmor and actionlint check the workflows themselves (in `check` and in CI), CodeQL the
  workflows and the Python sources (once the repository is public).
- Dependabot proposes weekly updates of the Python dependencies and the actions, each 7
  days after its release at the earliest; security updates do not wait.
- A release is a signed tag. `release.yml` checks it (its commit is on `main`, it names the
  version the code carries, the changelog has that version), builds the package and makes
  the GitHub release. Nothing is published to a registry.

**The branches and tags, once the script is applied** (Rulesets)

- `main` (`.github/rulesets/main.json`): no deletion, no forced push, changes only by pull
  request, merged as a merge commit once every job of CI and CodeQL has passed. The ruleset
  has no bypass, for the maintainer either.
- `develop` (`.github/rulesets/develop.json`): no deletion and no forced push; no bypass.
- `develop` (`.github/rulesets/develop-pull-requests.json`): changes by pull request with the
  same checks passed. The repository's admin role bypasses this ruleset: see below.
- Tags `v*` (`.github/rulesets/tags.json`): a tag is not moved and not deleted; no bypass.
- Tags `v*` (`.github/rulesets/tags-creation.json`): a tag is created by the admin role only
  (the role bypasses the rule that forbids creating one).

**The repository's settings, once the script is applied**

- The default branch is `main`; merged head branches are deleted; auto-merge is off
  (`.github/settings/repository.json`).
- Dependabot alerts and security updates, secret scanning with push protection
  (`.github/settings/security.json`), private vulnerability reporting.
- Actions: only GitHub's own actions and the ones the workflows name may run, pinned to a
  commit (`.github/settings/actions-permissions.json`,
  `.github/settings/actions-selected.json`); the workflows' token is read-only and cannot
  approve a pull request (`.github/settings/actions-workflow.json`); a pull request from the
  fork of anyone outside the repository runs no workflow before the maintainer approved it
  (`.github/settings/actions-fork-approval.json`).

## What it does not enforce

- **One maintainer.** A pull request needs no approving review: there is nobody else to give
  one, and GitHub does not let an author approve their own pull request. The checks are the
  only review a rule asks for.
- **`develop` can be pushed to directly by the maintainer** (the admin role's bypass above),
  and by agents working with the maintainer's rights. Such a commit was checked on the
  maintainer's machine (`devenv test`), not by CI. `main` takes it only through a pull
  request whose checks nobody bypasses.
- **A release is the maintainer's word, not a rule's.** The admin role may put a tag `v*` on
  any commit, and the tag starts the `release.yml` of that commit. The workflow as it is
  here refuses a tag whose commit is not on `main`, but a commit can carry another workflow
  of that name. All it can do is make a GitHub release: nothing is published elsewhere.
- **Nothing here holds against the maintainer's own account or token.** A personal
  repository's owner can edit or remove every ruleset and setting and create tags. The rules
  guard against mistakes, against a compromised workflow or dependency and against anyone
  with less than the owner's rights; the account itself is guarded by its two-factor
  authentication, which no file here can show.
- **Signatures.** Release tags are signed by the maintainer, and GitHub shows whether it
  knows the key; no rule requires signed commits or tags, and the release workflow does not
  check a signature.
- **What CI downloads that this repository does not pin**: the runner image itself, which
  GitHub rebuilds under the same name; the Nix installer and devenv, fetched by their
  version; CodeQL's analysis tools, which its action takes from the runner image or fetches.
- **A private repository** has none of the settings above on the free plan, and CodeQL's
  analysis is skipped while it is private.
