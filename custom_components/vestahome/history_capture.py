"""Publication-owned logical captures and retained local writes; no HA or HTTP."""

import asyncio
import logging
import time
from collections import OrderedDict
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from .attribution_store import CAPACITY_REFUSED, PUBLICATION_ACTOR
from .domain.history import HistoryError, HistoryRecord, HistorySummary
from .domain.library import LibraryError
from .domain.publication import PublishStatus
from .domain.publication_content import product
from .library_database import LibraryStorageError

_LOGGER = logging.getLogger(__name__)
_RECENT = OrderedDict()
_REASONS = frozenset(
    (
        CAPACITY_REFUSED,
        "history_not_admitted",
        "history_unavailable",
        "invalid_history_registration",
        "history_store_changed",
        "stale_history",
        "history_library_changed",
        "stale_history_publication",
        "unsafe_publication_journal",
        "invalid_history_publication",
        "library_busy",
        "library_not_ready",
        "library_closed",
        "library_unavailable",
        "stale_playground",
        "connected_unauthorized",
        "connected_policy_changed",
    )
)


def capture_failure(stage, error):
    """Closed stages/codes only; one warning per key/minute, at most 32 keys."""
    if not isinstance(error, Exception):
        return
    stage = (
        stage
        if stage in {"prepare", "metadata", "virtual_commit", "physical_capture"}
        else "unknown"
    )
    code = error.code if type(error) in (HistoryError, LibraryError, LibraryStorageError) else None
    reason = code if type(code) is str and code in _REASONS else "unexpected"
    family = next(
        (
            kind.__name__
            for kind in (HistoryError, LibraryError, LibraryStorageError, TimeoutError, OSError)
            if isinstance(error, kind)
        ),
        "Exception",
    )
    now, key = time.monotonic(), (stage, reason, family)
    last = _RECENT.pop(key, float("-inf"))
    _RECENT[key] = now if now - last >= 60 else last
    if len(_RECENT) > 32:
        _RECENT.popitem(last=False)
    if now - last >= 60:
        try:
            _LOGGER.warning("VH-HISTORY-FAILED stage=%s reason=%s family=%s", *key)
        except Exception:
            pass  # Diagnostics cannot replace publication or History outcomes.


