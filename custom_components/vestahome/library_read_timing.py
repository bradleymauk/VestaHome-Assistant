"""Opt-in, values-free measurements on the connected Library scheduler."""

import json
import logging
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from time import perf_counter

from .domain.library import LibraryError
from .library_database import LibraryStorageError

_LOGGER = logging.getLogger(__name__)


def log_browser_bulk_timing(value):
    """Accept only bounded scalar diagnostics from the authenticated Library UI."""
    if type(value) is not dict or value.keys() != {
        "v",
        "client",
        "side",
        "product",
        "withDelta",
        "kind",
        "requested",
        "verified",
        "outcome",
        "firstReceiptMs",
        "lastReceiptMs",
        "settledMs",
        "countPaintMs",
    }:
        return False
    if (
        type(value["v"]) is not int
        or value["v"] != 1
        or value["client"] != "HA"
        or value["side"] != "writer"
        or value["product"] not in ("Flagship", "Note")
    ):
        return False
    kind, outcome = value["kind"], value["outcome"]
    if kind not in ("boards", "rotations") or outcome not in ("settled", "incomplete"):
        return False
    requested, verified = value["requested"], value["verified"]
    if (
        type(requested) is not int
        or type(verified) is not int
        or type(value["withDelta"]) is not int
        or not 0 <= value["withDelta"] <= verified <= requested <= 1000
        or requested < 2
        or (outcome == "settled" and verified != requested)
    ):
        return False
    first, last, settled, paint = (
        value[key] for key in ("firstReceiptMs", "lastReceiptMs", "settledMs", "countPaintMs")
    )
    if any(
        type(ms) not in (int, float) or not 0 <= ms <= 3600000
        for ms in (first, last, settled, paint)
        if ms is not None
    ):
        return False
    if (
        settled is None
        or (verified == 0 and (first is not None or last is not None))
        or (verified != 0 and (first is None or last is None or not first <= last <= settled))
        or (paint is not None and (outcome != "settled" or paint < settled))
    ):
        return False
    if _LOGGER.isEnabledFor(logging.DEBUG):
        _debug("Saved bulk move browser timing: %s", json.dumps(value, sort_keys=True))
    return True


_POLICY_TRACE = ContextVar("vestahome_policy_timing", default=None)
_EXECUTE_TRACE = ContextVar("vestahome_execute_timing", default=None)
_POLICY_STAGES = frozenset(
    {
        "authority_capture",
        "role_store",
        "sql_open",
        "transaction_setup",
        "metadata",
        "catalog_setup",
        "query",
        "verification",
        "commit",
    }
)
_EXECUTE_STAGES = _POLICY_STAGES | {
    "entry_authority",
    "commit_authority",
    "authorization",
    "delta_capture",
    "mutation",
    "peer_change",
    "receipt_encode",
    "receipt_persist",
    "delta_projection",
}


@contextmanager
def execution_trace(command=None):
    """Closed request-local Execute costs; no record, actor or payload values."""
    if not _LOGGER.isEnabledFor(logging.DEBUG):
        yield
        return
    spans = {}
    token = _EXECUTE_TRACE.set(spans)
    try:
        yield
    finally:
        _EXECUTE_TRACE.reset(token)
        label = _EXECUTIONS.get(command, "Library")
        for stage, (calls, elapsed) in spans.items():
            _debug(
                "%s | Library Execute stage %s: calls %d; elapsed %.1f ms",
                label,
                stage,
                calls,
                elapsed,
            )


def execution_stage(stage):
    spans = _EXECUTE_TRACE.get()
    if spans is None or stage not in _EXECUTE_STAGES:
        return nullcontext()
    return _policy_measure(spans, stage)


@contextmanager
def policy_trace():
    """Keep values-free spans local to one fresh policy call, never its authority."""
    if not _LOGGER.isEnabledFor(logging.DEBUG):
        yield
        return
    spans = {}
    token = _POLICY_TRACE.set(spans)
    try:
        yield
    finally:
        _POLICY_TRACE.reset(token)
        for stage, (calls, elapsed) in spans.items():
            _debug("Library policy stage %s: calls %d; elapsed %.1f ms", stage, calls, elapsed)


