"""Loop/worker bridge for automatic owned content imports; never publishes."""

import json
import logging
from functools import partial
from time import monotonic
from types import SimpleNamespace
from uuid import uuid4

from .connected_library_authority import ServerActor
from .domain.library import LibraryError
from .gateway_authorization import GatewayAuthorizationError, _identity
from .owned_merge import CLOSED, RESOLVE, board
from .publication_author import resolve

_LOGGER = logging.getLogger(__name__)
_APPLY = frozenset({"merge_apply", "merge_metadata_apply"})
_ORIGINAL = frozenset({"merge_original", "merge_metadata_original"})
_TRACED = _APPLY | _ORIGINAL | RESOLVE
_LEGACY = {
    "merge_legacy_close": "merge_resolve",
    "merge_metadata_legacy_close": "merge_metadata_resolve",
}


def legacy_resolution(value, parse):
    fields = dict(value)
    try:
        client = _identity(fields.pop("client", None))
    except GatewayAuthorizationError:
        raise LibraryError("invalid_operation") from None
    op = value["op"]
    request = parse(fields | {"op": _LEGACY[op]})
    if request["operation"][14] == "8":
        raise LibraryError("invalid_operation")
    return request | {"op": op, "client": client}


def _legacy_target(controller, client):
    controller.check()
    if not controller.actor.controller:
        raise LibraryError("connected_unauthorized")
    row = controller.authority.store.read()["computers"].get(client)
    if row is None or not row["approved"]:
        raise LibraryError("connected_unauthorized")
    target = controller.authority.capture(ServerActor(client, row["user"], row["token"]))
    controller.check()
    return target


async def request(host, captured, admission, fence):
    value = captured.request
    if value["op"] in {"merge_legacy_reviews", "merge_legacy_confirm"}:
        return await _review(host, captured, admission, fence)
    if value["op"] in _LEGACY:
        return await _close_legacy(host, captured.access, value, admission, fence)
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


async def _close_legacy(host, controller, value, admission, fence, *, report=None):
    admission()
    client = value["client"]
    target = await host._call(partial(_legacy_target, controller, client))
    normalized = dict(value, op=_LEGACY[value["op"]])
    del normalized["client"]

    def claim_legacy():
        controller.check()
        target.check()
        if report is not None:
            current = host.merge_recovery_reports.get(client)
            if (
                current is None
                or current[:3] != report[:3]
                or current[3] <= monotonic()
                or target.actor.digest != report[1]
                or target.revision != report[2]
            ):
                raise LibraryError("connected_policy_changed")
        fence.claim()

    return await _request(
        host,
        SimpleNamespace(access=target, request=normalized),
        admission,
        claim_legacy,
        legacy=True,
        reviewed=report is not None,
    )


def _reports(host):
    reports = host.merge_recovery_reports
    now = monotonic()
    for client, report in tuple(reports.items()):
        if report[3] <= now:
            del reports[client]
    return reports


def _observe_legacy(host, access, value, receipt):
    # A normal original lookup already carries the complete retained coordinates.
    # Keep only short-lived review metadata tied to its authenticated computer.
    reports = _reports(host)
    client = access.actor.client
    previous = reports.get(client)
    if receipt is not None:
        if previous is not None and previous[4]["operation"] == value["operation"]:
            del reports[client]
        return
    if client not in reports and len(reports) >= 64:
        return
    close_op = value["op"].replace("_original", "_legacy_close")
    closure = dict(value, op=close_op, client=client)
    same = previous is not None and previous[1:3] == (access.actor.digest, access.revision)
    review = previous[0] if same and previous[4] == closure else str(uuid4())
    reports[client] = (review, access.actor.digest, access.revision, monotonic() + 300, closure)


async def _review(host, captured, admission, fence):
    access, value = captured.access, captured.request
    admission()
    if not access.actor.controller:
        raise LibraryError("connected_unauthorized")

    def identity_snapshot():
        access.check()
        result = access.authority.store.read()
        access.check()
        return {
            client: (result.get("client_labels", {}).get(client, client), resolve(client, result))
            for client, row in result["computers"].items()
            if row["approved"]
        }

    identities = await host._call(identity_snapshot)
    admission()
    reports = _reports(host)
    if value["op"] == "merge_legacy_confirm":
        for client, report in tuple(reports.items()):
            if report[0] == value["review"] and report[2] == access.revision:
                result = await _close_legacy(
                    host, access, report[4], admission, fence, report=report
                )
                current = reports.get(client)
                if current is not None and current[0] == report[0]:
                    del reports[client]
                return result
        raise LibraryError("connected_policy_changed")
    rows = [
        dict(
            review=review,
            computer=identities[client][0],
            user=identities[client][1],
            kind=closure["kind"],
            operation=closure["operation"],
        )
        for client, (review, _, revision, _, closure) in reports.items()
        if revision == access.revision and client in identities
    ]
    return json.dumps(dict(version=2, result={"reviews": rows}), separators=(",", ":"))


async def _request(host, captured, admission, claim, *, legacy=False, reviewed=False):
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

        result = await request(
            host, captured, admission, SimpleNamespace(claim=claim), legacy=legacy
        )
    elif history_batch or value.get("kind") == "history":
        from .owned_merge_history import execute

        result = await host._call(partial(execute, host, access, value, claim, legacy=legacy))
    else:
        result = await host._call(
            partial(board, host.repository, access, value, claim, legacy=legacy)
        )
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
    if (
        op in _ORIGINAL
        and value["operation"][14] != "8"
        and hasattr(host, "merge_recovery_reports")
    ):
        _observe_legacy(host, access, value, result)
    if legacy:
        state = {"state": result["state"]}
        if reviewed:
            state["closed"] = result.get("reason") == CLOSED
        result = state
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
