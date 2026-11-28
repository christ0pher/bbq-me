"""The servers of one machine find each other (ADR 0011)."""

import os
import stat
from pathlib import Path

import httpx

from bbq_me.platform import discovery
from bbq_me.platform.discovery import ServerInfo
from tests.conftest import TOKEN


def info(pid: int, root: str = "/work/app", port: int = 8765, started_at: str = "2026-11-23T10:00:00") -> ServerInfo:
    return ServerInfo(
        url=f"http://127.0.0.1:{port}", port=port, pid=pid, token="secret", root=root, started_at=started_at
    )


def test_servers_register_privately_and_stale_ones_disappear(tmp_path: Path):
    alive = discovery.register(info(os.getpid(), started_at="2026-11-23T11:00:00"), tmp_path)
    discovery.register(info(os.getppid(), root="/work/older", started_at="2026-11-23T09:00:00"), tmp_path)
    gone = discovery.register(info(2**22 + 12345, root="/work/gone"), tmp_path)  # no such process

    assert stat.S_IMODE(alive.stat().st_mode) == 0o600  # it holds the token
    assert [s.root for s in discovery.running(tmp_path)] == ["/work/older", "/work/app"]
    assert not gone.exists()

    discovery.unregister(os.getpid(), tmp_path)
    assert [s.root for s in discovery.running(tmp_path)] == ["/work/older"]


def test_the_registry_lives_under_xdg_state_home(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert discovery.user_state_dir() == tmp_path / "bbq-me" / "servers"


async def test_the_ui_links_to_the_other_servers_through_their_login(ui: httpx.AsyncClient):
    assert 'id="servers"' not in (await ui.get("/ui/servers")).text  # alone: nothing to show
    discovery.register(info(os.getpid(), root="/work/this"))  # this server itself is left out
    discovery.register(info(os.getppid(), root="/work/other-app", port=9001))
    menu = (await ui.get("/ui/servers")).text
    assert "other-app" in menu and "http://127.0.0.1:9001/login?token=secret" in menu
    assert "/work/this" not in menu and "1 other repository" in menu


async def test_each_port_has_its_own_login_cookie(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:9123") as client:
        login = await client.get("/login", params={"token": TOKEN})
        assert login.status_code == 303
        assert login.headers["set-cookie"].startswith("bbq_me_auth_9123=")
        assert (await client.get("/ui/sessions")).status_code == 200
