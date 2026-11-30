"""The next version, written into every place that names it (docs/RELEASING.md, ADR 0015).

    bump-version X.Y.Z

sets the version in `pyproject.toml`, `src/bbq_me/__init__.py` and the plugin's
`plugin.json`, and turns the changelog's `Unreleased` section into the section of that
version, dated today, under a new and empty `Unreleased`. The devenv script of the same
name runs `uv lock` afterwards. Nothing is committed: the commit, the checks and the push
are the maintainer's. Merging `develop` into `main` is then the release.
"""

import datetime
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = re.compile(r"\d+\.\d+\.\d+")
UNRELEASED = "## [Unreleased]\n"


class Refused(Exception):
    """The version or a file is not what a release needs; the message says what to do."""


def numbers(version: str) -> tuple[int, ...]:
    if not VERSION.fullmatch(version):
        raise Refused(f"{version!r} is not a version: three numbers, X.Y.Z")
    return tuple(int(part) for part in version.split("."))


def released(changelog: str, version: str, day: datetime.date) -> str:
    """The changelog with `Unreleased` turned into the section of `version`."""
    if changelog.count(UNRELEASED) != 1:
        raise Refused("CHANGELOG.md needs exactly one section `## [Unreleased]`")
    before, rest = changelog.split(UNRELEASED)
    following = re.search(r"^## \[", rest, re.M)
    notes = rest[: following.start()] if following else rest
    if not notes.strip():
        raise Refused("nothing is under `Unreleased` in CHANGELOG.md: there is nothing to release")
    return f"{before}{UNRELEASED}\n## [{version}] - {day.isoformat()}\n{rest}"


def replaced(text: str, old: str, new: str, where: str) -> str:
    if text.count(old) != 1:
        raise Refused(f"{where} does not name the version as {old!r} exactly once")
    return text.replace(old, new)


def bump(root: Path, version: str, day: datetime.date) -> str:
    """Writes `version` into the four files under `root`; returns the version it replaces."""
    pyproject = root / "pyproject.toml"
    found = re.search(r'^version = "(.+)"$', pyproject.read_text(), re.M)
    if not found:
        raise Refused('pyproject.toml has no line `version = "..."`')
    current = found[1]
    if numbers(version) <= numbers(current):
        raise Refused(f"{version} is not after {current}, the version the code carries now")
    places = [
        (pyproject, f'version = "{current}"', f'version = "{version}"'),
        (root / "src/bbq_me/__init__.py", f'__version__ = "{current}"', f'__version__ = "{version}"'),
        (root / "plugin/.claude-plugin/plugin.json", f'"version": "{current}"', f'"version": "{version}"'),
    ]
    changelog = root / "CHANGELOG.md"
    # Everything is read and decided before anything is written: a refusal changes no file.
    texts = [(file, replaced(file.read_text(), old, new, file.name)) for file, old, new in places]
    texts.append((changelog, released(changelog.read_text(), version, day)))
    for file, text in texts:
        file.write_text(text)
    return current


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: bump-version X.Y.Z", file=sys.stderr)
        return 2
    version = sys.argv[1].removeprefix("v")
    try:
        current = bump(ROOT, version, datetime.date.today())
    except Refused as refusal:
        print(f"not changed: {refusal}", file=sys.stderr)
        return 1
    print(f"{current} -> {version}: pyproject.toml, src/bbq_me/__init__.py, plugin.json, CHANGELOG.md")
    print(f'Next: devenv test, uv run pytest -m e2e, commit ("bbq-me {version}"), push develop.')
    print("Merging the pull request from develop into main is the release.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
