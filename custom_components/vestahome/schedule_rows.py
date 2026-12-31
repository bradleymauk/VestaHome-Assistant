"""Row storage for scheduled occurrences and actor-bound originals."""

import hashlib
import json
from itertools import pairwise

from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.connected_scheduling import signature, validate_definition_id
from .domain.scheduling import LIMIT, ScheduleError, definition_payload
from .schedule_schema import (
    EXECUTOR_OCCURRENCE,
    EXECUTOR_ORIGINAL,
    TARGET_OCCURRENCE,
    TARGET_ORIGINAL,
    occurrence_fields,
    original_fields,
)

_STORAGE_KEYS = {
    "entries": ("schedule_occurrences", EXECUTOR_OCCURRENCE),
    "receipts": ("schedule_originals", EXECUTOR_ORIGINAL),
    "note_entries": ("schedule_occurrences", TARGET_OCCURRENCE),
    "note_receipts": ("schedule_originals", TARGET_ORIGINAL),
}
GROUPS = tuple(_STORAGE_KEYS)
STATUS_METADATA = "status_metadata"
MAXIMUM_ROWS = 4 * LIMIT + 512
MAXIMUM_BYTES = 2_228_224
RECEIPT_LIMIT = 256


def _fields(kind, row):
    return (
        occurrence_fields(row)
        if _STORAGE_KEYS[kind][0] == "schedule_occurrences"
        else original_fields(kind, row)
    )


def _approval_fingerprint(row):
    owner = row.get("ownership")
    if type(owner) is dict and owner.get("approval") is not None:
        return signature(row)
    return None


def _serialize(kind, row, encode):
    fields = _fields(kind, row)
    definition = None
    if _STORAGE_KEYS[kind][0] == "schedule_occurrences":
        keys = ("message", "options")
        content = {key: row[key] for key in keys}
        definition = definition_payload(content)
        fields += (_digest(definition), len(definition))
        metadata = {key: item for key, item in row.items() if key not in keys}
        if (fingerprint := _approval_fingerprint(row)) is not None:
            metadata["approval_fingerprint"] = fingerprint
        payload = encode(metadata)
    else:
        payload = encode(row)
    return payload, _digest(payload), fields, definition


def _decode_payload(payload, digest, decode):
    if _digest(payload) != digest:
        raise ScheduleError("invalid_schedule_store")
    row = decode(payload)
    if type(row) is not dict:
        raise ScheduleError("invalid_schedule_store")
    return row


def _decode_row(kind, payload, definition, digest, fields, decode):
    row = _decode_payload(payload, digest, decode)
    if _STORAGE_KEYS[kind][0] == "schedule_occurrences":
        *fields, definition_id, definition_size = fields
        if (
            definition is None
            or len(definition) != definition_size
            or _digest(definition) != definition_id
        ):
            raise ScheduleError("invalid_schedule_store")
        body = decode(definition)
        keys = {"message", "options"}
        if type(body) is not dict or set(body) != keys or row.keys() & keys:
            raise ScheduleError("invalid_schedule_store")
        fingerprint = row.pop("approval_fingerprint", None)
        row.update(body)
        if fingerprint != _approval_fingerprint(row):
            raise ScheduleError("invalid_schedule_store")
    if _fields(kind, row) != tuple(fields):
        raise ScheduleError("invalid_schedule_store")
    return row


def _decode_entry_metadata(payload, digest, fields, decode):
    row = _decode_payload(payload, digest, decode)
    if (
        tuple(row[key] for key in ("target_id", "local", "state")) != fields[:3]
        or {"content_kind", "definition_id"} & row.keys()
    ):
        raise ScheduleError("invalid_schedule_store")
    validate_definition_id(fields[4])
    return row | {"content_kind": fields[3], "definition_id": fields[4]}


def _digest(payload):
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def original_key(kind, identity, actor=None):
    """Board-only virtual Note originals bind an operation to a Current actor."""
    if kind == "note_receipts":
        return actor + ":" + identity
    return identity


def _key(kind, row):
    return original_key(kind, row["id"], row.get("actor"))