class PublishHistory:
    """Keep delivery acknowledgement independent of local History persistence."""

    def __init__(
        self,
        service,
        target_id,
        name,
        source,
        notify=lambda: None,
        *,
        clock=lambda: datetime.now(UTC),
        new_id=uuid4,
    ):
        self.service, self.target_id, self.name, self.source = service, target_id, name, source
        self.notify, self.clock, self.new_id = notify, clock, new_id
        self.status = "idle"
        self._latest = None
        self._tasks = set()
        self._closed = False
        self._observed = None

    def _time(self):
        return self.clock().astimezone(UTC).isoformat().replace("+00:00", "Z")

    def prepare(self, message):
        name = self.name()
        try:
            summary = HistorySummary(
                str(self.new_id()),
                self.target_id,
                name,
                self.source,
                self._time(),
                product(message),
            )
        except HistoryError:
            summary = HistorySummary(
                str(self.new_id()),
                self.target_id,
                "Configured board",
                self.source,
                self._time(),
                product(message),
            )
        from .publication_scope import PUBLICATION_SCOPE

        scope = PUBLICATION_SCOPE.get()
        record = HistoryRecord(
            summary, message, PUBLICATION_ACTOR.get(), scope.saver if scope else None
        )
        self._latest = record.summary.identity
        self.status = "idle"
        return record

    def _status(self, record, value):
        if not self._closed and self._latest == record.summary.identity:
            self.status = value
            try:
                self.notify()
            except Exception:
                # Presentation errors cannot reinterpret device acknowledgement.
                pass

    async def async_virtual(self, record, current_revision, *, admission=None, replacement=None):
        self._status(record, "pending")
        stage = "prepare"
        try:
            await self.service.async_prepare_history_capture()
            stage = "metadata"
            state, _ = await self.service.async_history_metadata()
            from .publication_scope import PUBLICATION_SCOPE, SCHEDULE_PUBLICATION_COMMIT

            stage = "virtual_commit"
            activity = self._publication_activity(record)
            if PUBLICATION_SCOPE.get() is not None:
                from .guarded_playground import publish

                result = await publish(
                    self.service,
                    record.message,
                    current_revision,
                    admission,
                    record=record,
                    history_revision=state.revision,
                    activity=activity,
                    replacement=replacement,
                )
            else:
                schedule = SCHEDULE_PUBLICATION_COMMIT.get()
                result = await self.service.async_publish_with_history(
                    record,
                    current_revision,
                    state.revision,
                    **({"schedule": schedule} if schedule is not None else {}),
                    **({"activity": activity} if activity else {}),
                    **({"replacement": replacement} if replacement is not None else {}),
                )
        except BaseException as error:
            capture_failure(stage, error)
            self._status(record, "failed")
            raise
        self._status(record, "saved")
        return result

    def acknowledged(self, record, *, original=None, schedule=None):
        """Start one retained local capture only after an actual physical ACK."""
        self.seed_acknowledged_readback(record.message)
        try:
            record = replace(record, summary=replace(record.summary, published_utc=self._time()))
        except Exception:
            self._status(record, "failed")
            return None
        if self._closed or len(self._tasks) >= 8:
            self._status(record, "failed")
            return None
        self._status(record, "pending")
        activity = self._publication_activity(record)
        task = asyncio.create_task(
            self._record(record, original=original, schedule=schedule, activity=activity),
            name="vestahome-publish-history",
            eager_start=False,  # Retain the child before its first shutdown-fenced SQL call.
        )
        try:
            self.service.retain_history_capture(task)
        except Exception:
            task.cancel()
            self._status(record, "failed")
            return None
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    def seed_acknowledged_readback(self, message):
        """Treat a matching read as confirmation of the acknowledged send."""
        self._observed = message

    def reset_observation(self):
        """A newly viewed target starts with a quiet read, like WPF selection."""
        self._observed = None

    async def observed(self, message, *, capture=True):
        """First/unchanged reads stay quiet; an ACK seeds readback deduplication."""
        if self._closed:
            return
        previous, self._observed = self._observed, message
        if not capture or previous is None or previous == message:
            return
        record = self.prepare(message)
        record = replace(
            record, summary=replace(record.summary, source="observed"), actor_id=None, saver=None
        )
        self._status(record, "pending")
        try:
            state, _ = await self.service.async_history_metadata()
            await self.service.async_observe_history(record, state.revision)
        except asyncio.CancelledError:
            # The retained SQL worker may still commit. Report unconfirmed local
            # capture, preserve cancellation, and never repair it with a send.
            self._status(record, "failed")
            raise
        except Exception:
            self._status(record, "failed")
            return
        self._status(record, "saved")

    def _publication_activity(self, record):
        from .activity import publication_source
        from .publication_activity import capture

        event = capture(self.service, self.target_id, source=publication_source())
        return ((record.summary.identity, event),) if event is not None else ()

    async def _record(self, record, *, original=None, schedule=None, activity=()):
        try:
            await self.service.async_prepare_history_capture()
            await self.service.async_record_history(
                record,
                PublishStatus.ACKNOWLEDGED,
                **({"original": original} if original is not None else {}),
                **({"schedule": schedule} if schedule is not None else {}),
                **({"activity": activity} if activity else {}),
            )
        except (Exception, asyncio.CancelledError) as error:
            capture_failure("physical_capture", error)
            # A local failure/cancel cannot reinterpret or repeat the device POST.
            self._status(record, "failed")
            return False
        self._status(record, "saved")
        return True

    async def async_close(self):
        self._closed = True
        if self._tasks:
            try:
                async with asyncio.timeout(60):
                    await asyncio.shield(asyncio.gather(*self._tasks))
            except TimeoutError:
                raise HistoryError("history_shutdown_incomplete") from None
