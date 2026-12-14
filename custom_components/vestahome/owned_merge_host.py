"""Loop/worker bridge for automatic owned content imports; never publishes."""

import json
import logging
from functools import partial
from time import monotonic
from types import SimpleNamespace

from .domain.library import LibraryError
from .owned_merge import CLOSED, RESOLVE, board

_LOGGER = logging.getLogger(__name__)
_APPLY = frozenset({"merge_apply", "merge_metadata_apply"})
_ORIGINAL = frozenset({"merge_original", "merge_metadata_original"})
_TRACED = _APPLY | _ORIGINAL | RESOLVE


async def request(host, captured, admission, fence):
    value = captured.request
    if value["op"] not in _TRACED:
        return await _request(host, captured, admission, fence.claim)
    op, kind = value["op"], value["kind"]
    _LOGGER.debug("Library merge %s (%s): request received", op, kind)

    def claim():
        fence.claim()
        _LOGGER.debug("Library merge %s (%s): commit authorized", op, kind)

    try:
        return await _request(host, captured, admission, claim)
    except Exception as error:
        _LOGGER.debug("Library merge %s (%s): failed (%s)", op, kind, type(error).__name__)
        raise


async def _request(host, captured, admission, claim):
    access, value = captured.access, captured.request
    op = value["op"]
    history_batch = op == "merge_origins" and value["entries"][0]["kind"] == "history"
    if (
        op == "merge_origins"
        and not history_batch
        or (
            op in {"merge_origin", "merge_metadata_origin"}
            and value["kind"] not in {"history", "schedule"}
        )
    ):
        return await _catalog_origin(host, access, value, admission)
    admission()
    await host._call(access.check)
    if access.actor.controller:
        raise LibraryError("connected_unauthorized")
    policy = await host._call(partial(host.repository.query, access, {"op": "policy"}))
    if policy["collection"] != value["collection"]:
        raise LibraryError("connected_policy_changed")
    if op == "merge_capabilities":
        result = dict(
            version=1,
            kinds=["category", "board", "catalog", "history", "schedule"],
            terminal_resolution=2,
        )
    elif op == "merge_schedule_prepare" or value.get("kind") == "schedule":
        from .owned_merge_schedule import request

        result = await request(host, captured, admission, SimpleNamespace(claim=claim))
    elif history_batch or value.get("kind") == "history":
        from .owned_merge_history import execute

        result = await host._call(partial(execute, host, access, value, claim))
    else:
        result = await host._call(partial(board, host.repository, access, value, claim))
    if op in _TRACED:
        outcome = result.get("state") if isinstance(result, dict) else None
        safe_outcome = outcome if outcome in ("committed", "held") else "no receipt"
        if outcome == "held":
            reason = result.get("reason")
            safe_reason = (
                reason
                if reason
                in (
                    CLOSED,
                    "merge_category_unavailable",
                    "merge_deletion_time_unavailable",
                    "merge_catalog_permission",
                    "merge_catalog_changed",
                    "merge_catalog_unavailable",
                    "merge_rotation_source",
                    "merge_schedule_context",
                    "merge_schedule_target",
                    "merge_schedule_time",
                    "merge_schedule_capacity",
                    "merge_schedule_identity",
                    "merge_schedule_source",
                )
                else "other"
            )
            _LOGGER.debug(
                "Library merge %s (%s): store returned held; reason=%s",
                op,
                value["kind"],
                safe_reason,
            )
        else:
            _LOGGER.debug(
                "Library merge %s (%s): store returned %s", op, value["kind"], safe_outcome
            )
    await host._call(access.check)
    admission()
    return json.dumps(dict(version=2, result=result), separators=(",", ":"))


async def _catalog_origin(host, access, value, admission):
    admission()
    if access.actor.controller:
        raise LibraryError("connected_unauthorized")
    # The catalog transaction checks current access before and after the read
    # and checks collection and source ownership inside the lookup.
    try:
        timing = value["op"] == "merge_origins" and _LOGGER.isEnabledFor(logging.DEBUG)
        started = monotonic() if timing else 0
        result = await host._call(partial(board, host.repository, access, value, None))
        if timing:
            _LOGGER.debug(
                "Library merge origin batch: %d entries, %.1f ms including worker wait",
                len(value["entries"]),
                (monotonic() - started) * 1000,
            )
    except LibraryError as error:
        if error.code == "connected_library_changed":
            raise LibraryError("connected_policy_changed") from None
        raise
    admission()
    return json.dumps(dict(version=2, result=result), separators=(",", ":"))