def _manifest(headers, encode):
    return _digest(encode(headers))


def read_rows(
    connection,
    schema,
    metadata,
    *,
    encode,
    decode,
    selected=None,
    candidates=None,
    all_receipts=False,
    metadata_group=None,
    exact_target=None,
):
    """Reconstitute the validated domain state from individually bounded records."""
    manifest = metadata.pop("row_manifest", None)
    if any(group in metadata for group in GROUPS):
        raise ScheduleError("invalid_schedule_store")
    metadata.update({key: [] for key in GROUPS})
    headers = []
    positions = {}
    ordinary_found = False
    note_found = False
    size = 0
    identities = candidates(connection, schema) if candidates is not None else []
    records = _read_records(
        connection, schema, selected, encode(identities), all_receipts, metadata_group, exact_target
    )
    for kind, key, index, payload, digest, length, fields, definition in records:
        table = _STORAGE_KEYS[kind][0]
        if length is None:
            raise ScheduleError("invalid_schedule_store")
        size += length
        if (
            index <= positions.get(table, -1)
            or len(headers) >= MAXIMUM_ROWS
            or size > MAXIMUM_BYTES
        ):
            raise ScheduleError("invalid_schedule_store")
        positions[table] = index
        ordinary_found |= kind in ("entries", "receipts")
        note_found |= kind in ("note_entries", "note_receipts")
        if payload is not None:
            status_row = (
                metadata_group == STATUS_METADATA
                and kind in ("entries", "note_entries")
                and (selected is None or key != selected[2])
            )
            row = (
                _decode_entry_metadata(payload, digest, fields, decode)
                if kind == metadata_group or status_row
                else _decode_row(kind, payload, definition, digest, fields, decode)
            )
            if _key(kind, row) != key:
                raise ScheduleError("invalid_schedule_store")
            metadata[kind].append(row)
        headers.append((kind, key, index, digest, fields))
    if manifest != _manifest(headers, encode):
        raise ScheduleError("invalid_schedule_store")
    wants_note = selected is not None and (
        selected[0] == "note_entries" or selected[3] == "note_receipts"
    )
    if not note_found and not wants_note:
        del metadata["note_entries"], metadata["note_receipts"]
    return metadata, ordinary_found


def due_occurrences(connection, schema, *, before, scope):
    # Claimed occurrences need interruption settlement even if the clock moved back.
    return connection.execute(
        f"""SELECT id,digest,definition_id FROM {schema}.schedule_occurrences
                WHERE journal_scope=?1 AND occurrence_state='claimed'
                UNION ALL
                SELECT id,digest,definition_id FROM {schema}.schedule_occurrences
                WHERE journal_scope=?1 AND occurrence_state='active'
                  AND local_time<=?2""",  # noqa: S608 -- caller admits schema
        (scope, before),
    ).fetchall()


def due_ids(connection, schema, *, before):
    return [row[0] for row in due_occurrences(connection, schema, before=before, scope="executor")]


def privacy_review_ids(connection, schema, *, groups, kind, source):
    """Open only pending public occurrences belonging to the linked creating group."""
    return [
        row[0]
        for row in connection.execute(
            f"""SELECT o.id FROM {schema}.schedule_occurrences o
                WHERE o.occurrence_state IN ('active','paused')
                AND json_extract(o.payload,'$.ownership.private')=0
                AND json_extract(o.payload,'$.ownership.group') IN (SELECT value FROM json_each(?))
                AND CASE WHEN ?='rotation' THEN
                    o.content_kind='rotation' AND json_extract(o.payload,'$.saved_rotation_id')=?
                WHEN o.content_kind='board' THEN json_extract(o.payload,'$.saved_board_id')=?
                ELSE EXISTS (
                    SELECT 1 FROM {schema}.schedule_definitions d,
                        json_each(d.payload,'$.message.definition.entries') e
                    WHERE d.id=o.definition_id AND json_extract(e.value,'$.board')=?
                ) END""",  # noqa: S608 -- caller admits schema
            (json.dumps(groups), kind, source, source, source),
        )
    ]


