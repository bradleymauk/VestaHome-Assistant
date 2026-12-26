"""Server-only publication context, independent of physical transport options."""

import asyncio
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from dataclasses import dataclass
from functools import partial

from .attribution_store import PUBLICATION_ACTOR
from .publication_originals import VirtualOriginal


@dataclass(frozen=True, slots=True, repr=False)
class PublicationScope:
    access: object
    scheduled: bool = False
    expected_run: object = None
    confirmed: bool = False
    preflight: object = None
    saver: tuple[str, str] | None = None
    original: tuple | VirtualOriginal | None = None


PUBLICATION_SCOPE = ContextVar("vestahome_publication_scope", default=None)
SCHEDULE_PUBLICATION_COMMIT = ContextVar("vestahome_schedule_publication_commit", default=None)
ROTATION_SLOT = ContextVar("vestahome_rotation_slot", default=False)
ROTATION_DELIVERY = ContextVar("vestahome_rotation_delivery", default=None)


async def drain_publication_task(task, *, retire=None, cancellation=None):
    """Hold admission through the worker's decision, even on repeated cancellation."""
    while not task.done():
        try:
            await asyncio.wait((task,))
        except asyncio.CancelledError as error:
            if retire is not None:
                retire()
            if cancellation is None:
                cancellation = error
    try:
        return task.result()
    finally:
        if cancellation is not None:
            raise cancellation from None


class RotationDelivery:
    """Keep loop-side effects scoped to one slot until durable settlement."""

    def __init__(self, settlement=None):
        self._callbacks = []
        self.settlement = settlement

    def defer(self, callback):
        self._callbacks.append(partial(copy_context().run, callback))

    def confirmed(self):
        callbacks, self._callbacks = self._callbacks, []
        for callback in callbacks:
            callback()


@contextmanager
def publication_scope(publisher, scope=None, *, schedule=None):
    """Bind the captured publisher and authority for one publication attempt."""
    actor = PUBLICATION_ACTOR.set(publisher)
    authority = PUBLICATION_SCOPE.set(scope)
    occurrence = SCHEDULE_PUBLICATION_COMMIT.set(schedule)
    try:
        yield
    finally:
        SCHEDULE_PUBLICATION_COMMIT.reset(occurrence)
        PUBLICATION_SCOPE.reset(authority)
        PUBLICATION_ACTOR.reset(actor)


@contextmanager
def rotation_slot_scope(run, slot, scope=None):
    """Attach the durable occurrence identity to an acknowledged Rotation slot."""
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


@contextmanager
def rotation_delivery_scope(run, slot, scope=None, *, settlement=None):
    """Capture publication observers for delivery after durable slot settlement."""
    delivery = RotationDelivery(settlement)
    token = ROTATION_DELIVERY.set(delivery)
    try:
        with rotation_slot_scope(run, slot, scope):
            yield delivery
    finally:
        ROTATION_DELIVERY.reset(token)
