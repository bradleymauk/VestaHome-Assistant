"""Server-only publication context, independent of physical transport options."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from .attribution_store import PUBLICATION_ACTOR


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


@contextmanager
def publication_scope(publisher, scope=None):
    """Bind the captured publisher and authority for one publication attempt."""
    actor = PUBLICATION_ACTOR.set(publisher)
    authority = PUBLICATION_SCOPE.set(scope)
    try:
        yield
    finally:
        PUBLICATION_SCOPE.reset(authority)
        PUBLICATION_ACTOR.reset(actor)


@contextmanager
def rotation_slot_scope(run, slot, scope=None):
    """Attach the durable occurrence identity to the physical acknowledgment."""
    from .publish_action_dispatch import ROTATION_ACTION_METADATA

    occurrence = ROTATION_ACTION_METADATA.set((str(run.id), str(slot.entry), slot.slot))
    captured = ROTATION_SLOT.set(True)
    try:
        with publication_scope(run.publisher, scope):
            yield
    finally:
        ROTATION_SLOT.reset(captured)
        ROTATION_ACTION_METADATA.reset(occurrence)


def rotation_slot_options(entry):
    transition = entry.transition
    if transition is None:
        return {}
    return {
        key: value
        for key, value in (
            ("strategy", transition.strategy),
            ("step_interval_ms", transition.step_interval_ms),
            ("step_size", transition.step_size),
        )
        if value is not None
    }


async def publish_captured_rotation_slot(coordinator, run, slot, entry, admission, *, scope=None):
    """Use the captured provider send while the Rotation owns the durable slot."""
    with rotation_slot_scope(run, slot, scope):
        publish = getattr(coordinator, "_async_publish_captured", None) or coordinator.async_publish
        await publish(entry.message, admission=admission, **rotation_slot_options(entry))