def rotation_source_ids(connection, schema):
    return [
        row[0]
        for row in connection.execute(
            f"""SELECT id FROM {schema}.schedule_occurrences
              WHERE {EXECUTOR_OCCURRENCE} AND content_kind='rotation'
              AND occurrence_state IN ('active','missed')""",  # noqa: S608 -- caller admits schema
        )
    ]


def note_reservation_ids(connection, schema, *, target):
    return [
        row[0]
        for row in connection.execute(
            f"""SELECT id FROM {schema}.schedule_occurrences
              WHERE {EXECUTOR_OCCURRENCE} AND occurrence_state IN ('active','claimed')
              AND target_id=?""",  # noqa: S608 -- caller admits schema
            (target,),
        )
    ]


def note_board_ids_for_rotation_claim(connection, schema, *, occurrence):
    """Select Note Board witnesses only for a claim against the shared Note target."""
    return [
        row[0]
        for row in connection.execute(
            f"""SELECT id FROM {schema}.schedule_occurrences
                WHERE {TARGET_OCCURRENCE} AND EXISTS (
                    SELECT 1 FROM {schema}.schedule_occurrences
                    WHERE id=? AND target_id=? AND content_kind='rotation'
                )""",  # noqa: S608 -- caller admits schema and predicate is fixed
            (occurrence, VIRTUAL_NOTE_PLAYBACK_TARGET_ID),
        )
    ]


def target_occurrence_ids(connection, schema, *, targets, status=False):
    """Use the target/state index to avoid loading unrelated Schedule frames."""
    states = ("active", "paused", "claimed", "uncertain") if status else ("active",)
    return [
        row[0]
        for row in connection.execute(
            f"""SELECT id FROM {schema}.schedule_occurrences
                WHERE occurrence_state IN (SELECT value FROM json_each(?))
                  AND target_id IN
                    (SELECT value FROM json_each(?))""",  # noqa: S608 -- caller admits schema
            (json.dumps(states), json.dumps(sorted(targets))),
        )
    ]


def _read_records(
    connection,
    schema,
    selected,
    candidates="[]",
    all_receipts=False,
    metadata_group=None,
    exact_target=None,
):
    # Check membership and order for every row against the durable manifest.
    # Return only the requested payloads across the SQLite boundary.
    entry_kind, entries, entry, receipt_kind, original = (
        selected if selected is not None else (None, False, None, None, None)
    )
    complete = selected is None
    if metadata_group is not None and metadata_group != STATUS_METADATA:
        entry_kind, entries = metadata_group, True
    # Review needs ordered timing and ownership, plus the exact edited definition.
    # List and status reads still never return any frame bytes.
    definition = "NULL"
    definition_args = ()
    if metadata_group == STATUS_METADATA and entry is not None:
        definition = "CASE WHEN o.selected AND o.id=? THEN d.payload END"
        definition_args = (entry,)
    elif metadata_group is None and (
        complete or entries or entry is not None or candidates != "[]"
    ):
        definition = "CASE WHEN o.selected THEN d.payload END"
    occurrences = connection.execute(
        f"""WITH classified AS (
            SELECT *, ({TARGET_OCCURRENCE}) AS target_bound FROM {schema}.schedule_occurrences
        ), selected_rows AS (
            SELECT *, (? OR ((? OR id=?) AND target_bound=?
                AND (? IS NULL OR target_id=?))
                OR id IN (SELECT value FROM json_each(?))) AS selected
            FROM classified ORDER BY position,id LIMIT ?)
            SELECT o.target_bound,o.id,o.position,CASE WHEN o.selected THEN o.payload END,o.digest,
                length(CAST(o.payload AS BLOB))+d.payload_size,{definition},
                o.target_id,o.local_time,o.occurrence_state,o.content_kind,o.definition_id,
                d.payload_size
            FROM selected_rows o LEFT JOIN {schema}.schedule_definitions d
                ON o.definition_id=d.id
            ORDER BY o.position,o.id""",  # noqa: S608 -- fixed schema and target condition
        (
            complete,
            entries,
            entry,
            entry_kind == "note_entries",
            exact_target,
            exact_target,
            candidates,
            MAXIMUM_ROWS + 1,
            *definition_args,
        ),
    )
    for target_bound, key, index, payload, digest, length, body, *typed in occurrences:
        kind = "note_entries" if target_bound else "entries"
        yield kind, key, index, payload, digest, length, tuple(typed), body

    if metadata_group == STATUS_METADATA and original is not None:
        # Only a full FIFO needs the preceding group for ordered eviction.
        table, condition = _STORAGE_KEYS[receipt_kind]
        count = connection.execute(
            f"SELECT count(*) FROM {schema}.{table} WHERE {condition}"  # noqa: S608
        ).fetchone()[0]
        all_receipts = count >= RECEIPT_LIMIT
    originals = connection.execute(
        f"""SELECT target_id IS NOT NULL,id,position,
                CASE WHEN ? OR ((? OR id=?) AND (target_id IS NOT NULL)=?)
                THEN payload END,digest,length(CAST(payload AS BLOB)),target_id,operation_id,actor
            FROM {schema}.schedule_originals ORDER BY position,id LIMIT ?""",  # noqa: S608 -- fixed schema
        (complete, all_receipts, original, receipt_kind == "note_receipts", MAXIMUM_ROWS + 1),
    )
    for target_bound, key, index, payload, digest, length, *typed in originals:
        kind = "note_receipts" if target_bound else "receipts"
        yield kind, key, index, payload, digest, length, tuple(typed), None


