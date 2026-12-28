"""Strict schedule merge shape shared by single-board and typed rotation carriers."""

from . import library_wire as wire
from .domain.library import LibraryError, _identity
from .domain.library_names import normalize_name
from .domain.publication_content import decode
from .domain.rotations import BoardRotation


def validate(entry, operation, *, rotation):
    wire.fields(
        entry,
        {
            "name",
            "target",
            "local",
            "repeat",
            "message",
            "missed",
            "store",
            "executor",
            "zone",
            "fence",
        },
        {"options", "missed_snapshot"},
    )
    normalize_name(entry["name"])
    if type(entry["zone"]) is not str or not 1 <= len(entry["zone"]) <= 80:
        raise LibraryError("invalid_operation")
    for key in ("target", "store", "executor", "fence"):
        _identity(entry[key])
    if entry["fence"] != operation or type(entry["missed"]) is not bool:
        raise LibraryError("invalid_operation")
    if "missed_snapshot" in entry and (
        entry["missed_snapshot"] is not True or not entry["missed"] or entry["repeat"] != "once"
    ):
        raise LibraryError("invalid_operation")
    from .domain.scheduling import definition

    frame = decode(entry["message"])
    if "options" in entry and type(frame) is BoardRotation:
        raise LibraryError("invalid_operation")
    definition(
        dict(
            target_id=entry["target"],
            local=entry["local"],
            repeat=entry["repeat"],
            message=entry["message"],
            options=entry.get("options", {}),
        ),
        # Source eligibility is resolved inside the original/receipt transaction,
        # after canonical remapping. This carrier still enforces shape and minimum.
        allow_ineligible=rotation,
    )
    if (type(frame) is BoardRotation) != rotation:
        raise LibraryError("invalid_operation")
