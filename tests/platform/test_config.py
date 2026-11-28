"""Settings sources and the person behind a server (ADR 0001, ADR 0011)."""

import os
import subprocess
from pathlib import Path

import pytest

from bbq_me.platform.config import Settings, load_settings, user_config_path


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository whose git identity is set locally; global git config is ignored."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    return root


def _user_config(text: str) -> None:
    path = user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_the_user_config_lives_under_xdg_config_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert user_config_path() == tmp_path / "bbq-me" / "config.toml"


def test_the_user_config_comes_before_the_repository(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _user_config('shared_database_url = "postgresql://team/bbq"\nadr_dir = "adr"\nlanguage = "de"\n')
    (repo / ".bbq-me.toml").write_text('adr_dir = "docs/decisions"\n')
    monkeypatch.setenv("BBQ_ME_LANGUAGE", "en")

    settings = load_settings(repo)

    assert settings.shared_database_url == "postgresql://team/bbq"
    assert settings.adr_dir == "docs/decisions"  # the repository wins over the user
    assert settings.language == "en"  # the environment wins over both


def test_the_person_comes_from_git(repo: Path) -> None:
    _git(repo, "config", "user.name", "Alice Example")
    _git(repo, "config", "user.email", "alice@example.com")

    person = load_settings(repo).person

    assert (person.name, person.email) == ("Alice Example", "alice@example.com")
    assert person.actor == "Alice Example <alice@example.com>"


def test_the_config_overrides_the_git_identity(repo: Path) -> None:
    _git(repo, "config", "user.name", "alice")
    _git(repo, "config", "user.email", "alice@laptop.local")
    _user_config('name = "Alice Example"\nemail = "alice@example.com"\n')

    person = load_settings(repo).person

    assert person.actor == "Alice Example <alice@example.com>"


def test_false_settings_survive_the_identity_lookup(repo: Path) -> None:
    (repo / ".bbq-me.toml").write_text("open-browser = false\n")
    assert load_settings(repo).open_browser is False


def test_without_any_identity_the_person_is_user(tmp_path: Path) -> None:
    person = Settings(root=tmp_path).person
    assert (person.name, person.email, person.actor) == ("user", None, "user")


def test_an_email_alone_names_the_person(tmp_path: Path) -> None:
    person = Settings(root=tmp_path, email="bob@example.com").person
    assert (person.name, person.actor) == ("bob@example.com", "bob@example.com")