def write_rows(connection, schema, value, encode):
    """Retain unchanged rows and write only added, changed, or removed records."""
    previous = _group_headers(connection, schema, GROUPS)
    records = []
    next_positions = _next_positions(connection, schema)
    for kind in (kind for kind in GROUPS if kind in value):
        identities = [_key(kind, row) for row in value[kind]]
        positions = _positions(kind, identities, previous, next_positions)
        for key, index, row in zip(identities, positions, value[kind], strict=True):
            records.append((kind, key, index, *_serialize(kind, row, encode)))
    if (
        len(records) > MAXIMUM_ROWS
        or sum(
            len(payload) + len(definition or "") for _, _, _, payload, _, _, definition in records
        )
        > MAXIMUM_BYTES
    ):
        raise ScheduleError("invalid_schedule_store")
    for kind, key, index, payload, digest, fields, definition in records:
        if previous.pop((kind, key), None) != (index, digest, _definition_id(fields, definition)):
            _write_row(connection, schema, kind, key, index, payload, digest, fields, definition)
    for kind, key in previous:
        table, scope = _STORAGE_KEYS[kind]
        connection.execute(
            f"DELETE FROM {schema}.{table} WHERE {scope} AND id=?",  # noqa: S608 -- fixed schema and table
            (key,),
        )
    return _manifest_state(connection, schema, value, encode)


def _group_headers(connection, schema, groups):
    return {
        (kind, key): (index, digest, definition_id)
        for kind in groups
        for table, scope in (_STORAGE_KEYS[kind],)
        for definition_column in ("definition_id" if table == "schedule_occurrences" else "NULL",)
        for key, index, digest, definition_id in connection.execute(
            f"SELECT id,position,digest,{definition_column} FROM {schema}.{table} WHERE {scope}",  # noqa: S608 -- fixed schema and table
        )
    }


def write_ordered_change(connection, schema, value, encode, before):
    """Apply edits and any required position changes to complete, reviewed groups."""
    groups = [kind for kind, rows in before.items() if rows != value[kind]]
    if not groups:
        return _manifest_state(connection, schema, value, encode)
    headers = _group_headers(connection, schema, groups)
    reviewed = {}
    updates = {}
    positions = {}
    next_positions = _next_positions(connection, schema)
    for kind in groups:
        previous = {_key(kind, row): row for row in before[kind]}
        rows = value[kind]
        identities = [_key(kind, row) for row in rows]
        reviewed[kind] = previous.keys() - set(identities)
        updates[kind] = []
        assigned = _positions(kind, identities, headers, next_positions)
        for key, position, row in zip(identities, assigned, rows, strict=True):
            header = headers.get((kind, key))
            if row == previous.get(key) and header is not None and position == header[0]:
                continue
            if key in previous:
                reviewed[kind].add(key)
            updates[kind].append(row)
            positions[kind, key] = position
    write_reviewed_rows(connection, schema, updates, encode, reviewed, positions=positions)
    return _manifest_state(connection, schema, value, encode)


