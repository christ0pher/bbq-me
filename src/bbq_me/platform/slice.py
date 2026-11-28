"""What a vertical slice hands to the composition root (`bbq_me.app`).

The platform knows this shape but never a concrete slice; only the composition
root imports slices, and slices never import each other (ADR 0002).
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import APIRouter

from bbq_me.platform.events import EventBus


@dataclass(frozen=True)
class Slice:
    name: str
    directory: Path
    api: APIRouter | None = None  # mounted under /api (CLI; Markdown or JSON)
    ui: APIRouter | None = None  # mounted under /ui (htmx; HTML fragments)
    subscribe: Callable[[EventBus], None] | None = None
    # Long-running tasks started with the server (e.g. a git watcher); each gets the Platform.
    background: list[Callable[[Any], Awaitable[None]]] = field(default_factory=list)

    @property
    def migrations(self) -> Path:
        return self.directory / "migrations"

    @property
    def templates(self) -> Path:
        return self.directory / "templates"
