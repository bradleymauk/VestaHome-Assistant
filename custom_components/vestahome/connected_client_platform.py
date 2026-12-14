"""Presentation-only platform metadata bound to one computer enrollment."""

import hashlib
import json

from .gateway_approvals import ApprovalError


def platform(value):
    if type(value) is not str or value not in ("Windows", "macOS"):
        raise ApprovalError()
    return value


def enrollment_key(client, row):
    # Bind to the exact enrollment without copying private identifiers.
    return hashlib.sha256(json.dumps((client, row["user"], row["token"])).encode()).hexdigest()


def validate_platforms(roles):
    entries = roles.get("client_platforms", {})
    if type(entries) is not dict or len(entries) > 256:
        raise ApprovalError()
    for client, entry in entries.items():
        row = roles["computers"].get(client)
        if (
            row is None
            or type(entry) is not dict
            or set(entry) != {"binding", "platform"}
            or entry["binding"] != enrollment_key(client, row)
        ):
            raise ApprovalError()
        platform(entry["platform"])


def discard_rebound_platforms(roles, prior):
    """An enrollment change retires the platform reported by its old binding."""
    entries = roles.get("client_platforms")
    computers = roles.get("computers")
    if type(entries) is not dict or type(computers) is not dict:
        return
    for client, entry in prior.items():
        if entries.get(client) != entry:
            continue
        row = computers.get(client)
        if row is None or (
            type(row) is dict
            and {"user", "token"} <= row.keys()
            and entry["binding"] != enrollment_key(client, row)
        ):
            del entries[client]
    if not entries:
        roles.pop("client_platforms")


def displayed_platforms(roles):
    if roles["restore_pending"]:
        return {}
    entries = roles.get("client_platforms", {})
    return {
        client: entry["platform"]
        for client, entry in entries.items()
        if (row := roles["computers"].get(client)) is not None
        and entry["binding"] == enrollment_key(client, row)
    }
