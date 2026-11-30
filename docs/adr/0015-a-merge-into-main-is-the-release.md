# 0015: A merge into main is the release

## Status

Accepted (2026-11-30). Changes how a release is made in
[ADR 0014](0014-branches-and-releases.md): no tag by hand, no signature of the maintainer
on the tag, no ruleset for who creates a tag. The branches, the checks and the settings as
files stay as decided there.

## Context and Problem Statement

A release was a checklist of seven steps (ADR 0014): the version in three places, the lock
file, the changelog, the checks, the pull request into `main`, a signed tag made on the
maintainer's machine, and `main` back into `develop`. Only the tag started the workflow.

The second release showed what that costs. The pull request into `main` was open and green,
and the release was still a handful of commands away on the maintainer's machine, one of
which cannot be taken back. `main` receives releases only, so the merge already says
"release this": the tag said it a second time, by hand.

Two things stood in the way of letting the merge do it:

- The tag was signed with the maintainer's key. A workflow has no such key, and one stored
  as a secret would be worth more to steal than the signature is worth to have.
- The ruleset `tags-creation` let only the admin role create a tag `v*`. The token of a
  workflow has no role, so it does not bypass the rule. Letting it would take a deploy key
  or a GitHub App of our own: again a secret to store.

## Decision Outcome

- **Merging the pull request into `main` is the release.** `release.yml` runs for a push to
  `main` and for nothing else. It reads the version from the code, checks it (the same in
  its three places, with its section in the changelog, not tagged on another commit),
  builds the package, and makes the tag `vX.Y.Z` on that commit and the GitHub release from
  the changelog. Only its last job may write, and it builds and runs nothing of the project.
- **The pull request says what it will release.** The required check "main receives
  releases only" now also refuses a version that has a tag already. A pull request into
  `main` without a new version cannot be merged, so `main` never holds a change that is not
  a release.
- **The version is one command.** `bump-version X.Y.Z` writes it into its three places,
  turns the changelog's `Unreleased` into that version's section and runs `uv lock`.
  Which version it is stays a person's decision.
- **The tag is the workflow's and is not signed.** What stands behind a release is `main`
  itself: it changes only by a pull request whose checks nobody bypasses, and GitHub signs
  the merge commit it makes there.
- **`tags-creation` is removed.** A tag `v*` may be created by whoever can write to the
  repository: the owner, and a job that asks for `contents: write`, which only the release
  job does. `tags` stays: a tag `v*` is never moved or deleted, by nobody.
- **`main` back into `develop` is no longer a step.** The next pull request merges without
  it; the guide says how to do it for a tidy history.

## Consequences

- Good: a release is a version and a merge. What is released was checked by CI in exactly
  the state `main` then has, and cannot be released from anywhere but `main`: a tag starts
  nothing any more.
- Good: forgetting the version is found by a check before the merge, not by a release that
  silently does not happen.
- The maintainer's signature on the tag is gone. Someone who verified tags against the
  maintainer's key finds none from the next release on; v0.1.0 keeps its signature.
- A tag `v*` made by hand is now possible for the owner and never useful: on another commit
  it makes that version's release fail, and it cannot be removed. The guide says not to.
- The ruleset `tags-creation` has to be removed on GitHub once, by hand: the settings
  script leaves a ruleset without a file alone. Until then the release fails at the tag,
  and can be run again afterwards.
- A release run that fails (at the build, at the tag) leaves `main` ahead of the last
  release until the run is started again. It can be, as often as needed: what is there
  already is left as it is.
