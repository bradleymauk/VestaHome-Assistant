"""Single-loop async Library service; host owns registration, path and executor."""

import asyncio
import json
import logging
import math
import sqlite3
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from functools import partial

from .domain.history import HistoryError, HistoryRecord
from .domain.library import LibraryError
from .domain.library_names import LibraryNameError
from .domain.message import LogicalMessage
from .domain.publication import PublishStatus
from .history_installation import PUBLICATION_DATABASE, HistoryInstallation
from .history_publication import publish_playground as publish_with_history
from .library_catalog_repository import CatalogRepository
from .library_database import LibraryStorageError
from .library_installation import InstallationRepository
from .library_pages import PageCursor
from .library_receipts import ORDER_IDS, OperationToken
from .library_work import LibraryWork

_LOGGER = logging.getLogger(__name__)
_STORAGE_FAILURE_CODES = frozenset(
    {
        "attribution_unavailable",
        "catalog_candidate_requires_fresh_transaction",
        "catalog_maintenance_unavailable",
        "catalog_startup_required",
        "catalog_transaction_required",
        "content_archive_read_only",
        "invalid_owned_merge_extension",
        "library_busy",
        "library_not_ready",
        "library_store_missing",
        "invalid_library_store",
        "unsupported_library_schema",
        "library_unavailable",
        "library_closed",
        "library_shutdown_incomplete",
        "library_validation_incomplete",
        "mixed_recovery_unavailable",
        "unsupported_library_metadata",
    }
)


def _unexpected_failure(error):
    """Fixed categories/codes only: never exception text, traceback or SQL/path."""
    category = "unexpected"
    code = 0
    if isinstance(error, sqlite3.Error):
        category = "sqlite"
        value = getattr(error, "sqlite_errorcode", 0)
        code = value if type(value) is int else 0
    elif isinstance(error, TimeoutError):
        category = "timeout"
    elif isinstance(error, OSError):
        category = "os"
        code = error.errno if type(error.errno) is int else 0
    else:
        for kind, label in (
            (ValueError, "value"),
            (TypeError, "type"),
            (LookupError, "lookup"),
            (RuntimeError, "runtime"),
            (AssertionError, "assertion"),
            (MemoryError, "memory"),
        ):
            if isinstance(error, kind):
                category = label
                break
    _LOGGER.error("Unexpected Library worker failure: category=%s code=%d", category, code)


@dataclass(frozen=True, slots=True, repr=False)
class _Outcome:
    """Detached tasks return safe failures, avoiding shielded-exception logging."""

    value: object = None
    failure: str | None = None
    storage: bool = True
    history: bool = False


def _publish_with_history(
    repository,
    history,
    record,
    current_revision,
    history_revision,
    attribution,
    schedule,
    activity,
    replacement,
):
    owner, authority = _playground_owner(repository, history)
    return publish_with_history(
        history.repository,
        owner,
        record,
        current_revision,
        history_revision,
        access=authority,
        attribution=attribution,
        schedule=schedule,
        activity=activity,
        replacement=replacement,
    )


def _playground_owner(repository, history):
    from .connected_library_repository import is_connected_repository
    from .native_playground_authority import access

    owner = repository.repository if isinstance(repository, InstallationRepository) else repository
    if not is_connected_repository(owner):
        raise LibraryError("unsupported_connected_library")
    if not isinstance(history, HistoryInstallation):
        raise HistoryError("history_not_configured")
    return owner, access(owner)


def _get_playground(repository, history):
    _, authority = _playground_owner(repository, history)
    current = history.get_playground()
    authority.check()
    return current


def _publish_playground_current(repository, history, message, revision, rotation=None):
    from .history_publication import publish_current

    owner, authority = _playground_owner(repository, history)
    return publish_current(
        history,
        message,
        revision,
        owner.now,
        before_commit=authority.check,
        rotation=rotation,
    )


def _start_repository(repository):
    from .content_backup import is_content_archive

    if is_content_archive(repository.database._path.parent):
        raise LibraryStorageError("content_archive_read_only")
    return repository.validate_startup()


