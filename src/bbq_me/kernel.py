"""Pure types shared by every slice's functional core and the platform.

Only data, no IO: a slice's `core.py` may import this module, but never the
platform or another slice (ADR 0002).
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Event(BaseModel):
    """Something that happened in a slice. Its payload is the contract other slices read (docs/events.md)."""

    model_config = ConfigDict(frozen=True)

    kind: str = Field(pattern=r"^[a-z_]+\.[a-z_]+$")
    session_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    # Who caused it (ADR 0011): `Name <email>` for a person, `agent` for the agent,
    # None for the system (a handler reacting to another event, the scanner).
    actor: str | None = None

    @property
    def topic(self) -> str:
        """The emitting slice: `plan` for `plan.approved`."""
        return self.kind.split(".", 1)[0]


def person_name(actor: str) -> str:
    """The name part of an actor (`Alice Example <alice@example.com>` -> `Alice Example`)."""
    name, _, _ = actor.partition(" <")
    return name.strip() or actor


class Refused(Exception):
    """A command that is not allowed in the current state; the API answers 409 with this message."""


class NotFound(Exception):
    """The API answers 404 with this message."""
