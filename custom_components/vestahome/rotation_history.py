"""Published-slot History projection. Planned and uncertain content never leaves SQL."""

from dataclasses import replace
from uuid import UUID, uuid5

from .domain import rotation_json
from .domain.history_identity import history_key
from .domain.library import LibraryError
from .domain.rotation_execution import SlotOutcome
from .domain.rotations import BoardRotation


async def read(owner, access, request, admission):
    admission()
    await owner.call(access.check)
    if request["op"] == "rotation_history_get":
        from .rotation_run_records import RotationOriginalArchived

        try:
            run = await owner.call(owner.store.original, UUID(request["identity"]))
        except RotationOriginalArchived:
            raise LibraryError("stale_rotation_history") from None
        runs = (run,) if run is not None else ()
    else:
        runs = await owner.call(owner.store.history, 100)
    hidden = await owner.call(
        lambda: owner.transaction(
            lambda records: {
                row[0]
                for row in records.connection.execute("SELECT id FROM rotation_history_hidden")
            }
        )
    )
    published = [
        run
        for run in runs
        if history_key("rotation", str(run.id)) not in hidden
        and any(slot.outcome == SlotOutcome.PUBLISHED for slot in run.slots)
    ]

    def summary(run):
        author = (
            owner.connected.history_author(run.publisher) if run.publisher is not None else None
        )
        return dict(
            id=str(run.id),
            revision=str(run.revision),
            name=run.name,
            target=str(run.target),
            state=run.status.value,
            published_utc=next(
                slot.at_utc for slot in run.slots if slot.outcome == SlotOutcome.PUBLISHED
            )
            .isoformat()
            .replace("+00:00", "Z"),
            author=author["name"] if author else None,
            author_accent=author["accent"] if author else None,
        )

    # Identity/profile reads share the retained authority worker.
    result = await owner.call(lambda: [summary(run) for run in published[:30]])
    if request["op"] == "rotation_history_get":
        run = next(
            (
                run
                for run in published
                if str(run.id) == request["identity"]
                and str(run.revision) == str(request["revision"])
                and run.definition.product == request.get("product", "Flagship")
            ),
            None,
        )
        if run is None:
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
        result = dict(
            record=next((row for row in result if row["id"] == str(run.id)), None),
            definition=rotation_json.to_data(BoardRotation(entries, run.definition.timing)),
            cursor=cursor,
            next_cursor=cursor + len(slots) if cursor + len(slots) < len(published_slots) else None,
            total=len(published_slots),
            slots=[
                dict(slot=slot.slot, at_utc=slot.at_utc.isoformat().replace("+00:00", "Z"))
                for slot in slots
            ],
        )
        if result["record"] is None:
            result["record"] = await owner.call(lambda: summary(run))
        from .rotation_history_savers import project

        def savers():
            access.check()
            profiles = owner.connected.authority.store.read()
            return owner.transaction(
                lambda records: project(records.connection, run, slots, profiles)
            )

        result["record"]["last_savers"] = await owner.call(savers)
    else:
        result = dict(entries=result)
    await owner.call(access.check)
    admission()
    return dict(collection=request["collection"], **result)
