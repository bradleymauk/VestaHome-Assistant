"""Fresh Schedule relations and typed keys shared by admission and writes."""

from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID

STATE_PAYLOAD_LIMIT = 2_228_224
REGISTRATION = (
    "CREATE TABLE schedule_registration (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
    "store_id TEXT NOT NULL CHECK(length(store_id)=36)) STRICT"
)
STATE = (
    "CREATE TABLE schedule_state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
    "payload TEXT NOT NULL "
    f"CHECK(length(CAST(payload AS BLOB))<={STATE_PAYLOAD_LIMIT}), "
    "digest TEXT NOT NULL CHECK(length(digest)=64)) STRICT"
)

NOTE_OCCURRENCE = f"target_id='{VIRTUAL_NOTE_PLAYBACK_TARGET_ID}' AND content_kind='board'"
ORDINARY_OCCURRENCE = f"NOT ({NOTE_OCCURRENCE})"
ORDINARY_ORIGINAL = "target_id IS NULL"
NOTE_ORIGINAL = f"target_id='{VIRTUAL_NOTE_PLAYBACK_TARGET_ID}'"

DEFINITIONS = (
    "CREATE TABLE schedule_definitions (id TEXT PRIMARY KEY CHECK(length(id)=64), "
    "payload TEXT NOT NULL, payload_size INTEGER NOT NULL CHECK(payload_size>0)) STRICT, WITHOUT ROWID"
)
OCCURRENCES = (
    "CREATE TABLE schedule_occurrences (id TEXT PRIMARY KEY, position INTEGER NOT NULL "
    "CHECK(position>=0), target_id TEXT NOT NULL, local_time TEXT NOT NULL, "
    "occurrence_state TEXT NOT NULL CHECK(occurrence_state IN ('active','paused','claimed','missed','uncertain')), "
    "content_kind TEXT NOT NULL CHECK(content_kind IN ('board','rotation')), "
    "definition_id TEXT NOT NULL REFERENCES schedule_definitions(id), "
    "payload TEXT NOT NULL, digest TEXT NOT NULL CHECK(length(digest)=64)) STRICT, WITHOUT ROWID"
)
ORIGINALS = (
    "CREATE TABLE schedule_originals (id TEXT PRIMARY KEY, position INTEGER NOT NULL "
    "CHECK(position>=0), target_id TEXT, operation_id TEXT NOT NULL, actor TEXT, "
    "payload TEXT NOT NULL, digest TEXT NOT NULL CHECK(length(digest)=64), "
    "CHECK(target_id IS NULL OR actor IS NOT NULL)) STRICT, WITHOUT ROWID"
)
SCHEMA_OBJECTS = {
    "schedule_registration": REGISTRATION,
    "schedule_state": STATE,
    "schedule_definitions": DEFINITIONS,
    "schedule_occurrences": OCCURRENCES,
    "schedule_originals": ORIGINALS,
    "schedule_due": (
        "CREATE INDEX schedule_due ON schedule_occurrences(occurrence_state,local_time) "
        f"WHERE {ORDINARY_OCCURRENCE}"
    ),
    "schedule_rotation_sources": (
        "CREATE INDEX schedule_rotation_sources ON schedule_occurrences(occurrence_state) "
        f"WHERE {ORDINARY_OCCURRENCE} AND content_kind='rotation'"
    ),
    "schedule_reservations": (
        "CREATE INDEX schedule_reservations ON schedule_occurrences(target_id,occurrence_state)"
    ),
    "schedule_definition_uses": (
        "CREATE INDEX schedule_definition_uses ON schedule_occurrences(definition_id)"
    ),
    "schedule_occurrence_order": (
        "CREATE INDEX schedule_occurrence_order ON schedule_occurrences(position,id)"
    ),
    "schedule_original_order": (
        "CREATE INDEX schedule_original_order ON schedule_originals(position,id)"
    ),
    "schedule_target_original_order": (
        "CREATE INDEX schedule_target_original_order ON schedule_originals(target_id,position,id)"
    ),
}


def occurrence_kind(row):
    """Metadata pages already carry the kind indexed when the definition was saved."""
    if "message" not in row:
        return row["content_kind"]
    content = row["message"]
    return (
        "rotation" if isinstance(content, dict) and content.get("kind") == "rotation" else "board"
    )


def occurrence_fields(row):
    return row["target_id"], row["local"], row["state"], occurrence_kind(row)


def original_fields(kind, row):
    if kind == "note_receipts":
        return VIRTUAL_NOTE_PLAYBACK_TARGET_ID, row["id"], row["actor"]
    return None, row["id"], row.get("actor")
