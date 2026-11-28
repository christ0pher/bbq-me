"""`.bbq-me/server.json`: how the CLI finds the running server.

Written by `bbq-me serve` (mode 0600, it holds the API token), removed on
shutdown. A file whose process is gone is stale and ignored.

Every server also registers in the user's state directory
(`$XDG_STATE_HOME/bbq-me/servers/<pid>.json`, default under `~/.local/state`),
so `bbq-me servers` and the UI find all servers of this machine (ADR 0011).
"""

import json
import os
import secrets
import socket
from pathlib import Path

from pydantic import BaseModel

FILENAME = "server.json"


class ServerInfo(BaseModel):
    url: str
    port: int
    pid: int
    token: str
    root: str
    started_at: str


def new_token() -> str:
    return secrets.token_urlsafe(32)


def free_port(host: str, preferred: int) -> int:
    """`preferred` if it can be bound, else a port the OS picks."""
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, port))
            except OSError:
                continue
            return sock.getsockname()[1]
    raise OSError(f"no free port on {host}")


def write(state_dir: Path, info: ServerInfo) -> Path:
    return _private_write(state_dir / FILENAME, info)


def remove(state_dir: Path, pid: int) -> None:
    info = read(state_dir)
    if info is not None and info.pid == pid:
        (state_dir / FILENAME).unlink(missing_ok=True)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def user_state_dir() -> Path:
    """Where this user's running servers register: `$XDG_STATE_HOME/bbq-me/servers`."""
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "bbq-me" / "servers"


def _private_write(path: Path, info: ServerInfo) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as file:
        file.write(info.model_dump_json(indent=2))
    return path


def register(info: ServerInfo, directory: Path | None = None) -> Path:
    """Announce a running server to the user's other servers and `bbq-me servers`."""
    return _private_write((directory or user_state_dir()) / f"{info.pid}.json", info)


def unregister(pid: int, directory: Path | None = None) -> None:
    ((directory or user_state_dir()) / f"{pid}.json").unlink(missing_ok=True)


def running(directory: Path | None = None) -> list[ServerInfo]:
    """The registered servers whose process is alive, oldest first; stale entries are removed."""
    found = []
    for path in sorted((directory or user_state_dir()).glob("*.json")):
        try:
            info = ServerInfo.model_validate(json.loads(path.read_text()))
        except OSError, ValueError:
            continue
        if _alive(info.pid):
            found.append(info)
        else:
            path.unlink(missing_ok=True)
    return sorted(found, key=lambda info: info.started_at)


def read(state_dir: Path) -> ServerInfo | None:
    """The running server's info, or None when there is none (or only a stale file)."""
    path = state_dir / FILENAME
    try:
        info = ServerInfo.model_validate(json.loads(path.read_text()))
    except FileNotFoundError, ValueError:
        return None
    return info if _alive(info.pid) else None