def _next_positions(connection, schema):
    return {
        table: connection.execute(
            f"SELECT COALESCE(MAX(position) + 1, 0) FROM {schema}.{table}"  # noqa: S608 -- fixed table
        ).fetchone()[0]
        for table in ("schedule_occurrences", "schedule_originals")
    }


def _positions(kind, identities, previous, next_positions):
    table = _STORAGE_KEYS[kind][0]
    positions = []
    for key in identities:
        prior = previous.get((kind, key))
        if prior is None:
            positions.append(next_positions[table])
            next_positions[table] += 1
        else:
            positions.append(prior[0])
    if any(left >= right for left, right in pairwise(positions)):
        return sorted(positions)
    return positions


def _definition_id(fields, definition):
    return None if definition is None else fields[-2]


def _write_row(connection, schema, kind, key, index, payload, digest, fields, definition):
    table, scope = _STORAGE_KEYS[kind]
    columns = (
        (
            "journal_scope",
            "target_id",
            "local_time",
            "occurrence_state",
            "content_kind",
            "definition_id",
        )
        if table == "schedule_occurrences"
        else ("target_id", "operation_id", "actor")
    )
    if definition is not None:
        *fields, definition_id, definition_size = fields
        result = connection.execute(
            f"INSERT INTO {schema}.schedule_definitions VALUES(?,?,?) ON CONFLICT(id) DO NOTHING",  # noqa: S608 -- fixed schema
            (definition_id, definition, definition_size),
        )
        if not result.rowcount and connection.execute(
            f"SELECT payload,payload_size FROM {schema}.schedule_definitions WHERE id=?",  # noqa: S608 -- fixed schema
            (definition_id,),
        ).fetchone() != (definition, definition_size):
            raise ScheduleError("invalid_schedule_store")
        fields.insert(0, "target" if kind == "note_entries" else "executor")
        fields.append(definition_id)
    placeholders = ",".join("?" for _ in range(len(columns) + 4))
    projection = ",".join(f"{column}=excluded.{column}" for column in columns)
    cursor = connection.execute(
        f"INSERT INTO {schema}.{table} VALUES({placeholders}) "  # noqa: S608 -- fixed schema, table, and columns
        "ON CONFLICT(id) DO UPDATE SET position=excluded.position,"
        f"payload=excluded.payload,digest=excluded.digest,{projection} WHERE {scope}",
        (key, index, *fields, payload, digest),
    )
    if cursor.rowcount != 1:
        raise ScheduleError("invalid_schedule_store")


def write_reviewed_rows(connection, schema, value, encode, reviewed, *, positions=None):
    """Apply changes to reviewed rows, retaining all others in their existing order."""
    for kind, reviewed_ids in reviewed.items():
        table, scope = _STORAGE_KEYS[kind]
        definition_column = "definition_id" if table == "schedule_occurrences" else "NULL"
        identities = {_key(kind, row) for row in value[kind]}
        previous = {
            key: (index, digest, definition_id)
            for key, index, digest, definition_id in connection.execute(
                f"""SELECT id,position,digest,{definition_column} FROM {schema}.{table}
                    WHERE {scope} AND id IN (SELECT value FROM json_each(?))""",  # noqa: S608 -- fixed schema and table
                (encode(sorted(identities)),),
            )
        }
        next_position = 0
        if positions is None and identities - previous.keys():
            (next_position,) = connection.execute(
                f"SELECT COALESCE(MAX(position) + 1, 0) FROM {schema}.{table}",  # noqa: S608 -- fixed schema and table
            ).fetchone()
        connection.executemany(
            f"DELETE FROM {schema}.{table} WHERE {scope} AND id=?",  # noqa: S608 -- fixed schema and table
            ((key,) for key in reviewed_ids - identities),
        )
        for row in value[kind]:
            key = _key(kind, row)
            prior = previous.get(key)
            if prior is not None and key not in reviewed_ids:
                raise ScheduleError("invalid_schedule_store")
            payload, digest, fields, definition = _serialize(kind, row, encode)
            if prior is None:
                index = next_position if positions is None else positions[kind, key]
                _write_row(
                    connection, schema, kind, key, index, payload, digest, fields, definition
                )
                next_position += 1
            else:
                index = prior[0] if positions is None else positions[kind, key]
                if prior[1:] != (digest, _definition_id(fields, definition)):
                    _write_row(
                        connection, schema, kind, key, index, payload, digest, fields, definition
                    )
                elif index != prior[0]:
                    connection.execute(
                        f"UPDATE {schema}.{table} SET position=? WHERE {scope} AND id=?",  # noqa: S608 -- fixed schema and table
                        (index, key),
                    )


