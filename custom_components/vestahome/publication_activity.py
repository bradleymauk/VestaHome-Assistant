"""Durable metadata-only handoff for committed publication Activity."""

import asyncio
import logging
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from uuid import UUID, uuid4

from .activity import (
    CONTEXT,
    PUBLICATION_SOURCES,
    activity_entry,
    publication_activity_kind,
    recording_enabled,
)
from .domain.history import HistoryError

SCHEMA = (
    "CREATE TABLE publication_activity (sequence INTEGER PRIMARY KEY, "
    "id TEXT NOT NULL UNIQUE CHECK(length(id)=36), "
    "entry_id TEXT NOT NULL CHECK(length(entry_id) BETWEEN 1 AND 128), "
    "note INTEGER NOT NULL CHECK(note IN (0,1)), "
    "source TEXT CHECK(source IN ('manual','schedule','script','rotation')), "
    "occurred_utc TEXT NOT NULL CHECK(length(occurred_utc)<=40)) STRICT"
)
PAGE_SIZE = 32
CONTEXT_LIMIT = 256
RETRY_SECONDS = 15
_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, repr=False)
class PublicationActivity:
    identity: str
    entry_id: str
    note: bool
    source: str | None
    occurred_utc: str

    @property
    def kind(self):
        return publication_activity_kind("published", self.source)


def capture(service, target_id, *, note=False, source=None):
    """Project admitted local preferences and an opaque identity on the HA loop."""
    delivery = getattr(service, "publication_activity", None)
    if delivery is None:
        return None
    return delivery.capture(target_id, note=note, source=source)


def append(connection, event):
    """Queue one event in the already-open publication settlement transaction."""
    connection.execute(
        "INSERT INTO publication_activity(id,entry_id,note,source,occurred_utc) VALUES(?,?,?,?,?)",
        (event.identity, event.entry_id, int(event.note), event.source, event.occurred_utc),
    )


def _identity(value):
    identity = UUID(value)
    return str(identity) == value and identity.version == 4


def _page(connection, _state, after):
    # The first page must surface corrupt zero/negative sequence numbers.
    # Exhaust the bounded cursor before validation. A retained error traceback
    # must not hold a read lock while an operator repairs a malformed row.
    rows = connection.execute(
        "SELECT sequence,id,entry_id,note,source,occurred_utc FROM publication_activity "
        + ("WHERE sequence>? " if after else "")
        + "ORDER BY sequence LIMIT ?",
        (after, PAGE_SIZE) if after else (PAGE_SIZE,),
    ).fetchall()
    result = []
    for sequence, identity, entry_id, note, source, occurred in rows:
        try:
            parsed = datetime.fromisoformat(occurred)
            if (
                sequence <= 0
                or not _identity(identity)
                or not 1 <= len(entry_id) <= 128
                or not entry_id.isascii()
                or not entry_id.isprintable()
                or note not in (0, 1)
                or (source is not None and source not in PUBLICATION_SOURCES)
                or parsed.utcoffset() != UTC.utcoffset(None)
                or parsed.isoformat() != occurred
            ):
                raise ValueError()
        except AttributeError, TypeError, ValueError:
            raise HistoryError("invalid_publication_activity") from None
        result.append(
            (sequence, PublicationActivity(identity, entry_id, bool(note), source, occurred))
        )
    return result


def pending_rows(connection, check):
    """Read the same bounded, verified pages as the dispatcher without delivering events."""
    after = 0
    while True:
        check()
        rows = _page(connection, None, after)
        if not rows:
            return
        yield from rows
        after = rows[-1][0]


def _delete(connection, _state, identities):
    connection.executemany(
        "DELETE FROM publication_activity WHERE id=?", ((identity,) for identity in identities)
    )


class PublicationActivityDelivery:
    """Single loop-side drain. A failed handoff retains the same opaque event ID."""

    def __init__(self, hass, history, worker):
        self.hass = hass
        self.history = history
        self.worker = worker
        self._contexts = OrderedDict()
        self.accepted = []
        self.task = None
        self.timer = None
        self.wake_pending = False
        self.closed = False

    def capture(self, target_id, *, note, source):
        try:
            entry = activity_entry(self.hass, target_id, note=note)
            if (
                entry is None
                or type(entry.entry_id) is not str
                or not 1 <= len(entry.entry_id) <= 128
                or not entry.entry_id.isascii()
                or not entry.entry_id.isprintable()
            ):
                return None
            if source not in PUBLICATION_SOURCES:
                source = None
            event = PublicationActivity(
                str(uuid4()), entry.entry_id, note, source, datetime.now(UTC).isoformat()
            )
            if not recording_enabled(entry, event.kind, note=note):
                return None
            # Keep only the exact captured metadata associated with each native
            # context. A different target with the same ID cannot borrow its cause.
            if not self.closed and (context := CONTEXT.get()) is not None:
                self._contexts[event] = context
                if len(self._contexts) > CONTEXT_LIMIT:
                    self._contexts.popitem(last=False)
            return event
        except Exception:
            return None

    def wake(self, scopes=None):
        if self.closed or scopes is not None and "publication_activity" not in scopes:
            return
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        if self.task is None:
            self.task = asyncio.create_task(self._drain(), name="vestahome-publication-activity")
        else:
            self.wake_pending = True

    async def _drain(self):
        from .activity import deliver_publication

        retry = False
        after = 0
        try:
            while not self.closed:
                # Keep accepted IDs through a failed SQL acknowledgement. The
                # next drain retries the delete before reading another page.
                if self.accepted:
                    await self.worker(partial(self._acknowledge, self.accepted))
                    self.accepted.clear()
                    if self.closed:
                        break
                rows = await self.worker(partial(self._read, after))
                if self.closed or not rows:
                    break
                after = rows[-1][0]
                for _, event in rows:
                    if deliver_publication(self.hass, event, self._contexts.get(event)):
                        self.accepted.append(event.identity)
                        self._contexts.pop(event, None)
                    else:
                        retry = True
        except HistoryError as error:
            # Startup can precede first-use History initialization.
            if error.code == "invalid_publication_activity":
                retry = True
                _LOGGER.error("Pending publication Activity needs repair. Events were retained.")
            elif error.code not in {"history_not_admitted", "history_not_configured"}:
                retry = True
                _LOGGER.warning("Committed publication Activity delivery will retry.")
        except Exception:
            retry = True
            if not self.closed:
                _LOGGER.warning("Committed publication Activity delivery will retry.")
        finally:
            self.task = None
            if not self.closed:
                if self.wake_pending:
                    self.wake_pending = False
                    self.wake()
                elif retry:
                    self.timer = asyncio.get_running_loop().call_later(RETRY_SECONDS, self.wake)

    def _read(self, after):
        return self.history()._run(lambda connection, state: _page(connection, state, after))

    def _acknowledge(self, identities):
        self.history()._run(
            lambda connection, state: _delete(connection, state, identities),
            write=True,
            refresh_scope=(),
        )

    def begin_close(self):
        self.closed = True
        self._contexts.clear()
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        return self.task
