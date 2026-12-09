"""Single-loop async Library service; host owns registration, path and executor."""

import asyncio
import json
import logging
import math
import sqlite3
from dataclasses import dataclass, replace
from functools import partial

from .domain.history import HistoryError, HistoryRecord
from .domain.library import LibraryError
from .domain.library_names import LibraryNameError
from .domain.message import LogicalMessage
from .domain.publication import PublishStatus
from .history_backup import backup as backup_history
from .history_installation import HistoryInstallation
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
        "adoption_receipts_unavailable",
        "attribution_unavailable",
        "catalog_candidate_requires_fresh_transaction",
        "catalog_maintenance_unavailable",
        "catalog_startup_required",
        "catalog_transaction_required",
        "content_restore_pending",
        "library_upgrade_failed",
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


def _dispatch(repository, payload):
    if isinstance(repository, InstallationRepository):
        repository = repository.repository
    from .connected_library_repository import is_connected_repository

    if is_connected_repository(repository):
        raise LibraryError("unsupported_connected_library")
    if isinstance(repository, CatalogRepository):
        from .library_catalog_wire import dispatch
    else:
        from .library_wire import dispatch
    return dispatch(repository, payload)


def _publish_with_history(repository, history, record, current_revision, history_revision):
    if isinstance(repository, InstallationRepository):
        repository = repository.repository
    if isinstance(history, HistoryInstallation):
        history = history.repository
    from .connected_library_repository import is_connected_repository
    from .native_playground_storage import access

    current = access(repository) if is_connected_repository(repository) else None
    return publish_with_history(
        history, repository, record, current_revision, history_revision, access=current
    )


def _backup_history(repository, history, destination, timeout):
    if isinstance(repository, InstallationRepository):
        repository = repository.repository
    return backup_history(history, repository, destination, timeout=timeout)


def _start_repository(repository):
    # A partial or not-yet-approved offline restore must never become first use.
    from .setup_work import validation_section

    with validation_section("restore_gate"):
        from .content_backup import PENDING

        marker = repository.database._path.parent / PENDING
        if marker.exists() or marker.is_symlink():
            raise LibraryStorageError("content_restore_pending")
    return repository.validate_startup()


