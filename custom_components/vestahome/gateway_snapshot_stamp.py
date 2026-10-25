"""Independent strict snapshot correlation metadata, never an authorization grant."""

import json
import re
from dataclasses import dataclass
from uuid import UUID

MAX_BYTES = 1024


@dataclass(frozen=True, slots=True, repr=False)
class SnapshotStamp:
    """One collection generation, bound separately to trusted session identity."""

    coordinator: str
    history: str
    collection: str
    generation: int

    def __post_init__(self):
        for value in (self.coordinator, self.history):
            if type(value) is not str or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value) is None:
                raise ValueError("invalid_snapshot_stamp")
        if (
            self.coordinator == self.history
            or type(self.collection) is not str
            or str(UUID(self.collection)) != self.collection
            or UUID(self.collection).int == 0
            or type(self.generation) is not int
            or not 0 <= self.generation <= 2**63 - 1
        ):
            raise ValueError("invalid_snapshot_stamp")


def _pairs(items):
    value = {}
    for key, part in items:
        if key in value:
            raise ValueError()
        value[key] = part
    return value


def decode(data):
    """Return validated immutable metadata, or None; never expose parser text."""
    if type(data) is not bytes or len(data) > MAX_BYTES:
        return None
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs)
        if (
            type(value) is not dict
            or set(value) != {"version", "coordinator", "history", "collection", "generation"}
            or type(value["version"]) is not int
            or value["version"] != 1
            or type(value["generation"]) is not str
            or re.fullmatch(r"0|[1-9][0-9]{0,18}", value["generation"]) is None
        ):
            return None
        return SnapshotStamp(
            value["coordinator"], value["history"], value["collection"], int(value["generation"])
        )
    except ValueError, TypeError, UnicodeError, RecursionError:
        return None