def new_misses(rows, previous=()):
    """Keep only new missed occurrences, including elapsed recurring clocks."""
    existing = {row["id"] for row in previous if row["state"] == "missed"}
    return {
        row["id"]: row["reason"]
        for row in rows
        if row["state"] == "missed" and row["id"] not in existing
    }


def write_settlement(connection, schema, value, encode, reviewed, *, retain_missed, misses):
    """Apply the admitted occurrence and receipt changes and enforce retention."""
    write_reviewed_rows(connection, schema, value, encode, reviewed)

    connection.execute(
        f"""DELETE FROM {schema}.schedule_originals WHERE {EXECUTOR_ORIGINAL} AND id IN
            (SELECT id FROM {schema}.schedule_originals WHERE {EXECUTOR_ORIGINAL}
             ORDER BY position DESC,id DESC LIMIT -1 OFFSET ?)""",  # noqa: S608 -- fixed original predicate
        (RECEIPT_LIMIT,),
    )
    if retain_missed:
        # This point write includes only the admitted occurrence and its elapsed
        # clocks. Later writes in the same transaction can evict earlier misses.
        misses.update(new_misses(value["entries"]))
        removed = connection.execute(
            f"""DELETE FROM {schema}.schedule_occurrences WHERE {EXECUTOR_OCCURRENCE} AND id IN
                (SELECT id FROM {schema}.schedule_occurrences WHERE {EXECUTOR_OCCURRENCE}
                 AND occurrence_state IN ('missed','uncertain')
                 ORDER BY local_time DESC,id DESC LIMIT -1 OFFSET ?) RETURNING id""",  # noqa: S608 -- fixed target predicate
            (LIMIT,),
        )
        for (identity,) in removed:
            misses.pop(identity, None)
    counts = dict(
        connection.execute(
            f"""SELECT occurrence_state,count(*) FROM {schema}.schedule_occurrences
                WHERE {EXECUTOR_OCCURRENCE} GROUP BY occurrence_state"""  # noqa: S608 -- fixed target predicate
        )
    )
    if (
        sum(counts.get(state, 0) for state in ("active", "paused", "claimed")) > LIMIT
        or counts.get("missed", 0) + counts.get("uncertain", 0) > LIMIT
    ):
        raise ScheduleError("invalid_schedule_store")
    return _manifest_state(connection, schema, value, encode)


def _manifest_state(connection, schema, value, encode):
    connection.execute(
        f"""DELETE FROM {schema}.schedule_definitions WHERE NOT EXISTS (
            SELECT 1 FROM {schema}.schedule_occurrences WHERE definition_id=schedule_definitions.id
        )""",  # noqa: S608 -- fixed schema
    )
    headers = []
    size = 0
    for kind, key, index, _, digest, length, fields, _ in _read_records(
        connection, schema, (None, False, None, None, None)
    ):
        if length is None:
            raise ScheduleError("invalid_schedule_store")
        size += length
        if len(headers) >= MAXIMUM_ROWS or size > MAXIMUM_BYTES:
            raise ScheduleError("invalid_schedule_store")
        headers.append((kind, key, index, digest, fields))
    return {key: field for key, field in value.items() if key not in GROUPS} | {
        "row_manifest": _manifest(headers, encode),
    }
