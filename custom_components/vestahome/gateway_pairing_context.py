"""Read-only proposed pairing context. Human comparison never follows from decoding."""

import json

from .gateway_approvals import ApprovalError
from .gateway_pairing_binding import _epoch, _id
from .gateway_pairing_json import _constant, _pairs


def read_request(data):
    if type(data) is not bytes or len(data) > 4096:
        return None
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        if (
            type(value) is not dict
            or set(value) != {"version", "kind", "client", "challenge"}
            or type(value["version"]) is not int
            or value["version"] != 1
            or value["kind"] != "pairing-context-request"
            or not _id(value["client"])
            or not _id(value["challenge"])
        ):
            return None
        return value
    except ValueError, TypeError, UnicodeError, RecursionError:
        return None


async def inspect_context(manager, principal):
    """Project only validated identity/base metadata, never approval rows or grant activation."""
    manager.check()
    principal.check_owner(manager.owner)
    lease = manager.host.coordinator.capture_read(manager.owner)
    ledger = await manager.host.snapshot(principal)
    manager.check()
    principal.check_owner(manager.owner)
    lease.check()
    identity = lease.identity
    if not manager.host.expected().matches(identity, ledger):
        raise ApprovalError()
    return {
        "origin": identity.origin,
        "coordinator": identity.coordinator,
        "history": identity.history,
        "identityRevision": str(identity.revision),
        "registryRevision": str(ledger.approvals.revision),
    }


async def client_context(manager, principal, request):
    context = await inspect_context(manager, principal)
    context.pop(
        "origin"
    )  # The dedicated client binds its actual selected root, never a reply override.
    data = json.dumps(
        {
            "version": 1,
            "kind": "pairing-context-result",
            "client": request["client"],
            "challenge": request["challenge"],
            **context,
        },
        separators=(",", ":"),
    ).encode("utf-8")
    if read_result(data, request["client"], request["challenge"]) is None:
        raise ApprovalError()
    return data


def read_result(data, client, challenge):
    """Independent strict result admission for candidate vectors, never a trust decision."""
    if type(data) is not bytes or len(data) > 4096:
        return None
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        if (
            type(value) is not dict
            or set(value)
            != {
                "version",
                "kind",
                "client",
                "challenge",
                "coordinator",
                "history",
                "identityRevision",
                "registryRevision",
            }
            or type(value["version"]) is not int
            or value["version"] != 1
            or value["kind"] != "pairing-context-result"
            or value["client"] != client
            or value["challenge"] != challenge
            or any(
                not _id(value[name]) for name in ("client", "challenge", "coordinator", "history")
            )
            or value["coordinator"] == value["history"]
            or _epoch(value["identityRevision"]) in (None, 0)
            or _epoch(value["registryRevision"]) is None
        ):
            return None
        return value
    except ValueError, TypeError, UnicodeError, RecursionError:
        return None