def _backup_content(
    repository,
    history,
    schedules,
    destination,
    timeout,
    attribution=None,
):
    from .content_backup import BackupError, backup
    from .schedule_store import ScheduleStore

    directory = repository.database._path.parent
    if (
        type(history) is not HistoryInstallation
        or type(schedules) is not ScheduleStore
        or repository.database._path != directory / "library.sqlite3"
        or history._store._path != directory / PUBLICATION_DATABASE
        or schedules.path != history._store._path
        or (
            attribution is not None and attribution.path != directory / "action-attribution.sqlite3"
        )
    ):
        raise BackupError("invalid_content_backup_owners")
    return backup(directory, destination, timeout=timeout)


def _history_request(
    history,
    payload,
    attribution=None,
    resolve_actor=None,
    *,
    include_saver=False,
    before_commit=None,
):
    from .author_presentation import present
    from .history_wire import dispatch
    from .owned_merge_history import authors

    encoded = dispatch(history, payload, before_commit=before_commit)
    # Dispatch already performs fresh store admission. An empty projection has
    # no author/saver subjects, so a second admitted read cannot decorate it.
    document = json.loads(encoded)
    if document.get("entries") == [] and not any(
        key in document for key in ("record", "entry", "id")
    ):
        return encoded
    repository = getattr(history, "repository", history)
    imported = authors(repository) if hasattr(repository, "_run") else {}
    return present(
        encoded,
        attribution,
        resolve_actor=resolve_actor,
        imported_actors=imported,
        include_saver=include_saver,
    )


def _freeze(value):
    """Take a bounded immutable admission snapshot without JSON or database work."""
    from .domain.hashtags import HashtagSet

    if type(value) is HashtagSet:
        return value
    if value is None or type(value) is bool or isinstance(value, LogicalMessage):
        return value
    if type(value) in (HistoryRecord, PublishStatus):
        # These exact domain types are immutable and already bounded/validated.
        # No dictionary, browser payload or arbitrary enum gains admission.
        return value
    if type(value) is int and 0 <= value <= 2**63 - 1:
        return value
    if type(value) is str and len(value) <= 320:
        return value
    if type(value) in (tuple, list) and len(value) <= ORDER_IDS:
        if all(type(part) is str and len(part) == 36 for part in value):
            return tuple(value)
    if type(value) is OperationToken:
        if (
            type(value.collection_id) is str
            and len(value.collection_id) == 36
            and type(value.sequence) is int
            and 1 <= value.sequence <= 2**63 - 1
            and type(value.nonce) is str
            and len(value.nonce) == 36
        ):
            return value
    if type(value) is PageCursor:
        if (
            type(value.collection_id) is str
            and len(value.collection_id) == 36
            and type(value.generation) is int
            and 0 <= value.generation <= 2**63 - 1
            and type(value.position) is int
            and 0 <= value.position <= 2**63 - 1
            and type(value.identity) is str
            and len(value.identity) == 36
            and type(value.scope) in (tuple, list)
            and len(value.scope) == 3
            and all(
                part is None or type(part) is bool or (type(part) is str and len(part) <= 36)
                for part in value.scope
            )
        ):
            return replace(value, scope=tuple(value.scope))
    raise LibraryError("invalid_operation")