def policy_stage(stage):
    """Nested inclusive spans; callers must not add parent and child durations."""
    spans = _POLICY_TRACE.get()
    if spans is None:
        return execution_stage(stage)
    if spans is None or stage not in _POLICY_STAGES:
        return nullcontext()
    return _policy_measure(spans, stage)


@contextmanager
def _policy_measure(spans, stage):
    try:
        started = perf_counter()
    except Exception:
        yield
        return
    try:
        yield
    finally:
        try:
            elapsed = max(0, (perf_counter() - started) * 1000)
            calls, total = spans.get(stage, (0, 0))
            spans[stage] = (calls + 1, total + elapsed)
        except Exception:
            pass  # An optional diagnostic clock cannot replace an operation outcome.


_CATEGORY_COMMIT_REASONS = frozenset(
    {
        "connected_confirmation_required",
        "connected_library_changed",
        "connected_policy_changed",
        "connected_unauthorized",
        "duplicate_category",
        "invalid_category",
        "invalid_category_name",
        "invalid_operation",
        "invalid_operation_token",
        "operation_expired",
        "operation_mismatch",
        "operation_too_large",
        "protected_category",
        "stale_generation",
    }
)
_OPERATIONS = frozenset(
    {
        "policy",
        "categories",
        "board_category_counts",
        "items",
        "get",
        "get_boards",
        "library_metadata",
        "library_peer_delta",
        "rotation_metadata",
        "rotation_metadata_batch",
        "rotation_find_name",
        "rotation_category_review",
        "rotation_category_counts",
        "metadata_capabilities",
        "metadata_get",
        "metadata_items",
        "metadata_tags",
        "rotation_categories",
        "rotation_items",
        "rotation_get",
        "rotation_get_batch",
    }
)
_PREPARATIONS = {
    "delete": "Library board delete preparation",
    "add_category": "Library category preparation",
    "rename": "Library board rename preparation",
    "move": "Library board move preparation",
    "move_original": "Library board move preparation",
    "rotation_move": "Library rotation move preparation",
    "rotation_rename": "Library rotation rename preparation",
}
_EXECUTIONS = {
    "delete": "Library board delete execution",
    "rename": "Library board rename execution",
    "move": "Library board move execution",
    "move_original": "Library board move execution",
    "rotation_move": "Library rotation move execution",
    "rotation_rename": "Library rotation rename execution",
}
_BATCH_LABELS = {
    "delete_selected": "Library board batch delete",
    "restore_selected": "Library board batch restore",
    "purge_selected": "Library board batch purge",
    "rotation_delete_selected": "Library rotation batch delete",
    "rotation_restore_selected": "Library rotation batch restore",
    "rotation_purge_selected": "Library rotation batch purge",
}
_PREPARATIONS.update({key: label + " preparation" for key, label in _BATCH_LABELS.items()})
_EXECUTIONS.update({key: label + " execution" for key, label in _BATCH_LABELS.items()})


def _debug(template, *values):
    """Diagnostic sinks must never change a transaction or its original outcome."""
    try:
        _LOGGER.debug(template, *values)
    except Exception:
        pass


def _now():
    try:
        return perf_counter()
    except Exception:
        return None


def _duration(started, template, *labels):
    if started is None:
        return
    finished = _now()
    if finished is not None:
        _debug(template, *labels, (finished - started) * 1000)


