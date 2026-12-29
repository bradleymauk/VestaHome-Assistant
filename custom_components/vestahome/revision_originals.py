"""Exact revision evidence shared by the two durable operation owners."""

import json
import re

from .domain.history import identity

MAX_REVISION = 2**63 - 1


def unique_fields(values):
    """Reject duplicate members before validating an original or a native save intent."""
    result = dict(values)
    if len(result) != len(values):
        raise ValueError("Invalid original fields.")
    return result


def original_key(owner):
    actor, collection, operation = owner
    if type(actor) is not str or re.fullmatch(r"[a-f0-9]{64}", actor) is None:
        raise ValueError("Invalid original actor.")
    return ":".join((actor, identity(collection), identity(operation)))


def document(row, *, settings):
    if type(row) is not dict:
        raise ValueError("Invalid revision original.")
    kind = row.get("kind")
    fields = {"owner", "expected", "revision", "committed", "fingerprint"}
    if settings:
        fields.add("kind")
    else:
        fields.add("frame_fingerprint")
        checksum = row.get("frame_fingerprint")
        if type(checksum) is not str or re.fullmatch(r"[a-f0-9]{64}", checksum) is None:
            raise ValueError("Invalid publication frame checksum.")
    if (
        set(row) != fields
        or (kind == "visibility") != settings
        or type(row["owner"]) is not list
        or len(row["owner"]) != 3
        or type(row["committed"]) is not bool
        or type(row["fingerprint"]) is not str
        or re.fullmatch(r"[a-f0-9]{64}", row["fingerprint"]) is None
    ):
        raise ValueError("Invalid revision original.")
    expected, settled = row["expected"], row["revision"]
    if (
        type(expected) is not int
        or type(settled) is not int
        or not 0 <= expected <= MAX_REVISION
        or not 0 <= settled <= MAX_REVISION
        or expected == settled
        or row["committed"]
        and settled != expected + 1
        or kind == "visibility"
        and not row["committed"]
    ):
        raise ValueError("Invalid original revision.")
    original_key(row["owner"])
    return json.dumps(row, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
