# Releasing

What a maintainer does for a release. The decisions behind it are
[ADR 0014](adr/0014-branches-and-releases.md) (the branches) and
[ADR 0015](adr/0015-a-merge-into-main-is-the-release.md) (the merge is the release); what
protects the repository and what does not is in [SECURITY.md](../SECURITY.md).

`main` receives releases only, so merging the pull request from `develop` into `main` is
the release: the merge starts [release.yml](../.github/workflows/release.yml), which checks
the version the code carries, builds the package, and makes the tag `vX.Y.Z` and the GitHub
release. Nothing is published to a registry: people install from the repository
(`uvx --from git+https://github.com/christ0pher/bbq-me bbq-me`, the Claude Code plugin
marketplace, the flake), and `main` is its default branch, so what they get is what was
released.

## A release

1. **On `develop`: the version.**

   ```sh
   bump-version X.Y.Z
   ```

   It writes the version into its three places (`version` in `pyproject.toml`,
   `__version__` in `src/bbq_me/__init__.py`, `version` in
   `plugin/.claude-plugin/plugin.json`), turns `## [Unreleased]` in `CHANGELOG.md` into
   `## [X.Y.Z] - YYYY-MM-DD` under a new, empty `## [Unreleased]`, and runs `uv lock`. It
   refuses a version that is not after the current one, and a changelog with nothing under
   `Unreleased`. It commits nothing.
2. **On `develop`: the checks**, the commit, the push.

   ```sh
   devenv test
   uv run pytest -m e2e
   git commit -am "bbq-me X.Y.Z"
   git push origin develop
   ```

3. **The pull request from `develop` into `main`**, named after the version. Every check
   must pass: all 5 are required, and nobody bypasses them on `main`. One of them, "main
   receives releases only", also refuses a version that is released already, so a pull
   request without step 1 cannot be merged. `main` takes merge commits only.
4. **Merge it. That is the release.** The merge is a push to `main`, which starts
   `release.yml`:
   - *main carries a new version*: the version is the same in its three places, has its
     section in `CHANGELOG.md`, and has no tag on another commit;
   - *the package builds and runs*: the wheel and the source distribution build, and the
     flake's package says that version;
   - *the tag and the GitHub release*: the tag `vX.Y.Z` on the merge commit, and the release
     `vX.Y.Z` with the changelog's section as its notes.

   A run that failed half way can be run again: what is there already is left as it is.
   Once the rulesets are applied a tag `v*` cannot be moved or deleted. A mistake is mended
   by the next version, not by a new tag of the same name.

`main` now has the pull request's merge commit, which `develop` does not. The next release
merges all the same. To have the commit on `develop` too:

```sh
git switch develop
git merge main
git push origin develop
```

While the rulesets are not applied (the repository is private, or the script has not been
applied), `main` can be moved forward by a push instead of a pull request
(`git switch main && git merge --ff-only develop && git push origin main`). That push is
the release just the same.

## The tag

Nobody makes a release's tag by hand. The workflow creates it with its own token, on the
commit the merge made on `main`, so the tag is not signed. What stands behind a release
instead: the commit is on `main`, which changes only through a pull request with every
check passed, and GitHub signs the merge commit it makes for a pull request merged there.

Do not create a tag `v*` yourself. A tag of the next version on another commit makes that
version's release fail (the workflow refuses to release a version from two commits), and
the tag cannot be removed: the version is lost and the next one has to be taken.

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
3. **What no script sets.** Two-factor authentication on the maintainer's GitHub account.
4. **A ruleset whose file is gone** is left as it is by the script, which says so. It is
   removed by hand. `tags-creation` is one: it let only the admin role create a tag `v*`,
   and the release workflow's token has no role that bypasses a rule, so with it in force
   the release fails at the tag (ADR 0015).

   ```sh
   gh api repos/christ0pher/bbq-me/rulesets --jq '.[] | "\(.id) \(.name)"'
   gh api --method DELETE repos/christ0pher/bbq-me/rulesets/ID
   ```

From then on `main` is changed by pull requests only (step 3 of a release), a tag `v*`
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

- The GitHub release is there, with the changelog's section, and its tag is on `main`'s
  merge commit.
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
