"""Shared fixtures. Integration tests run once per database (ADR 0003):
SQLite always, Postgres when BBQ_ME_TEST_POSTGRES_DSN is set (devenv sets it;
CI requires it with BBQ_ME_REQUIRE_POSTGRES=1)."""

import os
import secrets
import socket
import subprocess
import threading
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from urllib.parse import urlencode

import asyncpg
import httpx
import pytest
import uvicorn

from bbq_me.app import create_app
from bbq_me.platform.config import Settings

TOKEN = "test-token"
POSTGRES_DSN = os.environ.get("BBQ_ME_TEST_POSTGRES_DSN")
REQUIRE_POSTGRES = os.environ.get("BBQ_ME_REQUIRE_POSTGRES") == "1"


@pytest.fixture(autouse=True)
def _no_user_config(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never read the developer's `~/.config/bbq-me/config.toml` nor see their running
    servers in `~/.local/state/bbq-me/servers` (ADR 0011)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg-config")))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("xdg-state")))
    for env in ("BBQ_ME_SHARED_DATABASE_URL", "BBQ_ME_NAME", "BBQ_ME_EMAIL"):
        monkeypatch.delenv(env, raising=False)


def _with_search_path(dsn: str, schema: str) -> str:
    # asyncpg passes unknown DSN query parameters on as server settings.
    return f"{dsn}{'&' if '?' in dsn else '?'}{urlencode({'search_path': schema})}"


@pytest.fixture(params=["sqlite", "postgres"])
async def database_url(request: pytest.FixtureRequest, tmp_path: Path) -> AsyncIterator[str]:
    if request.param == "sqlite":
        yield f"sqlite:///{tmp_path / 'test.db'}"
        return
    if not POSTGRES_DSN:
        if REQUIRE_POSTGRES:
            pytest.fail("BBQ_ME_REQUIRE_POSTGRES=1 but BBQ_ME_TEST_POSTGRES_DSN is not set")
        pytest.skip("Postgres not configured (BBQ_ME_TEST_POSTGRES_DSN); run inside devenv")
    schema = f"t_{secrets.token_hex(6)}"
    admin = await asyncpg.connect(POSTGRES_DSN)
    try:
        await admin.execute(f'CREATE SCHEMA "{schema}"')
        yield _with_search_path(POSTGRES_DSN, schema)
    finally:
        await admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await admin.close()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repository with one commit."""
    path = tmp_path / "repo"
    path.mkdir()
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True, env=env)
    (path / "README.md").write_text("hello\n")
    subprocess.run(["git", "add", "."], cwd=path, check=True, env=env)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=path, check=True, env=env)
    return path


@pytest.fixture
def settings(tmp_path: Path, database_url: str) -> Settings:
    return Settings(root=tmp_path, database_url=database_url, open_browser=False)


@pytest.fixture
async def app(settings: Settings) -> AsyncIterator[object]:
    application = create_app(settings, TOKEN)
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def api(app: object) -> AsyncIterator[httpx.AsyncClient]:
    """API client; Markdown by default, like the CLI."""
    transport = httpx.ASGITransport(app=app)  # type: ignore[arg-type]
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"Authorization": f"Bearer {TOKEN}"}
    ) as client:
        yield client


@pytest.fixture
async def ui(app: object) -> AsyncIterator[httpx.AsyncClient]:
    """Browser-like client with the login cookie."""
    transport = httpx.ASGITransport(app=app)  # type: ignore[arg-type]
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies={"bbq_me_auth": TOKEN}) as client:
        yield client


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def live_server(tmp_path: Path) -> Iterator[str]:
    """A real server on a free port (SQLite), for CLI and browser tests."""
    settings = Settings(root=tmp_path, database_url=f"sqlite:///{tmp_path / 'live.db'}", open_browser=False)
    port = _free_port()
    application = create_app(settings, TOKEN)
    server = uvicorn.Server(
        uvicorn.Config(application, host="127.0.0.1", port=port, log_level="warning", timeout_graceful_shutdown=1)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("live server did not start")
        time.sleep(0.05)
    application.state.platform.presence.grace = 1.0  # a closed tab is noticed after 1 s here, not 10
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