class LibraryService:
    """Own bounded queued work, four parallel readers and one exclusive writer.

    executor(callable) must return an awaitable completing only when that callable
    finishes. The host retains executor futures through shutdown instead of
    registering them for HA background cancellation. The host owns the executor.
    Caller cancellation never cancels the retained task; host teardown must drain
    this owner before ending the event loop/executor. No forced connection close.
    """

    def __init__(
        self,
        repository,
        executor,
        *,
        history=None,
        schedules=None,
    ):
        self._repository, self._executor = repository, executor
        self._startup_collection = None
        self._history = history
        if isinstance(repository, (CatalogRepository, InstallationRepository)):
            repository._rotation_history_resolver = self._configured_rotation_history
        self._schedules = schedules
        self.attribution_store = None
        self._loop = None
        self._worker = None
        self._work = LibraryWork(
            self._perform,
            lambda code, storage=True: _Outcome(failure=code, storage=storage),
            self._work_completed,
            self._work_idle,
        )
        self._state = "new"
        self._shutdown_tasks = None
        self._publication_tasks = {}
        self._history_tasks = set()
        self._publication_idle = asyncio.Event()
        self._publication_idle.set()
        self._backup_owner = None
        self._gateway_fences = set()
        self.backup_paused = False

    def _configured_rotation_history(self):
        from .history_installation import HistoryInstallation
        from .schedule_store import ScheduleStore

        if isinstance(self._history, HistoryInstallation):
            return self._history
        return self._schedules.history if isinstance(self._schedules, ScheduleStore) else None

    @property
    def history_configured(self):
        """Injection capability only; not proof of storage admission or readiness."""
        return self._history is not None

    @property
    def catalog_supported(self):
        """Explicit owner capability, never inferred from requested commands."""
        if isinstance(self._repository, InstallationRepository):
            return self._repository.catalog_supported
        return isinstance(self._repository, CatalogRepository)

    @property
    def state(self):
        """Payload-free admission state; not an operation's committed outcome."""
        if self._shutdown_tasks is not None and self._state != "closed":
            return "closing"
        return self._state

    def begin_shutdown(self, tasks=()):
        """Reject external work, retaining exact admitted receipt/capture owners."""
        self._on_loop()
        if self._shutdown_tasks is None:
            self._shutdown_tasks = (
                frozenset(tasks) | frozenset(self._publication_tasks) | self._history_tasks
            )
        self._retire_gateway_fences()

    @property
    def publications_blocked(self):
        return (
            self._backup_owner is not None
            or self.backup_paused
            or self._shutdown_tasks is not None
            or self._state in ("closing", "closed")
        )

    def begin_publication_history(self):
        """Keep an admitted provider or Rotation slot through its last settlement."""
        self._on_loop()
        if self._shutdown_tasks is not None or self._state in ("closing", "closed"):
            raise LibraryStorageError("library_closed")
        if self.publications_blocked:
            raise LibraryStorageError("library_busy")
        task = asyncio.current_task()
        self._publication_idle.clear()
        # The original reservation may outlive the coordinator's provider
        # scope while recording that a pre-dispatch refusal was never sent.
        self._publication_tasks[task] = self._publication_tasks.get(task, 0) + 1

    def end_publication_history(self):
        task = asyncio.current_task()
        remaining = self._publication_tasks[task] - 1
        if remaining:
            self._publication_tasks[task] = remaining
        else:
            del self._publication_tasks[task]
        self._check_publication_idle()

    def _check_publication_idle(self):
        if not self._publication_tasks and not self._history_tasks:
            self._publication_idle.set()

    def _capture_finished(self, task):
        self._history_tasks.discard(task)
        self._check_publication_idle()

    def retain_history_capture(self, task):
        """Only an already admitted physical publisher may add a late ACK writer."""
        if self.publications_blocked:
            if asyncio.current_task() not in self._publication_tasks or self._state == "closed":
                task.cancel()
                raise LibraryStorageError("library_closed")
        if self._shutdown_tasks is not None:
            self._shutdown_tasks |= {task}
        self._publication_idle.clear()
        self._history_tasks.add(task)
        task.add_done_callback(self._capture_finished)

    async def drain_publication_history(self):
        """Join publication scopes and late settlement children, not their callers' lifetimes."""
        while self._publication_tasks or self._history_tasks:
            await self._publication_idle.wait()

    def watch_gateway_commit(self, fence):
        """Loop-owned retirement on Library shutdown, never authority by itself."""
        self._admit()
        self._gateway_fences.add(fence)
        return lambda: self._gateway_fences.discard(fence)

    def _retire_gateway_fences(self):
        for fence in self._gateway_fences:
            fence.retire()

    def _check_shutdown(self):
        if self._shutdown_tasks is not None and asyncio.current_task() not in self._shutdown_tasks:
            raise LibraryStorageError("library_closed")

    def _on_loop(self):
        loop = asyncio.get_running_loop()
        if self._loop is None:
            self._loop = loop
        elif self._loop is not loop:
            raise LibraryStorageError("library_wrong_loop")

    def _finish(self, task):
        # Retrieve even detached failures: no unobserved-task exception can log
        # private callback inputs. Operation receipts own committed reconciliation.
        if task.cancelled():
            # Unexpected host cancellation cannot prove its executor has stopped.
            # Fail closed and retain ownership rather than admitting another job.
            self._state = "closing"
            return
        outcome = task.result()
        if self._worker is task:
            self._worker = None
        if self._state == "closing" and self._worker is None:
            self._state = "closed"
        elif self._state == "starting":
            self._state = "ready" if outcome.failure is None else "failed"
        elif outcome.failure is not None and outcome.storage:
            self._state = "failed"

    async def _perform(self, call):
        from .setup_work import SetupWork

        if isinstance(call, SetupWork):
            call.dispatch()
        changes = getattr(self, "refresh_changes", None)
        if changes is not None:
            changes.bind_sources()
        try:
            return _Outcome(await self._executor(call))
        except HistoryError as error:
            # History failures are separate from Library/delivery outcomes.
            # The retained task still consumes every detached exception.
            return _Outcome(failure=error.code, storage=False, history=True)
        except LibraryError as error:
            return _Outcome(failure=error.code, storage=False)
        except LibraryNameError:
            return _Outcome(failure="invalid_library_name", storage=False)
        except LibraryStorageError as error:
            return _Outcome(failure=error.code)
        except Exception as error:
            _unexpected_failure(error)
            return _Outcome(failure="library_unavailable")
        finally:
            if isinstance(call, SetupWork):
                call.returned()

    async def _wait(self, task):
        try:
            outcome = await asyncio.shield(task)
        except asyncio.CancelledError:
            self._work.cancel_queued(task)
            raise
        if outcome.failure is not None:
            if outcome.history:
                raise HistoryError(outcome.failure)
            failure = LibraryStorageError if outcome.storage else LibraryError
            raise failure(outcome.failure)
        return outcome.value

    def _queued_ready(self, owner, *, maintenance=False):
        if self.backup_paused and not maintenance:
            raise LibraryStorageError("library_busy")
        if self._state in ("closing", "closed") or (
            self._shutdown_tasks is not None and owner not in self._shutdown_tasks
        ):
            raise LibraryStorageError("library_closed")
        if self._state not in ("ready", "starting"):
            raise LibraryStorageError("library_not_ready")

    def _work_completed(self, outcome):
        previous = self._state
        if outcome is None:
            self._state = "closing"
        elif self._state == "starting":
            if outcome.failure is None:
                self._startup_collection = outcome.value.collection_id
            self._state = "ready" if outcome.failure is None else "failed"
        elif outcome.failure is not None and outcome.storage and self._state == "ready":
            self._state = "failed"
        if self._state == "failed" and previous != "failed" and outcome is not None:
            # A later carrier refusal must have a values-free causal breadcrumb.
            # Never log exception text, submitted codes, SQL, paths or payloads.
            reason = (
                outcome.failure
                if type(outcome.failure) is str and outcome.failure in _STORAGE_FAILURE_CODES
                else "other"
            )
            try:
                _LOGGER.error("Library admission closed: phase=%s reason=%s", previous, reason)
            except Exception:
                pass  # Diagnostics cannot replace the retained operation result.

    def _work_idle(self):
        if self._worker is not None and not self._worker.done():
            self._worker.set_result(_Outcome())

    def _launch(self, call, *, read=False, ready=None, maintenance=False):
        from .setup_diagnostics import setup_work

        if self._work.full_for(maintenance):
            raise LibraryStorageError("library_busy")
        if self._worker is None or self._worker.done():
            self._worker = asyncio.get_running_loop().create_future()
            self._worker.add_done_callback(self._finish)
        owner = asyncio.current_task()

        def admitted():
            self._queued_ready(owner, maintenance=maintenance)
            if ready is not None:
                ready()

        return self._work.submit(setup_work(call), admitted, read=read, maintenance=maintenance)

    async def _backup_call(self, call):
        """Trusted backup-marker writer; reserved admission never bypasses closed storage."""
        self._on_loop()
        self._check_shutdown()
        if self._state != "ready":
            raise LibraryStorageError("library_not_ready")
        return await self._wait(self._launch(call, maintenance=True))

    async def _scheduled(self, call, *, read=False, ready=None):
        self._admit()
        return await self._wait(self._launch(call, read=read, ready=ready))

    async def async_start(self):
        """Validate an existing store off-loop; failed admission can be retried."""
        self._on_loop()
        self._check_shutdown()
        if self._state in ("closing", "closed"):
            raise LibraryStorageError("library_closed")
        if self._state == "ready":
            return
        if self._worker is not None:
            raise LibraryStorageError("library_busy")
        self._state = "starting"
        await self._wait(self._launch(partial(_start_repository, self._repository)))

    async def _call(self, method, *args, **kwargs):
        return await self._typed_call(method, args, kwargs, read=False)

    async def async_storage_diagnostics(self):
        """Read aggregate storage statistics through the bounded Library worker."""
        from .diagnostic_storage import snapshot

        return await self._scheduled(
            partial(snapshot, self._repository.database, self.attribution_store), read=True
        )

    async def _read(self, method, *args, **kwargs):
        return await self._typed_call(method, args, kwargs, read=True)

    async def _typed_call(self, method, args, kwargs, *, read):
        self._admit()
        if len(args) + len(kwargs) > 8:
            raise LibraryError("invalid_operation")
        args = tuple(_freeze(value) for value in args)
        kwargs = {key: _freeze(value) for key, value in kwargs.items()}
        return await self._wait(self._launch(partial(method, *args, **kwargs), read=read))

    async def async_startup_read(self, method):
        """Startup shares normal bounded scheduling; no special retry loop."""
        return await self._call(method)

    def _admit(self):
        """One shared gate for typed callers and bounded serialized UI requests."""
        if self.backup_paused:
            raise LibraryStorageError("library_busy")
        self._on_loop()
        self._check_shutdown()
        if self._state in ("closing", "closed"):
            raise LibraryStorageError("library_closed")
        if self._work.full:
            raise LibraryStorageError("library_busy")
        if self._state != "ready":
            raise LibraryStorageError("library_not_ready")

    @asynccontextmanager
    async def publication_backup_barrier(self):
        """Fence new dispatch before changing role authority or pausing storage."""
        self._on_loop()
        self._check_shutdown()
        owner = asyncio.current_task()
        if self.publications_blocked or self._state != "ready" or owner in self._publication_tasks:
            raise LibraryStorageError("library_not_ready")
        self._backup_owner = owner
        try:
            await self.drain_publication_history()
            self._check_shutdown()
            yield
        finally:
            self._backup_owner = None

    async def async_pause_for_backup(self):
        """Preserve the publication fence across the transition to a full SQL pause."""
        if self._backup_owner is not asyncio.current_task():
            async with self.publication_backup_barrier():
                await self._pause_sql()
        else:
            await self._pause_sql()

    async def _pause_sql(self):
        self._on_loop()
        self._check_shutdown()
        if self.backup_paused or self._state != "ready":
            raise LibraryStorageError("library_not_ready")
        self.backup_paused = True
        self._retire_gateway_fences()
        if self._worker is not None:
            await self._wait(self._worker)

    async def async_get_playground(self):
        """Read one durable virtual board without any provider operation."""
        return await self._read(partial(_get_playground, self._repository, self._history))

    async def async_publish_playground(self, message, revision):
        """Commit one revision-checked virtual Current update, never a device send."""
        from .publication_scope import ROTATION_DELIVERY

        delivery = ROTATION_DELIVERY.get()
        return await self._call(
            partial(_publish_playground_current, self._repository, self._history),
            message,
            revision,
            delivery.settlement if delivery is not None else None,
        )

    def _history_owner(self):
        if self._history is None:
            raise HistoryError("history_not_configured")
        return self._history

    async def async_start_history(self):
        """Admit an explicitly supplied existing store, never create or reset one."""
        return await self._call(self._history_owner().validate_startup)

    async def async_history_metadata(self):
        """Read bounded summaries on the shared worker, without board payloads."""
        return await self._read(self._history_owner().list_metadata)

    async def async_prepare_history_capture(self):
        """Reserve first-use History only for an explicit publication capture."""
        history = self._history_owner()

        def prepare():
            repository = self._repository
            if type(repository) is InstallationRepository:
                repository = repository.repository
            from .connected_library_repository import is_connected_repository
            from .native_playground_authority import access

            if is_connected_repository(repository):
                access(repository).check()
            if type(history) is HistoryInstallation:
                history.prepare_capture()

        await self._call(prepare)

    async def async_history_request(self, payload, *, before_commit=None):
        """Bounded parse/read/explicit initialization on the retained SQL worker."""
        self._admit()
        if type(payload) is not str or not 1 <= len(payload) <= 8192:
            raise HistoryError("invalid_history_request")
        authors = getattr(self, "history_authors", None)
        return await self._wait(
            self._launch(
                partial(
                    _history_request,
                    self._history_owner(),
                    payload,
                    self.attribution_store,
                    authors() if authors is not None else None,
                    before_commit=before_commit,
                )
            )
        )

    async def async_history_get(self, identity, revision):
        """Read one captured logical message at the displayed History revision."""
        return await self._read(self._history_owner().get, identity, revision)

    async def async_record_history(
        self,
        record,
        status,
        *,
        original=None,
        schedule=None,
        activity=(),
    ):
        """Internal acknowledged-capture admission; never sends or retries a board."""
        if schedule is not None and schedule.store is not self._schedules:
            raise HistoryError("invalid_history_publication")
        return await self._call(
            partial(
                self._history_owner().append,
                _freeze(record),
                _freeze(status),
                original=original,
                attribution=self.attribution_store,
                schedule=schedule,
                activity=activity,
            )
        )

    async def async_schedule_request(
        self, payload, timezone, *, actor=None, computer=None, is_visible=None, before_commit=None
    ):
        """Accept a bounded socket request or decode a direct request on the worker."""
        from .schedule_wire import NATIVE_SCHEDULE_MAX_BYTES, NativeSchedulePayload, dispatch

        if self._schedules is None:
            raise LibraryError("schedules_unavailable")
        if type(payload) is not NativeSchedulePayload and (
            type(payload) is not str or len(payload) > NATIVE_SCHEDULE_MAX_BYTES
        ):
            raise LibraryError("invalid_schedule_request")

        return await self._call(
            partial(
                dispatch,
                self._schedules,
                payload,
                timezone,
                is_visible=is_visible,
                before_commit=before_commit,
                attribution=self.attribution_store,
                actor=actor,
                computer=computer,
            )
        )

    async def async_observe_history(self, record, revision):
        """Only the successful-read owner calls this; not a browser append command."""
        return await self._call(self._history_owner().observe, record, revision)

    async def async_publish_with_history(
        self,
        record,
        current_revision,
        history_revision,
        *,
        schedule=None,
        activity=(),
        replacement=None,
    ):
        """Retain one atomic virtual Current/History commit through cancellation."""
        if schedule is not None and schedule.store is not self._schedules:
            raise HistoryError("invalid_history_publication")
        record, current_revision, history_revision = (
            _freeze(record),
            _freeze(current_revision),
            _freeze(history_revision),
        )
        history = self._history_owner()
        return await self._call(
            partial(
                _publish_with_history,
                self._repository,
                history,
                record,
                current_revision,
                history_revision,
                self.attribution_store,
                schedule,
                activity,
                replacement,
            ),
        )

    async def async_backup_content(self, destination, *, timeout=30):
        """Coherent content and attribution backup, never live restore."""
        return await self._call(
            partial(
                _backup_content,
                self._repository,
                self._history,
                self._schedules,
                attribution=self.attribution_store,
            ),
            destination,
            timeout,
        )

    async def async_close(self, *, timeout=5):
        """Close admission and drain; timeout/caller cancellation never stops SQL."""
        self._on_loop()
        if type(timeout) not in (float, int) or not 0 < timeout <= 60 or not math.isfinite(timeout):
            raise LibraryStorageError("invalid_library_timeout")
        if self._state == "closed":
            return
        self._state = "closing"
        self._shutdown_tasks = frozenset()
        self._retire_gateway_fences()
        worker = self._worker
        if worker is None:
            self._state = "closed"
            return
        if worker.cancelled():
            raise LibraryStorageError("library_shutdown_incomplete")
        try:
            async with asyncio.timeout(timeout):
                await asyncio.shield(worker)
        except TimeoutError:
            raise LibraryStorageError("library_shutdown_incomplete") from None
