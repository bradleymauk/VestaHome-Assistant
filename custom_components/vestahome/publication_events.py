"""Ephemeral metadata-only automation events; never delivery or recovery owners."""

import asyncio
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import uuid4

from .domain.library import LibraryError
from .errors import DeliveryUncertain, LocalApiError, OperationBusy

_LOGGER = logging.getLogger(__name__)
_CURRENT = ContextVar("vestahome_publication_event_attempt", default=None)
_BLOCKED = frozenset(
    {
        "blocked",
        "quiet_hours",
        "publication_changed",
        "publication_target_unavailable",
        "publication_confirmation_required",
        "rotation_conflict",
        "rotation_execution_changed",
        "rotation_execution_unavailable",
        "rotation_empty",
        "rotation_minimum",
        "rotation_source",
        "target_unavailable",
    }
)


class PublicationEvents:
    """Borrow only HA's loop-side event bus and its native public entry identity."""

    def __init__(self, hass, entry_id, *, virtual=False):
        self.hass, self.entry_id, self.virtual = hass, entry_id, virtual

    def emit(self, publication_id, outcome, *, activity=True):
        # These are config-entry identifiers, not private Library/author IDs.
        if (
            type(self.entry_id) is not str
            or not 1 <= len(self.entry_id) <= 128
            or not self.entry_id.isascii()
            or not self.entry_id.isprintable()
            or type(self.virtual) is not bool
            or self.hass is None
            or outcome not in {"published", "publish_failed", "publish_blocked"}
        ):
            return
        from .native_action_result import record

        record(self.entry_id, outcome)
        try:
            from .activity import CONTEXT, note_activity_entry
            from .domain.history import NOTE_HISTORY_TARGET
            from .native_board_events import emit_note_outcome

            if self.entry_id == NOTE_HISTORY_TARGET:
                entry = note_activity_entry(self.hass)
                if entry is None:
                    return
                emit_note_outcome(self.hass, entry.entry_id, outcome, CONTEXT.get())
            else:
                self.hass.bus.async_fire(
                    "vestahome_" + outcome,
                    dict(
                        version=1,
                        entry_id=self.entry_id,
                        publication_id=publication_id,
                        virtual=self.virtual,
                    ),
                    **({"context": CONTEXT.get()} if CONTEXT.get() is not None else {}),
                )
        except Exception:
            # Event-bus delivery never reinterprets a provider ACK or store commit.
            _LOGGER.error("Publication outcome event could not be delivered.")
        if activity:
            self.activity(outcome)

    def activity(self, outcome):
        from .activity import CONTEXT, publication_activity_kind, publication_source

        source = publication_source()
        kind = publication_activity_kind(outcome, source)
        if kind:
            self.notify(kind, source=source, context=CONTEXT.get())

    def notify(self, kind, **details):
        """Use the logical target for live triggers and its own Activity preference."""
        from .activity import emit
        from .domain.history import NOTE_HISTORY_TARGET

        emit(self.hass, self.entry_id, kind, note=self.entry_id == NOTE_HISTORY_TARGET, **details)


class PublicationAttempt:
    """One terminal notification per actual attempt, with no persistent replay."""

    def __init__(self, target):
        self.target = target
        self.events = getattr(target, "publication_events", None)
        self.identity = str(uuid4())
        self.dispatched = False
        self.retained = False
        self.terminal = False

    def settle(self, outcome=None, *, activity=True):
        if self.terminal:
            return
        self.terminal = True
        if outcome is not None and self.events is not None:
            if activity:
                self.events.emit(self.identity, outcome)
            else:
                self.events.emit(self.identity, outcome, activity=False)

    def failure(self, error):
        if self.terminal or self.retained and isinstance(error, asyncio.CancelledError):
            return
        if isinstance(error, DeliveryUncertain | TimeoutError | asyncio.CancelledError):
            self.settle()
            if self.dispatched and (notify := getattr(self.events, "activity", None)) is not None:
                notify("uncertain")
        elif self.dispatched and isinstance(error, LocalApiError):
            self.settle("publish_failed")
        elif not self.dispatched and (
            isinstance(error, OperationBusy)
            or isinstance(error, LibraryError)
            and error.code in _BLOCKED
        ):
            self.settle("publish_blocked")
        else:
            self.settle()
            if self.dispatched and (notify := getattr(self.events, "activity", None)) is not None:
                notify("uncertain")


def begin(target):
    current = _CURRENT.get()
    attempt = (
        current
        if current is not None and current.target is target and not current.terminal
        else PublicationAttempt(target)
    )
    return attempt, _CURRENT.set(attempt)


def end(token):
    _CURRENT.reset(token)


@contextmanager
def operation(target):
    attempt, token = begin(target)
    try:
        yield attempt
    except BaseException as error:
        attempt.failure(error)
        raise
    finally:
        end(token)


def current(target):
    attempt = _CURRENT.get()
    return attempt if attempt is not None and attempt.target is target else None


def dispatched(target):
    if (attempt := current(target)) is not None:
        attempt.dispatched = True


def published(target, *, activity=True):
    if (attempt := current(target)) is not None:
        attempt.settle("published", activity=activity)


def refused(target, error):
    attempt, token = begin(target)
    try:
        attempt.failure(error)
    finally:
        end(token)
