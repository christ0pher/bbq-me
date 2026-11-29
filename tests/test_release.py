"""The release setup holds together (ADR 0014): the version is the same wherever it is written
and has its section in the changelog; the rulesets require exactly the checks the workflows
report; every action is pinned to a commit."""

import json
import re
import tomllib
from pathlib import Path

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
