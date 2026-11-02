"""Version-one execution evidence; tags and provider credentials are never fields."""

import json
import re
from datetime import datetime
from uuid import UUID

from . import rotation_json
from .publication_content import MAX_ROTATION_BYTES
from .rotation_execution import RunError, RunRecord, RunSlot, RunStatus, SlotOutcome

MAX_DEFINITION_BYTES = MAX_ROTATION_BYTES


def to_json(value):
    if type(value) is not RunRecord:
        raise RunError()
    definition = rotation_json.to_json(value.definition)
    if len(definition.encode()) > MAX_DEFINITION_BYTES:
        raise RunError()
    return json.dumps(
        dict(
            version=1,
            id=str(value.id),
            target=str(value.target),
            publisher=value.publisher,
            group=str(value.group),
            name=value.name,
            definition=json.loads(definition),
            startedUtc=value.started_utc.isoformat(),
            revision=value.revision,
            status=value.status.value,
            slots=[
                dict(
                    slot=slot.slot,
                    entry=str(slot.entry),
                    entryIndex=slot.entry_index,
                    outcome=slot.outcome.value,
                    atUtc=slot.at_utc.isoformat(),
                )
                for slot in value.slots
            ],
        ),
        ensure_ascii=False,
        separators=(",", ":"),
    )


def date(value):
    if type(value) is not str or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)",
        value,
    ):
        raise RunError()
    return datetime.fromisoformat(value)


def target(value):
    if type(value) is not str:
        raise RunError()
    result = UUID(value)
    if str(result) != value:
        raise RunError()
    return result


def from_json(text):
    try:
        if type(text) is not str or len(text.encode()) > MAX_DEFINITION_BYTES + 64 * 1024:
            raise RunError()
        value = rotation_json.object_from_json(text)
        rotation_json.fields(
            value,
            (
                "version",
                "id",
                "target",
                "publisher",
                "group",
                "name",
                "definition",
                "startedUtc",
                "revision",
                "status",
                "slots",
            ),
        )
        if (
            type(value["version"]) is not int
            or value["version"] != 1
            or type(value["slots"]) is not list
        ):
            raise RunError()
        slots = []
        for slot in value["slots"]:
            rotation_json.fields(slot, ("slot", "entry", "entryIndex", "outcome", "atUtc"))
            slots.append(
                RunSlot(
                    slot["slot"],
                    rotation_json.identity(slot["entry"]),
                    slot["entryIndex"],
                    SlotOutcome(slot["outcome"]),
                    date(slot["atUtc"]),
                )
            )
        definition = json.dumps(value["definition"], ensure_ascii=False, separators=(",", ":"))
        if len(definition.encode()) > MAX_DEFINITION_BYTES:
            raise RunError()
        return RunRecord(
            rotation_json.identity(value["id"]),
            target(value["target"]),
            value["publisher"],
            rotation_json.identity(value["group"]),
            value["name"],
            rotation_json.from_json(definition),
            date(value["startedUtc"]),
            value["revision"],
            RunStatus(value["status"]),
            tuple(slots),
        )
    except ValueError, TypeError, KeyError, OverflowError, RecursionError:
        raise RunError() from None
