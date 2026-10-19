"""Single-loop async Library service; host owns registration, path and executor."""

import asyncio
import math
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
    return publish_with_history(history, repository, record, current_revision, history_revision)


def _backup_history(repository, history, destination, timeout):
    if isinstance(repository, InstallationRepository):
        repository = repository.repository
    return backup_history(history, repository, destination, timeout=timeout)


def _history_request(history, payload):
    from .history_wire import dispatch

    return dispatch(history, payload)


def _freeze(value):
    """Take a bounded immutable admission snapshot without JSON or database work."""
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
    """Own at most one executor operation with no waiting queue.

    executor(callable) must return an awaitable completing only when that callable
    finishes (for example HA's async_add_executor_job). The host owns the executor.
    Caller cancellation never cancels the retained task; host teardown must drain
    this owner before ending the event loop/executor. No forced connection close.
    """

    def __init__(self, repository, executor, *, history=None):
        self._repository, self._executor = repository, executor
        self._history = history
        self._loop = None
        self._worker = None
        self._state = "new"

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
        return self._state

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
        if self._state == "closing":
            self._state = "closed"
        elif self._state == "starting":
            self._state = "ready" if outcome.failure is None else "failed"
        elif outcome.failure is not None and outcome.storage:
            self._state = "failed"

    async def _perform(self, call):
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
        except Exception:
            return _Outcome(failure="library_unavailable")

    async def _wait(self, task):
        outcome = await asyncio.shield(task)
        if outcome.failure is not None:
            if outcome.history:
                raise HistoryError(outcome.failure)
            failure = LibraryStorageError if outcome.storage else LibraryError
            raise failure(outcome.failure)
        return outcome.value

    def _launch(self, call):
        task = asyncio.create_task(self._perform(call), name="vestahome-library", eager_start=False)
        self._worker = task
        task.add_done_callback(self._finish)
        return task

    async def async_start(self):
        """Validate an existing store off-loop; failed admission can be retried."""
        self._on_loop()
        if self._state in ("closing", "closed"):
            raise LibraryStorageError("library_closed")
        if self._worker is not None:
            raise LibraryStorageError("library_busy")
        if self._state == "ready":
            return
        self._state = "starting"
        await self._wait(self._launch(self._repository.validate_startup))

    async def _call(self, method, *args, **kwargs):
        self._admit()
        if len(args) + len(kwargs) > 8:
            raise LibraryError("invalid_operation")
        args = tuple(_freeze(value) for value in args)
        kwargs = {key: _freeze(value) for key, value in kwargs.items()}
        return await self._wait(self._launch(partial(method, *args, **kwargs)))

    def _admit(self):
        """One shared gate for typed callers and bounded serialized UI requests."""
        self._on_loop()
        if self._state in ("closing", "closed"):
            raise LibraryStorageError("library_closed")
        if self._worker is not None:
            raise LibraryStorageError("library_busy")
        if self._state != "ready":
            raise LibraryStorageError("library_not_ready")

    async def async_request(self, payload):
        """Parse/hash/dispatch/serialize a bounded UI request on the same worker."""
        from .library_receipts import REQUEST_BYTES

        self._admit()
        if type(payload) is not str or not 1 <= len(payload) <= REQUEST_BYTES:
            raise LibraryError("invalid_library_request")
        return await self._wait(self._launch(partial(_dispatch, self._repository, payload)))

    async def async_prepare(self, command, *args, **kwargs):
        """Reserve a request-bound token; no implicit new-action retries."""
        return await self._call(self._repository.prepare, command, *args, **kwargs)

    async def async_execute(self, token, command, *args, **kwargs):
        """Execute/replay one token; cancellation is not evidence of rollback."""
        return await self._call(self._repository.execute, token, command, *args, **kwargs)

    async def async_reconcile(self, token):
        """Retrieve an original receipt after detached/unknown acknowledgement."""
        return await self._call(self._repository.reconcile, token)

    async def async_get(self, identity):
        """Retrieve one immutable complete item off-loop."""
        return await self._call(self._repository.get, identity)

    async def async_page_items(self, *, category_id=None, trashed=False, limit=32, cursor=None):
        """Retrieve one bounded immutable metadata page off-loop."""
        return await self._call(
            self._repository.page_items,
            category_id=category_id,
            trashed=trashed,
            limit=limit,
            cursor=cursor,
        )

    async def async_page_categories(self, *, limit=32, cursor=None):
        """Retrieve a bounded category metadata page off-loop."""
        return await self._call(self._repository.page_categories, limit=limit, cursor=cursor)

    async def async_get_playground(self):
        """Read one durable virtual board without any provider operation."""
        return await self._call(self._repository.get_playground)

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
        return await self._call(self._history_owner().list_metadata)

    async def async_history_request(self, payload):
        """Bounded parse/read/explicit initialization on the retained SQL worker."""
        self._admit()
        if type(payload) is not str or not 1 <= len(payload) <= 8192:
            raise HistoryError("invalid_history_request")
        return await self._wait(
            self._launch(partial(_history_request, self._history_owner(), payload))
        )

    async def async_history_get(self, identity, revision):
        """Read one captured logical message at the displayed History revision."""
        return await self._call(self._history_owner().get, identity, revision)

    async def async_record_history(self, record, status, revision):
        """Internal acknowledged-capture admission; never sends or retries a board."""
        return await self._call(self._history_owner().append, record, status, revision)

    async def async_publish_with_history(self, record, current_revision, history_revision):
        """Retain one atomic virtual Current/History commit through cancellation."""
        history = self._history_owner()
        return await self._call(
            partial(_publish_with_history, self._repository, history),
            record,
            current_revision,
            history_revision,
        )

    async def async_backup_history(self, destination, *, timeout=30):
        """Create an explicit private verified pair on the same retained worker."""
        return await self._call(
            partial(_backup_history, self._repository, self._history_owner()), destination, timeout
        )

    async def async_close(self, *, timeout=5):
        """Close admission and drain; timeout/caller cancellation never stops SQL."""
        self._on_loop()
        if type(timeout) not in (float, int) or not 0 < timeout <= 60 or not math.isfinite(timeout):
            raise LibraryStorageError("invalid_library_timeout")
        if self._state == "closed":
            return
        self._state = "closing"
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
