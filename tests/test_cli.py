"""The CLI against a real server (CLI-NNN in docs/cli.md)."""

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bbq_me.cli import app
from tests.conftest import TOKEN
from tests.slices.plan.fixtures import PLAN

runner = CliRunner()


@pytest.fixture
def cli(live_server: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("BBQ_ME_URL", live_server)
    monkeypatch.setenv("BBQ_ME_TOKEN", TOKEN)
    monkeypatch.delenv("BBQ_ME_SESSION", raising=False)
    monkeypatch.chdir(tmp_path)

    def run(*args: str, input: str | None = None):
        return runner.invoke(app, list(args), input=input)

    return run


def test_cli_001_to_015_status_and_sessions(cli, repo: Path):
    status = cli("status")
    assert status.exit_code == 0 and "ADR directory: `docs/adr`" in status.output

    started = cli("--json", "session", "start", "--title", "CLI test", "--repo", str(repo))
    assert started.exit_code == 0, started.output
    sid = json.loads(started.output)["id"]
    assert cli("session", "current").output.startswith(f"# Session {sid}: CLI test")
    assert "| CLI test |" in cli("session", "list").output
    assert cli("session", "show", "s_missing").exit_code == 2


def test_cli_020_to_025_grilling(cli, repo: Path, tmp_path: Path):
    sid = json.loads(cli("--json", "session", "start", "--title", "G", "--repo", str(repo)).output)["id"]
    assert "choices:" in cli("grill", "grammar").output

    asked = cli("--session", sid, "grill", "ask", "-", input="## Pick one\nchoices: a | b\nrecommended: a\n")
    assert asked.exit_code == 0, asked.output
    waited = cli("--session", sid, "grill", "wait", "--timeout", "0.2")
    assert waited.exit_code == 3 and "No new answer yet" in waited.output
    follow = cli("--session", sid, "grill", "ask", "--after", "1", "-", input="## Why b?\n")
    assert follow.exit_code == 0 and "now numbered 1.1" in follow.output
    assert "1. Pick one" in cli("--session", sid, "grill", "answers").output

    bad = cli("--session", sid, "grill", "ask", "-", input="no questions")
    assert bad.exit_code == 2 and "no questions" in bad.output

    missing = cli("--session", sid, "grill", "done", "--adr", "docs/adr/0001.md")
    assert missing.exit_code == 2


def test_cli_030_to_047_plan_and_execution(cli, repo: Path, tmp_path: Path):
    sid = json.loads(cli("--json", "session", "start", "--title", "P", "--repo", str(repo), "--skip-grill").output)[
        "id"
    ]
    plan = tmp_path / "plan.md"
    plan.write_text(PLAN)
    assert cli("--session", sid, "plan", "submit", str(plan)).exit_code == 0
    shown = cli("--session", sid, "plan", "show")
    assert "## Extract token service {#token-service}" in shown.output
    assert cli("--session", sid, "plan", "wait", "--timeout", "0.2").exit_code == 3
    assert "0/0 steps finished" in cli("--session", sid, "exec", "status").output  # nothing approved yet
    assert cli("--session", sid, "exec", "commit", "db", "HEAD").exit_code == 2


def test_exit_code_4_without_a_server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("BBQ_ME_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("BBQ_ME_TOKEN", TOKEN)
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["session", "list"])
    assert result.exit_code == 4 and "cannot reach" in result.output


def test_cli_060_feedback_without_comments(cli, repo: Path):
    sid = json.loads(cli("--json", "session", "start", "--title", "F", "--repo", str(repo)).output)["id"]
    assert cli("--session", sid, "feedback").output == "No new comments.\n"
    assert cli("--session", sid, "feedback", "--wait", "--timeout", "0.2").exit_code == 3


def test_cli_006_lists_the_servers_of_this_machine(cli, live_server: str, tmp_path: Path):
    from bbq_me.platform import discovery

    assert "No bbq-me server runs" in cli("servers").output
    port = int(live_server.rsplit(":", 1)[1])
    discovery.register(
        discovery.ServerInfo(
            url=live_server, port=port, pid=os.getpid(), token=TOKEN, root="/work/app", started_at="2026-11-23T10:00"
        )
    )
    sid = json.loads(
        cli("--json", "session", "start", "--title", "Waiting", "--repo", str(tmp_path), "--skip-grill").output
    )
    plan = tmp_path / "plan.md"
    plan.write_text(PLAN)
    assert cli("--session", sid["id"], "plan", "submit", str(plan)).exit_code == 0  # waits for the approval
    listing = cli("servers").output
    assert f"| `/work/app` | {live_server} | 1 |" in listing


def test_cli_002_open_goes_to_the_session_and_cli_012_says_whether_a_tab_shows_it(
    cli, live_server: str, repo: Path, tmp_path: Path
):
    from bbq_me.platform import discovery
    from bbq_me.platform.config import STATE_DIR

    port = int(live_server.rsplit(":", 1)[1])
    info = discovery.ServerInfo(
        url=live_server, port=port, pid=os.getpid(), token=TOKEN, root=str(tmp_path), started_at="2026-11-26T10:00"
    )
    discovery.write(tmp_path / STATE_DIR, info)
    assert cli("open", "--print").output.strip() == f"{live_server}/login?token={TOKEN}"

    sid = json.loads(cli("--json", "session", "start", "--title", "O", "--repo", str(repo)).output)["id"]
    opened = cli("--session", sid, "open", "--print")
    assert opened.output.strip() == f"{live_server}/login?token={TOKEN}&next=%2Fui%2Fsessions%2F{sid}"

    # ADR 0013: nobody has the page open, and the agent is told where it hands the turn over.
    shown = cli("--session", sid, "session", "show")
    assert "- browser: **no tab shows this session**" in shown.output and f"/ui/sessions/{sid}" in shown.output
    assert json.loads(cli("--json", "--session", sid, "session", "show").output)["watched"] is False
    asked = cli("--session", sid, "grill", "ask", "-", input="## Pick one\nchoices: a | b\n")
    assert "**No browser tab shows this session right now**" in asked.output
    assert f"`bbq-me --session {sid} open`" in asked.output