async def scheduled_read(schedule, call, value, *, read, ready):
    """Retain scheduling, admission, cancellation and actual worker ownership."""
    if not _LOGGER.isEnabledFor(logging.DEBUG):
        return await schedule(call, read=read, ready=ready)
    op = value.get("op") if type(value) is dict else None
    if read and type(op) is str and op in _OPERATIONS:
        label = f"Library read {op}"
    elif not read and op == "prepare" and type(value.get("command")) is str:
        label = _PREPARATIONS.get(value["command"])
        if label is None:
            return await schedule(call, read=read, ready=ready)
    elif not read and op in ("execute", "direct") and type(value.get("command")) is str:
        label = _EXECUTIONS.get(value["command"])
        if label is None:
            return await schedule(call, read=read, ready=ready)
    else:
        return await schedule(call, read=read, ready=ready)
    queued = _now()
    if queued is None:
        return await schedule(call, read=read, ready=ready)
    completed = None

    def measured():
        nonlocal completed
        started = _now()
        result = call()
        finished = _now()
        if started is None or finished is None:
            return result
        completed = finished
        _debug(
            "%s: queue %.1f ms; worker %.1f ms",
            label,
            (started - queued) * 1000,
            (finished - started) * 1000,
        )
        return result

    result = await schedule(measured, read=read, ready=ready)
    if not read and completed is not None and value.get("command") in _EXECUTIONS:
        _duration(completed, "%s: return_to_loop %.1f ms", label)
    return result


def prepare(repository, authority, actor, request, *, before_commit):
    """Measure the existing authorized reservation, including its write transaction."""
    label = _PREPARATIONS.get(request["command"])
    if label is None or not _LOGGER.isEnabledFor(logging.DEBUG):
        return repository.prepare(authority, actor, **request, before_commit=before_commit)
    started = _now()
    result = repository.prepare(authority, actor, **request, before_commit=before_commit)
    _duration(started, "%s: reservation %.1f ms", label)
    return result


def query(repository, access, request):
    """Measure the existing authorized query without retaining its result."""
    op = request["op"]
    if op not in _OPERATIONS or not _LOGGER.isEnabledFor(logging.DEBUG):
        return repository.query(access, request)
    started = _now()
    result = repository.query(access, request)
    _duration(started, "Library read %s: query %.1f ms", op)
    return result


def current_policy(repository, authority, actor, request):
    """Measure the fresh-capture policy path without retaining an access decision."""
    if not _LOGGER.isEnabledFor(logging.DEBUG):
        return repository.current_policy(authority, actor, request)
    started = _now()
    result = repository.current_policy(authority, actor, request)
    _duration(started, "Library read policy: query %.1f ms")
    return result


def execute(repository, authority, actor, request, *, before_commit, include_category_delta):
    """Record a closed reason code for a category commit failure before it propagates."""
    label = _EXECUTIONS.get(request["command"])
    measured = label is not None and _LOGGER.isEnabledFor(logging.DEBUG)
    started = _now() if measured else None
    try:
        with execution_trace(request["command"]) if measured else nullcontext():
            return repository.execute(
                authority,
                actor,
                **request,
                before_commit=before_commit,
                include_category_delta=include_category_delta,
            )
    except Exception as failure:
        if request["command"] == "add_category":
            reason = "internal_error"
            if isinstance(failure, LibraryStorageError):
                reason = "storage_error"
            elif isinstance(failure, LibraryError):
                code = failure.code
                reason = (
                    code
                    if type(code) is str and code in _CATEGORY_COMMIT_REASONS
                    else "library_error"
                )
            _debug("Library category commit failed: reason=%s", reason)
        raise
    finally:
        _duration(started, "%s: commit_and_delta %.1f ms", label)


def encode(op, result):
    """Keep wire bytes identical; never include content or identities in logs."""
    return encode_with(
        op,
        lambda: json.dumps(
            dict(version=2, result=result), ensure_ascii=True, separators=(",", ":")
        ),
    )


def encode_with(op, serialize):
    """Measure one complete encoding operation, including bounded prefix selection."""
    measured = op in _OPERATIONS | {
        "prepare",
        "execute",
        "direct",
        "reconcile_direct",
    } and _LOGGER.isEnabledFor(logging.DEBUG)
    started = _now() if measured else None
    response = serialize()
    _duration(
        started,
        "Library %s %s: encoding %.1f ms",
        "write" if op in {"prepare", "execute", "direct", "reconcile_direct"} else "read",
        op,
    )
    return response
