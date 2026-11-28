"""Settings for one project (repository).

Lookup order, later wins (ADR 0001, ADR 0011):
  1. defaults
  2. the user's config, `$XDG_CONFIG_HOME/bbq-me/config.toml`
     (default `~/.config/bbq-me/config.toml`): one place per machine, e.g. for
     `name`, `email` and `shared_database_url`
  3. `[tool.bbq-me]` in the repository's pyproject.toml
  4. `.bbq-me.toml` in the repository root
  5. `BBQ_ME_*` environment variables
  6. CLI flags (passed in as `overrides`)

`name` and `email` not set anywhere come from `git config user.name` /
`user.email` in the repository: who acts through this server.

The project root is the *main* worktree, so every worktree of a repository
shares one `.bbq-me/` directory, one database and one server.
"""

import os
import socket
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

STATE_DIR = ".bbq-me"
USER_CONFIG = Path("bbq-me") / "config.toml"


class Person(BaseModel):
    """Who acts through this server: shown in the UI and told to the agent (ADR 0011)."""

    model_config = ConfigDict(frozen=True)

    name: str
    email: str | None = None

    @property
    def actor(self) -> str:
        """How events and rows record the person: `Name <email>`, or the name alone."""
        return f"{self.name} <{self.email}>" if self.email and self.email != self.name else self.name


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    root: Path
    adr_dir: str = "docs/adr"
    port: int = 8765  # preferred port; any free port if taken
    host: str = "127.0.0.1"
    database_url: str | None = None  # default: sqlite file in the state dir
    shared_database_url: str | None = None  # opt-in: sessions can be shared there (ADR 0011)
    name: str | None = None  # default: git config user.name
    email: str | None = None  # default: git config user.email
    language: str = "en"
    open_browser: bool = True

    @property
    def state_dir(self) -> Path:
        return self.root / STATE_DIR

    @property
    def database(self) -> str:
        return self.database_url or f"sqlite:///{self.state_dir / 'bbq-me.db'}"

    @property
    def home(self) -> str:
        """Where this server runs, `host:/repository/root`: the server that reads a session's repository."""
        return f"{socket.gethostname()}:{self.root}"

    @property
    def person(self) -> Person:
        """Without any name configured, the person is `user`, as before ADR 0011."""
        name = (self.name or "").strip() or (self.email or "").strip() or "user"
        return Person(name=name, email=(self.email or "").strip() or None)


_ENV = {
    "BBQ_ME_ADR_DIR": "adr_dir",
    "BBQ_ME_PORT": "port",
    "BBQ_ME_HOST": "host",
    "BBQ_ME_DATABASE_URL": "database_url",
    "BBQ_ME_SHARED_DATABASE_URL": "shared_database_url",
    "BBQ_ME_NAME": "name",
    "BBQ_ME_EMAIL": "email",
    "BBQ_ME_LANGUAGE": "language",
}


def project_root(start: Path) -> Path:
    """The main worktree of the git repository containing `start`, else `start` itself."""
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=start,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except subprocess.CalledProcessError, FileNotFoundError:
        return start.resolve()
    common_dir = Path(common)
    # `<main>/.git` for normal repositories; a bare repository has no worktree root.
    return common_dir.parent if common_dir.name == ".git" else start.resolve()


def user_config_path() -> Path:
    """The user's config file: `$XDG_CONFIG_HOME/bbq-me/config.toml`, else under `~/.config`."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / USER_CONFIG


def git_identity(root: Path) -> dict[str, str]:
    """`name` and `email` from git's config as seen in `root`; missing ones are left out."""
    found: dict[str, str] = {}
    for field, key in (("name", "user.name"), ("email", "user.email")):
        try:
            value = subprocess.run(
                ["git", "config", "--get", key], cwd=root, capture_output=True, text=True, check=True
            ).stdout.strip()
        except subprocess.CalledProcessError, FileNotFoundError:
            continue
        if value:
            found[field] = value
    return found


def _git_out(path: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=path, capture_output=True, text=True, check=True).stdout.strip()
    except subprocess.CalledProcessError, FileNotFoundError, NotADirectoryError:
        return ""


def git_remote(path: Path) -> str | None:
    """The URL of `origin`, else of the first remote, of the repository at `path`; None without one."""
    if url := _git_out(path, "remote", "get-url", "origin"):
        return url
    names = _git_out(path, "remote").splitlines()
    return (_git_out(path, "remote", "get-url", names[0].strip()) or None) if names else None


def _read_toml(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text()) if path.exists() else {}


def _normalise(table: dict[str, Any]) -> dict[str, Any]:
    return {key.replace("-", "_"): value for key, value in table.items()}


def load_settings(start: Path | None = None, overrides: dict[str, Any] | None = None) -> Settings:
    root = project_root(start or Path.cwd())
    values: dict[str, Any] = {}
    values |= _normalise(_read_toml(user_config_path()))
    values |= _normalise(_read_toml(root / "pyproject.toml").get("tool", {}).get("bbq-me", {}))
    values |= _normalise(_read_toml(root / ".bbq-me.toml"))
    values |= {field: os.environ[env] for env, field in _ENV.items() if env in os.environ}
    values |= {key: value for key, value in (overrides or {}).items() if value is not None}
    for field, value in git_identity(root).items():
        if not values.get(field):
            values[field] = value
    return Settings(root=root, **values)
