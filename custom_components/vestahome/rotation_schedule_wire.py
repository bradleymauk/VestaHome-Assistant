"""Explicit typed schedule carrier; legacy single-board requests stay bounded."""

import json

from .domain.library import LibraryError, _identity
from .domain.publication_content import decode
from .domain.rotations import BoardRotation
from .library_wire import counter, fields
from .schedule_wire import parse as parse_schedule


def parse(value):
    op = value["op"]
    if op == "schedule_rotation_get":
        fields(value, {"version", "op", "collection", "id", "generation"})
        return dict(
            op=op,
            collection=_identity(value["collection"]),
            id=_identity(value["id"]),
            generation=str(counter(value["generation"])),
        )
    fields(
        value, {"version", "op", "collection", "change", "private", "confirmed"}, {"saved_rotation"}
    )
    if (
        op != "schedule_rotation_change"
        or type(value["private"]) is not bool
        or type(value["confirmed"]) is not bool
    ):
        raise LibraryError("invalid_schedule_request")
    change = parse_schedule(json.dumps(value["change"]), maximum_bytes=256 * 1024)
    if change["op"] not in {"create", "edit", "delete"}:
        raise LibraryError("invalid_schedule_request")
    if (
        change["op"] != "delete"
        and type(decode(change["definition"]["message"])) is not BoardRotation
    ):
        raise LibraryError("invalid_schedule_request")
    result = dict(
        op=op,
        collection=_identity(value["collection"]),
        change=change,
        private=value["private"],
        confirmed=value["confirmed"],
    )
    if "saved_rotation" in value:
        source = value["saved_rotation"]
        fields(source, {"identity", "revision"})
        if change["op"] != "create":
            raise LibraryError("invalid_schedule_request")
        result["saved_rotation"] = (
            _identity(source["identity"]),
            counter(source["revision"], positive=True),
        )
    return result
