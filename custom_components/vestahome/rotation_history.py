"""Published-slot History projection. Planned and uncertain content never leaves SQL."""

from dataclasses import replace
from uuid import UUID, uuid5

from . import rotation_run_records
from .connected_library_projection import item_visibility
from .domain import rotation_json
from .domain.history_identity import history_key
from .domain.library import LibraryError
from .domain.rotation_execution import SlotOutcome
from .domain.rotation_sources import is_blank_source
from .domain.rotations import BoardRotation


def read(records, access, request, resolve_actor):
    """Project only visible acknowledged slots from one authorized SQLite snapshot."""
    from .rotation_run_records import RotationOriginalArchived

    identity = request["identity"]
    try:
        run = rotation_run_records.read(records, UUID(identity))
    except RotationOriginalArchived:
        raise LibraryError("stale_rotation_history") from None
    if (
        run is None
        or str(run.id) != identity
        or str(run.revision) != str(request["revision"])
        or run.definition.product != request.get("product", "Flagship")
        or records.connection.execute(
            "SELECT 1 FROM rotation_history_hidden WHERE id=?",
            (history_key("rotation", identity),),
        ).fetchone()
        is not None
    ):
        raise LibraryError("stale_rotation_history")
    published_slots = tuple(slot for slot in run.slots if slot.outcome == SlotOutcome.PUBLISHED)
    cursor = request.get("cursor", 0)
    if cursor >= len(published_slots):
        raise LibraryError("stale_rotation_history")
    slots = published_slots[cursor : cursor + 16]
    entries = tuple(
        replace(run.definition.entries[slot.entry_index], id=uuid5(run.id, str(slot.slot)))
        for slot in slots
    )
    author = resolve_actor(run.publisher) if run.publisher is not None else None
    result = dict(
        record=dict(
            id=identity,
            revision=str(run.revision),
            name=run.name,
            target=str(run.target),
            state=run.status.value,
            published_utc=published_slots[0].at_utc.isoformat().replace("+00:00", "Z"),
            author=author["name"] if author else None,
            author_accent=author["accent"] if author else None,
        ),
        definition=rotation_json.to_data(BoardRotation(entries, run.definition.timing)),
        cursor=cursor,
        next_cursor=cursor + len(slots) if cursor + len(slots) < len(published_slots) else None,
        total=len(published_slots),
        slots=[
            dict(slot=slot.slot, at_utc=slot.at_utc.isoformat().replace("+00:00", "Z"))
            for slot in slots
        ],
    )
    from .rotation_history_savers import project

    def project_page(records):
        profiles = access.verified_roles()
        condition, values = item_visibility(access)
        ids = {str(entry.board_id) for entry in entries}
        placeholders = ",".join("?" for _ in ids)
        visible = {
            row[0]
            for row in records.connection.execute(
                f"SELECT id FROM main.items WHERE id IN ({placeholders}) AND ({condition})",
                (*ids, *values),
            )
        }
        return project(records.connection, run, slots, profiles), visible

    savers, visible = project_page(records)
    result["record"]["last_savers"] = savers
    # A displayed frame belongs to History. Its Library link still requires access.
    for entry, row in zip(entries, result["definition"]["entries"], strict=True):
        if str(entry.board_id) not in visible and not is_blank_source(entry.board_id):
            row["board"] = str(uuid5(run.id, f"history:{entry.id}"))
    return dict(collection=request["collection"], **result)