def _backup_content(
    repository,
    history,
    templates,
    schedules,
    destination,
    timeout,
    attribution=None,
    profiles=None,
    adoption=None,
):
    from .content_backup import BackupError, backup
    from .library_adoption_receipts import FILENAME, AdoptionReceiptStore
    from .schedule_store import ScheduleStore
    from .template_store import TemplateStore

    directory = repository.database._path.parent
    if (
        type(history) is not HistoryInstallation
        or type(templates) is not TemplateStore
        or type(schedules) is not ScheduleStore
        or repository.database._path != directory / "library.sqlite3"
        or history._store._path != directory / "history.sqlite3"
        or templates.path != directory / "templates.sqlite3"
        or schedules.path != directory / "schedules.sqlite3"
        or (
            attribution is not None and attribution.path != directory / "action-attribution.sqlite3"
        )
        or (profiles is not None and profiles.path != directory / "user-profiles.json")
        or (
            adoption is not None
            and (
                type(adoption) is not AdoptionReceiptStore or adoption.path != directory / FILENAME
            )
        )
    ):
        raise BackupError("invalid_content_backup_owners")
    return backup(directory, destination, timeout=timeout, require_adoption=adoption is not None)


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
        templates=None,
        schedules=None,
        adoption_receipts=None,
    ):
        self._repository, self._executor = repository, executor
        self._startup_collection = None
        self._history = history
        self._templates = templates
        self._schedules = schedules
        self._adoption_receipts = adoption_receipts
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
        self._publication_tasks = set()
        self._history_tasks = set()
        self._gateway_fences = set()
        self._adoption_fences = set()
        self.backup_paused = False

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
            self._shutdown_tasks = frozenset(tasks) | self._publication_tasks | self._history_tasks
        self._retire_gateway_fences()

    def begin_publication_history(self):
        """Register the exact physical publisher before it can dispatch."""
        self._on_loop()
        self._check_shutdown()
        if self._state in ("closing", "closed"):
            raise LibraryStorageError("library_closed")
        task = asyncio.current_task()
        self._publication_tasks.add(task)

    def end_publication_history(self):
        self._publication_tasks.discard(asyncio.current_task())

    def retain_history_capture(self, task):
        """Only an already admitted physical publisher may add a late ACK writer."""
        if self._shutdown_tasks is not None:
            if asyncio.current_task() not in self._publication_tasks or self._state == "closed":
                task.cancel()
                raise LibraryStorageError("library_closed")
            self._shutdown_tasks |= {task}
        self._history_tasks.add(task)
        task.add_done_callback(self._history_tasks.discard)

    async def drain_publication_history(self):
        """Wait parents first, then all ACK writers they retained; never cancel SQL."""
        while tasks := self._publication_tasks | self._history_tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def watch_gateway_commit(self, fence):
        """Loop-owned retirement on Library shutdown, never authority by itself."""
        self._admit()
        self._gateway_fences.add(fence)
        return lambda: self._gateway_fences.discard(fence)

    def _retire_gateway_fences(self):
        for fence in self._gateway_fences:
            fence.retire()

    def watch_adoption_commit(self, fence):
        """Retain adoption-specific revocation without closing ordinary edit grants."""
        remove = self.watch_gateway_commit(fence)
        self._adoption_fences.add(fence)

        def cleanup():
            self._adoption_fences.discard(fence)
            remove()

        return cleanup

    def retire_adoption_commits(self):
        """Disable fences immediately; an already claimed COMMIT remains uncertain."""
        self._on_loop()
        for fence in self._adoption_fences:
            fence.retire()

    async def async_validate_adoption(self, store):
        """Read-only admission through the retained worker; never initialize receipts."""
        from .library_adoption_receipts import FILENAME, AdoptionReceiptStore
        from .library_adoption_snapshot import snapshot

        self._admit()
        if type(store) is not AdoptionReceiptStore or store.path != (
            self._repository.database._path.parent / FILENAME
        ):
            raise LibraryError("adoption_unavailable")
        # Preserve the independent expectation for backup even if validation,
        # delivery or later disable fails and both participant files disappear.
        self._adoption_receipts = store

        def validate():
            try:
                snapshot(self._repository, store)
            except Exception:
                # An unavailable optional participant must not poison ordinary
                # Library reads/edits or disclose filesystem/SQL metadata.
                raise LibraryError("adoption_unavailable") from None

        await self._wait(self._launch(validate))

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
        metadata = await self._wait(self._launch(partial(_start_repository, self._repository)))
        self._startup_collection = metadata.collection_id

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

    async def async_pause_for_backup(self):
        """Close new SQL admission, retire permits, and drain the actual retained worker."""
        self._on_loop()
        self._check_shutdown()
        if self.backup_paused or self._state != "ready":
            raise LibraryStorageError("library_not_ready")
        self.backup_paused = True
        self._retire_gateway_fences()
        self.retire_adoption_commits()
        if self._worker is not None:
            await self._wait(self._worker)

    async def async_request(self, payload, *, actor=None):
        """Parse/hash/dispatch/serialize a bounded UI request on the same worker."""
        from .library_receipts import REQUEST_BYTES

        self._admit()
        if type(payload) is not str or not 1 <= len(payload) <= REQUEST_BYTES:
            raise LibraryError("invalid_library_request")
        from .attribution_requests import request

        call = partial(_dispatch, self._repository, payload)
        return await self._wait(
            self._launch(
                partial(
                    request, call, self.attribution_store, actor, payload, library=self._repository
                )
            )
        )

    async def async_prepare(self, command, *args, **kwargs):
        """Reserve a request-bound token; no implicit new-action retries."""
        return await self._call(self._repository.prepare, command, *args, **kwargs)

    async def async_gateway_read(self, identity, request, expected=None):
        """Host-only read via the existing single retained worker, never new authority.

        Only an authorized LibraryReadSession should compose this with delivery.
        Cancellation retains the worker; ordinary reads/writes share its busy gate.
        """
        from .gateway_library_reader import read_snapshot, validate_inputs

        self._admit()
        validate_inputs(identity, request, expected)
        return await self._wait(
            self._launch(
                partial(read_snapshot, self._repository, identity, request, expected), read=True
            )
        )

    async def async_gateway_portable_read(self, identity, request, expected=None):
        """Portable response through the same retained owner, without new grants."""
        from .gateway_library_portable import read_portable, validate_portable_inputs

        self._admit()
        validate_portable_inputs(identity, request, expected)
        return await self._wait(
            self._launch(
                partial(read_portable, self._repository, identity, request, expected), read=True
            )
        )

    async def async_gateway_mutation(self, identity, binding, request, phase, token, fence):
        """Explicit writer composition only, sharing the single retained SQL worker."""
        from .gateway_library_mutations import mutate, validate_inputs

        self._admit()
        validate_inputs(identity, binding, request, phase, token, fence)
        return await self._wait(
            self._launch(
                partial(mutate, self._repository, identity, binding, request, phase, token, fence)
            )
        )

    async def async_gateway_adoption(self, identity, binding, store, envelope, fence):
        """Opt-in adoption shares the retained SQL worker and shutdown boundary."""
        from .gateway_library_adoption import adopt, validate_inputs
        from .library_adoption_receipts import AdoptionReceiptStore

        self._admit()
        validate_inputs(identity, binding, envelope, fence)
        if type(store) is not AdoptionReceiptStore or (
            self._adoption_receipts is not None and self._adoption_receipts.path != store.path
        ):
            raise LibraryError("invalid_library_adoption")
        # Retain explicit candidate composition so backup cannot silently downgrade
        # to a legacy bundle if both receipt files later disappear.
        self._adoption_receipts = store
        return await self._wait(
            self._launch(
                partial(adopt, self._repository, store, identity, binding, envelope, fence)
            )
        )

    async def async_execute(self, token, command, *args, **kwargs):
        """Execute/replay one token; cancellation is not evidence of rollback."""
        return await self._call(self._repository.execute, token, command, *args, **kwargs)

    async def async_reconcile(self, token):
        """Retrieve an original receipt after detached/unknown acknowledgement."""
        return await self._read(self._repository.reconcile, token)

    async def async_get(self, identity):
        """Retrieve one immutable complete item off-loop."""
        return await self._read(self._repository.get, identity)

    async def async_page_items(self, *, category_id=None, trashed=False, limit=32, cursor=None):
        """Retrieve one bounded immutable metadata page off-loop."""
        return await self._read(
            self._repository.page_items,
            category_id=category_id,
            trashed=trashed,
            limit=limit,
            cursor=cursor,
        )

    async def async_page_categories(self, *, limit=32, cursor=None):
        """Retrieve a bounded category metadata page off-loop."""
        return await self._read(self._repository.page_categories, limit=limit, cursor=cursor)

    async def async_get_playground(self):
        """Read one durable virtual board without any provider operation."""
        return await self._read(self._repository.get_playground)

    async def async_publish_playground(self, message, revision):
        """Commit one revision-checked virtual Current update, never a device send."""
        return await self._call(self._repository.publish_playground, message, revision)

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
            from .native_playground_storage import access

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
        return await self._wait(
            self._launch(
                partial(
                    _history_request,
                    self._history_owner(),
                    payload,
                    self.attribution_store,
                    getattr(self, "history_author", None),
                    before_commit=before_commit,
                )
            )
        )

    async def async_history_get(self, identity, revision):
        """Read one captured logical message at the displayed History revision."""
        return await self._read(self._history_owner().get, identity, revision)

    async def async_templates_request(self, payload):
        """Read/render or explicitly mutate starter metadata on the shared worker."""
        from .domain.template_presets import PresetError
        from .template_wire import dispatch

        self._admit()
        if self._templates is None or type(payload) is not str or not 1 <= len(payload) <= 8192:
            raise PresetError("templates_unavailable")
        return await self._wait(
            self._launch(
                partial(
                    dispatch,
                    self._templates,
                    payload,
                    library=self._repository,
                    attribution=self.attribution_store,
                )
            )
        )

    async def async_record_history(self, record, status, revision):
        """Internal acknowledged-capture admission; never sends or retries a board."""
        record, status, revision = _freeze(record), _freeze(status), _freeze(revision)
        from .attribution_requests import history

        return await self._call(
            partial(
                history,
                partial(self._history_owner().append, record, status, revision),
                self.attribution_store,
                record,
            )
        )

    async def async_schedule_request(
        self, payload, timezone, *, actor=None, computer=None, is_visible=None, before_commit=None
    ):
        """Strict scheduling codecs and SQL stay on the existing retained worker."""
        from .schedule_wire import dispatch

        if self._schedules is None or type(payload) is not str or len(payload) > 16384:
            raise LibraryError("schedules_unavailable")
        from .attribution_requests import request

        return await self._call(
            partial(
                request,
                partial(
                    dispatch,
                    self._schedules,
                    payload,
                    timezone,
                    is_visible=is_visible,
                    before_commit=before_commit,
                ),
                self.attribution_store,
                actor,
                payload,
                schedule=True,
                computer=computer,
            )
        )

    async def async_observe_history(self, record, revision):
        """Only the successful-read owner calls this; not a browser append command."""
        return await self._call(self._history_owner().observe, record, revision)

    async def async_publish_with_history(self, record, current_revision, history_revision):
        """Retain one atomic virtual Current/History commit through cancellation."""
        record, current_revision, history_revision = (
            _freeze(record),
            _freeze(current_revision),
            _freeze(history_revision),
        )
        history = self._history_owner()
        from .attribution_requests import history as attributed_history

        return await self._call(
            partial(
                attributed_history,
                partial(
                    _publish_with_history,
                    self._repository,
                    history,
                    record,
                    current_revision,
                    history_revision,
                ),
                self.attribution_store,
                record,
            ),
        )

    async def async_backup_history(self, destination, *, timeout=30):
        """Create an explicit private verified pair on the same retained worker."""
        return await self._call(
            partial(_backup_history, self._repository, self._history_owner()), destination, timeout
        )

    async def async_backup_content(self, destination, *, timeout=30):
        """Coherent content and attribution backup, never live restore."""
        return await self._call(
            partial(
                _backup_content,
                self._repository,
                self._history,
                self._templates,
                self._schedules,
                attribution=self.attribution_store,
                profiles=getattr(self, "legacy_profiles", None),
                adoption=self._adoption_receipts,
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
