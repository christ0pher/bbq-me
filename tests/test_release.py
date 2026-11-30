"""The release setup holds together (ADR 0014, 0015): the version is the same wherever it is
written and has its section in the changelog; the rulesets require exactly the checks the
workflows report; every action is pinned to a commit; a merge into main is the release, and
`bump-version` writes the next version into every place that names it."""

import datetime
import importlib.util
import json
import re
import shutil
import tomllib
from pathlib import Path

import pytest

import bbq_me

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
RULESETS = ROOT / ".github" / "rulesets"


def test_the_version_is_the_same_everywhere_and_in_the_changelog():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert bbq_me.__version__ == version
    assert json.loads((ROOT / "plugin/.claude-plugin/plugin.json").read_text())["version"] == version
    changelog = (ROOT / "CHANGELOG.md").read_text()
    assert re.search(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$", changelog, re.M)
    assert changelog.index("## [Unreleased]") < changelog.index(f"## [{version}]")


def job_names(workflow: str) -> list[str]:
    """The names a workflow's jobs report, a matrix job once per value."""
    text = (WORKFLOWS / workflow).read_text()
    names = re.findall(r"^    name: (.+?)(?:\s+#.*)?$", text, re.M)
    languages = re.search(r"^        language: \[(.+)\]$", text, re.M)
    expanded = []
    for name in names:
        if "${{ matrix.language }}" in name and languages:
            expanded += [name.replace("${{ matrix.language }}", lang.strip()) for lang in languages[1].split(",")]
        else:
            expanded.append(name)
    return expanded


def required_checks(ruleset: str) -> list[str]:
    rules = json.loads((RULESETS / f"{ruleset}.json").read_text())["rules"]
    checks = next(r for r in rules if r["type"] == "required_status_checks")
    return [c["context"] for c in checks["parameters"]["required_status_checks"]]


def test_the_rulesets_require_the_checks_the_workflows_report():
    reported = job_names("ci.yml") + job_names("codeql.yml")
    assert sorted(required_checks("main")) == sorted(reported)
    assert required_checks("develop-pull-requests") == required_checks("main")


def test_every_ruleset_has_its_name_as_its_file_and_main_has_no_bypass():
    for file in RULESETS.glob("*.json"):
        ruleset = json.loads(file.read_text())
        assert ruleset["name"] == file.stem and ruleset["enforcement"] == "active"
    for name in ("main", "develop", "tags"):
        assert json.loads((RULESETS / f"{name}.json").read_text())["bypass_actors"] == []


def test_every_action_is_pinned_to_a_commit():
    uses = [
        line.split("uses:", 1)[1].split("#")[0].strip()
        for workflow in WORKFLOWS.glob("*.yml")
        for line in workflow.read_text().splitlines()
        if line.strip().startswith(("- uses:", "uses:"))
    ]
    assert uses
    assert all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", use) for use in uses), uses


def test_the_pull_request_template_and_the_docs_name_the_branches():
    for path in ("CONTRIBUTING.md", ".github/PULL_REQUEST_TEMPLATE.md", "docs/RELEASING.md"):
        text = (ROOT / path).read_text()
        assert "`develop`" in text and "`main`" in text


def test_a_merge_into_main_is_the_release_and_only_its_last_job_may_write():
    text = (WORKFLOWS / "release.yml").read_text()
    assert re.search(r"^on:\n  push:\n    branches: \[main\]\n\n", text, re.M)  # no tag starts it
    assert re.search(r"^permissions:\n  contents: read\n", text, re.M)
    jobs = re.split(r"^  (?=[\w-]+:\n    name: )", text.split("\njobs:\n", 1)[1], flags=re.M)
    writers = [job.split(":", 1)[0] for job in jobs if "contents: write" in job]
    assert writers == ["github-release"]
    # That job creates the tag with the workflow's token, which no ruleset lets bypass a rule:
    # no ruleset may keep a tag `v*` from being created. Moving and deleting stay refused.
    for file in RULESETS.glob("*.json"):
        ruleset = json.loads(file.read_text())
        if ruleset["target"] == "tag":
            assert "creation" not in [rule["type"] for rule in ruleset["rules"]], file.name
    tags = [rule["type"] for rule in json.loads((RULESETS / "tags.json").read_text())["rules"]]
    assert {"deletion", "update", "non_fast_forward"} <= set(tags)


def test_a_pull_request_into_main_needs_a_version_that_is_not_released():
    job = (WORKFLOWS / "ci.yml").read_text().split("  release-only:\n", 1)[1]
    assert "refs/tags/v$version" in job and "released already" in job


@pytest.fixture
def bump_version():
    spec = importlib.util.spec_from_file_location("bump_version", ROOT / "tools" / "bump_version.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_bump_version_writes_the_next_version_everywhere(bump_version, tmp_path: Path):
    places = ["pyproject.toml", "src/bbq_me/__init__.py", "plugin/.claude-plugin/plugin.json", "CHANGELOG.md"]
    for place in places:
        (tmp_path / place).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / place, tmp_path / place)
    current = bbq_me.__version__
    major, minor, patch = (int(part) for part in current.split("."))
    (tmp_path / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## [Unreleased]\n\n### Fixed\n\n- A fix.\n\n## [{current}] - 2026-01-01\n\nBefore.\n"
    )
    before = {place: (tmp_path / place).read_text() for place in places}

    # Not after the current version, or not a version: refused, and no file is touched.
    for refused in (current, f"{major}.{minor}", "next", f"{major}.{minor}.{patch}-rc1"):
        with pytest.raises(bump_version.Refused):
            bump_version.bump(tmp_path, refused, datetime.date(2026, 12, 1))
    assert {place: (tmp_path / place).read_text() for place in places} == before

    new = f"{major}.{minor}.{patch + 1}"
    assert bump_version.bump(tmp_path, new, datetime.date(2026, 12, 1)) == current
    assert tomllib.loads((tmp_path / "pyproject.toml").read_text())["project"]["version"] == new
    assert f'__version__ = "{new}"' in (tmp_path / "src/bbq_me/__init__.py").read_text()
    assert json.loads((tmp_path / "plugin/.claude-plugin/plugin.json").read_text())["version"] == new
    assert (tmp_path / "CHANGELOG.md").read_text() == (
        f"# Changelog\n\n## [Unreleased]\n\n## [{new}] - 2026-12-01\n\n### Fixed\n\n- A fix.\n\n"
        f"## [{current}] - 2026-01-01\n\nBefore.\n"
    )

    # Nothing under Unreleased: nothing to release.
    with pytest.raises(bump_version.Refused, match="nothing to release"):
        bump_version.bump(tmp_path, f"{major}.{minor}.{patch + 2}", datetime.date(2026, 12, 2))
