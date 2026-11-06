"""Server-only publication context, independent of physical transport options."""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, repr=False)
class PublicationScope:
    access: object
    scheduled: bool = False
    expected_run: object = None
    confirmed: bool = False
    preflight: object = None
    saver: tuple[str, str] | None = None


PUBLICATION_SCOPE = ContextVar("vestahome_publication_scope", default=None)
ROTATION_SLOT = ContextVar("vestahome_rotation_slot", default=False)
