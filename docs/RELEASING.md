# Releasing

The checklist a maintainer follows for a release. The decision behind it is
[ADR 0014](adr/0014-branches-and-releases.md); what protects the repository and what does
not is in [SECURITY.md](../SECURITY.md).

A release is a signed tag `vX.Y.Z` on `main`. The tag starts
[release.yml](../.github/workflows/release.yml), which checks it, builds the package and
makes the GitHub release. Nothing is published to a registry: people install from the
repository (`uvx --from git+https://github.com/christ0pher/bbq-me bbq-me`, the Claude Code
plugin marketplace, the flake), and `main` is its default branch, so what they get is what
was released.

## A release

1. **On `develop`: the version**, in three places (a test holds them equal):
   `version` in `pyproject.toml`, `__version__` in `src/bbq_me/__init__.py` and `version` in
   `plugin/.claude-plugin/plugin.json`. Then the lock file:

   ```sh
   uv lock
   ```

2. **On `develop`: the changelog.** In `CHANGELOG.md` the section `## [Unreleased]` becomes
   `## [X.Y.Z] - YYYY-MM-DD`, and a new, empty `## [Unreleased]` goes above it. The same test
   asks for the version's section.
3. **On `develop`: the checks**, then the push.

   ```sh
   devenv test
   uv run pytest -m e2e
   git push origin develop
   ```

4. **`develop` into `main`.** Which way depends on whether the rulesets are applied (see
   "Once the repository is public").

   While they are not (the repository is private, or the script has not been applied),
   `main` is moved forward by a push, without a merge commit:

   ```sh
   git switch main
   git merge --ff-only develop
   git push origin main
   ```

   Once they are, `main` takes no push: open a pull request from `develop` into `main`,
   named after the version. Every check must pass: all 5 are required, and nobody bypasses
   them on `main`. `main` takes merge commits only. Merge it.
5. **The tag**, signed ("Signing a tag" below), on the commit `main` is at:

   ```sh
   git switch main
   git pull --ff-only
   git tag -s vX.Y.Z -m "bbq-me X.Y.Z"
   git tag -v vX.Y.Z
   git push origin vX.Y.Z
   ```

   Once the rulesets are applied a tag `v*` cannot be moved or deleted. A mistake is mended
   by the next version, not by a new tag of the same name.
6. **The workflow** `release.yml` starts with the tag:
   - *the tag is a release of main*: the tag's commit is on `main`, the tag is the version
     in the three places of step 1, `CHANGELOG.md` has that version's section;
   - *the package builds and runs*: the wheel and the source distribution build, and the
     flake's package says the tag's version;
   - *the GitHub release*: the release `vX.Y.Z` with the changelog's section as its notes.

   A run that failed half way can be run again.
7. **Back to `develop`**, where `main` got a merge commit (the pull request's): `develop`
   takes it, so nothing on `main` is missing there. After a fast-forward push the two
   branches are the same commit already.

   ```sh
   git switch develop
   git merge main
   git push origin develop
   ```

## Signing a tag

`git tag -s` signs with the key git is told about, an SSH key or a GPG key. Once, in this
repository (or with `--global` for every repository):

```sh
# an SSH key (git 2.34 or later): the public key's file
git config gpg.format ssh
git config user.signingkey ~/.ssh/KEY.pub

# or a GPG key: its id
git config --unset gpg.format
git config user.signingkey KEYID
```

`git tag -v vX.Y.Z` verifies a tag. For a GPG key that needs nothing more. For an SSH key
git must know whose keys to trust: a file with a line for each signer, the signer's address
as in `user.email` followed by the public key, named in `gpg.ssh.allowedSignersFile`;
without it git cannot verify an SSH signature and says so.

```sh
git config gpg.ssh.allowedSignersFile ~/.ssh/allowed_signers
```

GitHub shows the tag as verified when the public key is on the maintainer's account: a GPG
key under Settings, "SSH and GPG keys"; an SSH key in the same place, added as a signing
key (a key that is there for authentication can be added a second time for signing).
Nothing in the repository or the workflow checks the signature (SECURITY.md).

## Once the repository is public

On GitHub's free plan the rulesets, secret scanning, private vulnerability reporting and the
approval of forks' workflows exist only for a public repository.

1. **`develop` and `main` are on GitHub**; `main` is the default branch.
2. **The settings.** Everything GitHub lets a program set is in one script, with its payloads
   under `.github/settings/` and `.github/rulesets/`:

   ```sh
   tools/github-settings.sh christ0pher/bbq-me            # prints what it would send
   tools/github-settings.sh christ0pher/bbq-me --apply    # sends it
   tools/github-settings.sh christ0pher/bbq-me            # reads the settings back
   ```

   Read the first run's output before the second. The script refuses a private repository
   and a repository without the branches `develop` and `main`. The third run shows what is
   there: every ruleset must read "as its file", and no active ruleset may be without a
   file. Run the script again whenever a payload changed, and after a job of a workflow was
   renamed (the rulesets name the jobs; `tests/test_release.py` fails when they differ).
3. **What no script sets.** Two-factor authentication on the maintainer's GitHub account;
   the signing key on that account ("Signing a tag").

From then on `main` is changed by pull requests only (step 4 of a release), a tag `v*`
stays where it is, and what the next section says holds.

## What the rules mean for the work

- **`develop` is checked on the maintainer's machine.** The maintainer pushes to `develop`
  after `devenv test` passed there (hard rule 7 of CLAUDE.md); CI does not run for those
  pushes. It runs for every pull request: a contributor's into `develop`, and the release's
  into `main`, where all 5 required checks must pass and the ruleset has no bypass. So a
  `develop` that does not pass CI cannot be released; the owner's only way around is to edit
  the ruleset, which is the thing the ruleset is there to make deliberate.
- **CodeQL runs for the first time once the repository is public.** Its two jobs are among
  the required checks, so the first pull request after the settings are applied shows
  whether the analysis works here and how long it takes. If it does not, the two `analyze`
  checks leave both ruleset files (and the list in `tests/test_release.py`), and the script
  is applied again.
- **A renamed job needs the script.** The rulesets name the jobs. After a rename, a branch
  cut before it (a `hotfix/...` from an older `main`) still reports the old names, and its
  pull request waits for the new ones for ever: bring the workflow's change into that
  branch.

## Afterwards

- The GitHub release is there, with the changelog's section, and the tag shows as verified.
- A fresh install runs: `uvx --from git+https://github.com/christ0pher/bbq-me@vX.Y.Z bbq-me version`
  prints the version.
- Once the settings are applied: `tools/github-settings.sh christ0pher/bbq-me` prints the
  settings as they are; every ruleset reads "as its file".

## A fix for a released version

A branch `hotfix/NAME` from `main` with the fix, the new version and its changelog section;
into `main` as `develop` goes (a pull request once the rulesets are applied: besides
`develop`, `main` takes only branches named `release/...` and `hotfix/...`); then the tag, and
step 7, so the fix is on `develop` too.

A version that must not be used any more stays a tag: say so in its GitHub release and in
the changelog, and release the next one.
