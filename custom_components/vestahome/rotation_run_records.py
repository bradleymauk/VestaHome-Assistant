"""Execution evidence in the registered History database.

The host supplies the transaction and current source/authority reader. This
module never opens an independent database, timer or provider connection.
"""

import hashlib
from dataclasses import replace
from datetime import timedelta
from functools import lru_cache
from uuid import UUID

from .domain import rotation_json
from .domain import rotation_run_json as codec
from .domain.rotation_execution import (
    RunError,
    RunRecord,
    RunSlot,
    RunStatus,
    SlotOutcome,
    membership_status,
    next_slot,
)
from .domain.rotations import TICKS_PER_MINUTE
from .library_database import LibraryStorageError


class RotationConflict(RunError):
    def __init__(self, run_id):
        super().__init__("rotation_conflict")
        self.run_id = run_id


class RotationOriginalArchived(RunError):
    def __init__(self, original):
        super().__init__("rotation_original_archived")
        self.original = original


RETAINED_TERMINAL_PAYLOADS = 100
SOURCE_RETIREMENTS = (
    "CREATE TABLE rotation_source_retirements(sequence INTEGER PRIMARY KEY,board TEXT NOT NULL,"
    "generation INTEGER NOT NULL CHECK(generation>0),UNIQUE(board,generation)) STRICT"
)
SCHEMA_NAMES = (
    "rotation_execution_registration",
    "rotation_run_originals",
    "rotation_runs",
    "rotation_run_definitions",
    "rotation_runs_recent",
    "rotation_runs_open",
    "rotation_run_slots",
    "rotation_run_slots_published",
    "rotation_execution_targets",
    "rotation_run_removed",
    "rotation_history_hidden",
    "rotation_history_deletions",
)


def schema_statements():
    return (
        "CREATE TABLE rotation_execution_registration(singleton INTEGER PRIMARY KEY CHECK(singleton=1),collection_id TEXT NOT NULL) STRICT",
        "CREATE TABLE rotation_run_originals(id TEXT PRIMARY KEY,target TEXT NOT NULL,group_id TEXT NOT NULL,publisher TEXT,revision INTEGER NOT NULL CHECK(revision>0),outcome TEXT NOT NULL,request_key BLOB NOT NULL CHECK(length(request_key)=32)) STRICT",
        "CREATE TABLE rotation_runs(id TEXT PRIMARY KEY,target TEXT NOT NULL,request_key BLOB NOT NULL CHECK(length(request_key)=32),"
        "group_id TEXT NOT NULL,publisher TEXT,name TEXT NOT NULL,product TEXT NOT NULL CHECK(product IN ('Flagship','Note')),"
        "source TEXT NOT NULL CHECK(source IN ('physical','playground')),"
        "started_utc TEXT NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),"
        "admitted_generation INTEGER NOT NULL DEFAULT 0 CHECK(admitted_generation>=0),status TEXT NOT NULL "
        "CHECK(status IN ('active','completed','replaced','interrupted','uncertain','empty','blocked','acknowledged'))) STRICT",
        "CREATE TABLE rotation_run_definitions(run_id TEXT PRIMARY KEY REFERENCES rotation_runs(id),"
        f"payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB)) BETWEEN 1 AND {codec.MAX_DEFINITION_BYTES})) STRICT, WITHOUT ROWID",
        "CREATE INDEX rotation_runs_recent ON rotation_runs(started_utc DESC,id)",
        "CREATE INDEX rotation_runs_open ON rotation_runs(status,started_utc DESC,id)",
        "CREATE TABLE rotation_run_slots(run_id TEXT NOT NULL REFERENCES rotation_runs(id),"
        "slot INTEGER NOT NULL CHECK(slot BETWEEN 0 AND 119),entry_id TEXT NOT NULL,"
        "entry_index INTEGER NOT NULL CHECK(entry_index BETWEEN 0 AND 119),"
        "outcome TEXT NOT NULL CHECK(outcome IN ('claimed','published','uncertain','blocked','skipped')),"
        "at_utc TEXT NOT NULL,PRIMARY KEY(run_id,slot)) STRICT, WITHOUT ROWID",
        "CREATE INDEX rotation_run_slots_published ON rotation_run_slots(run_id,slot,at_utc) "
        "WHERE outcome='published'",
        "CREATE TABLE rotation_execution_targets(target TEXT PRIMARY KEY,run TEXT NOT NULL REFERENCES rotation_runs(id)) STRICT",
        "CREATE TABLE rotation_run_removed(run TEXT NOT NULL REFERENCES rotation_runs(id),board TEXT NOT NULL,PRIMARY KEY(run,board)) STRICT",
        "CREATE TABLE rotation_history_hidden(id TEXT PRIMARY KEY) STRICT",
        "CREATE TABLE rotation_history_deletions(operation TEXT PRIMARY KEY,fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64)) STRICT",
    )


def _decode_record(row, slots):
    (
        identity,
        target,
        group,
        publisher,
        name,
        product,
        started,
        revision,
        status,
        source,
        definition,
    ) = row
    return RunRecord(
        rotation_json.identity(identity),
        codec.target(target),
        publisher,
        rotation_json.identity(group),
        name,
        rotation_json.from_json(definition, product=product),
        codec.date(started),
        revision,
        RunStatus(status),
        tuple(
            RunSlot(
                slot, rotation_json.identity(entry), ordinal, SlotOutcome(outcome), codec.date(at)
            )
            for slot, entry, ordinal, outcome, at in slots
        ),
        source,
    )


def read(records, identity, *, target=False, _decode=None, schema=None, project=True):
    schema = schema or records.rotation_schema
    if schema is None:
        return None
    join = (
        f"JOIN {schema}.rotation_execution_targets t ON r.id=t.run WHERE t.target=?"
        if target
        else "WHERE r.id=?"
    )
    row = records.connection.execute(
        f"SELECT r.id,r.target,r.group_id,r.publisher,r.name,r.product,r.started_utc,r.revision,"  # noqa: S608 -- admitted schema
        f"r.status,r.source,d.payload FROM {schema}.rotation_runs r "
        f"LEFT JOIN {schema}.rotation_run_definitions d ON r.id=d.run_id {join}",
        (str(identity),),
    ).fetchone()
    if row is None:
        if not target:
            original = records.connection.execute(
                f"SELECT id,target,group_id,publisher,revision,outcome,request_key FROM {schema}.rotation_run_originals WHERE id=?",  # noqa: S608 -- admitted schema
                (str(identity),),
            ).fetchone()
            if original is not None:
                raise RotationOriginalArchived(original)
        return None
    try:
        slots = tuple(
            records.connection.execute(
                f"SELECT slot,entry_id,entry_index,outcome,at_utc FROM {schema}.rotation_run_slots "  # noqa: S608 -- admitted schema
                "WHERE run_id=? ORDER BY slot",
                (row[0],),
            )
        )
        decoder = _decode_record if _decode is None else _decode
        value = decoder(row, slots)
        if target and str(value.target) != str(identity):
            raise RunError()
        return effective_source_status(records, value, schema=schema) if project else value
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None


def insert_run(records, value, fingerprint):
    records.connection.execute(
        "INSERT INTO rotation_runs(id,target,request_key,group_id,publisher,name,product,"
        "started_utc,revision,status,admitted_generation,source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            str(value.id),
            str(value.target),
            fingerprint,
            str(value.group),
            value.publisher,
            value.name,
            value.definition.product,
            value.started_utc.isoformat(),
            value.revision,
            value.status.value,
            records.generation,
            value.source,
        ),
    )
    records.connection.execute(
        "INSERT INTO rotation_run_definitions VALUES(?,?)",
        (str(value.id), rotation_json.to_json(value.definition)),
    )


def write(records, previous, value, *, schema=None):
    schema = schema or records.rotation_schema
    if value.id != previous.id or value.revision != previous.revision + 1:
        raise RunError()
    if (
        records.connection.execute(
            f"UPDATE {schema}.rotation_runs SET rowid=(SELECT COALESCE(MAX(rowid),0)+1 "  # noqa: S608 -- admitted schema
            f"FROM {schema}.rotation_runs),revision=?,status=? WHERE id=? AND revision=?",
            (value.revision, value.status.value, str(value.id), previous.revision),
        ).rowcount
        != 1
    ):
        raise RunError()
    if value.slots != previous.slots:
        _write_slot(records.connection, schema, previous, value)
    return value


def _write_slot(connection, schema, previous, value):
    slot = value.last
    if slot is None:
        raise RunError()
    if value.slots[:-1] == previous.slots and slot.outcome == SlotOutcome.CLAIMED:
        connection.execute(
            f"INSERT INTO {schema}.rotation_run_slots VALUES(?,?,?,?,?,?)",  # noqa: S608 -- admitted schema
            (
                str(value.id),
                slot.slot,
                str(slot.entry),
                slot.entry_index,
                slot.outcome.value,
                slot.at_utc.isoformat(),
            ),
        )
        return
    if (
        previous.last is None
        or previous.last.outcome != SlotOutcome.CLAIMED
        or slot.outcome == SlotOutcome.CLAIMED
        or replace(slot, outcome=SlotOutcome.CLAIMED) != previous.last
        or value.slots[:-1] != previous.slots[:-1]
        or connection.execute(
            f"UPDATE {schema}.rotation_run_slots SET outcome=? "  # noqa: S608 -- admitted schema
            "WHERE run_id=? AND slot=? AND outcome='claimed'",
            (slot.outcome.value, str(value.id), slot.slot),
        ).rowcount
        != 1
    ):
        raise RunError()


def remove_source(records, source):
    from .domain.rotation_sources import is_blank_source

    if is_blank_source(source):
        return
    records.connection.execute(
        "INSERT INTO rotation_source_retirements(board,generation) VALUES(?,?) ON CONFLICT DO NOTHING",
        (str(source), records.generation + 1),
    )


def effective_source_status(records, run, *, schema):
    # A previously claimed physical send remains settleable by its exact original.
    if (
        getattr(records, "source_retirement_schema", None) is None
        or run.status != RunStatus.ACTIVE
        or run.last is not None
        and run.last.outcome == SlotOutcome.CLAIMED
    ):
        return run
    retirements = retirement_events(records, run, schema)
    if not retirements:
        return run
    available = {entry.board_id for entry in run.definition.entries}
    available -= execution_removed_sources(records, run, schema)
    # Later Library operations cannot change an already terminal original,
    # even when no execution write has yet materialized its status.
    for source in retirements:
        if source in available:
            available.remove(source)
            status = membership_status(run.definition, available)
            if status != RunStatus.ACTIVE:
                return replace(run, status=status, revision=run.revision + 1)
    return run


class RotationReplacement:
    """Retain the exact reviewed run through the virtual Board transaction."""

    def __init__(self, target, run):
        self.target = str(target)
        self.run = run
        self.committed = None

    def settle(self, connection):
        from .library_records import LibraryRecords

        records = LibraryRecords(connection, 0)
        records.rotation_schema = "main"
        current = read(records, self.target, target=True, project=False)
        if self.run is None:
            if current is not None and current.status in (RunStatus.ACTIVE, RunStatus.UNCERTAIN):
                raise RunError()
            return None
        if current != self.run:
            raise RunError()
        replaced = write(
            records,
            current,
            replace(current, revision=current.revision + 1, status=RunStatus.REPLACED),
        )
        archive_payloads(records)
        return replaced


def reconcile_source_retirements(records):
    """Persist terminal status only when the execution owner opens a write."""
    schema = records.rotation_schema
    terminated = False
    for (identity,) in records.connection.execute(
        "SELECT r.id FROM rotation_runs r WHERE r.status='active' AND EXISTS("
        "SELECT 1 FROM main.rotation_source_retirements s WHERE s.generation>r.admitted_generation)"
    ).fetchall():
        previous = read(records, identity, project=False)
        current = effective_source_status(records, previous, schema=schema)
        if current != previous:
            write(records, previous, current, schema=schema)
            terminated = True
    if terminated:
        archive_payloads(records, schema=schema)


def retired_sources(records, run, schema):
    return set(retirement_events(records, run, schema))


def retirement_events(records, run, schema):
    source_schema = getattr(records, "source_retirement_schema", None)
    if source_schema is None:
        return ()
    sources = {str(entry.board_id) for entry in run.definition.entries}
    if not sources:
        return ()
    marks = ",".join("?" for _ in sources)
    rows = records.connection.execute(
        f"SELECT r.admitted_generation,s.board FROM {schema}.rotation_runs r "  # noqa: S608 -- admitted schema
        f"LEFT JOIN {source_schema}.rotation_source_retirements s "
        f"ON s.board IN ({marks}) AND s.generation>r.admitted_generation WHERE r.id=? "
        "ORDER BY s.generation,s.sequence",
        (*sorted(sources), str(run.id)),
    ).fetchall()
    if rows and rows[0][0] > records.generation:
        raise LibraryStorageError("invalid_library_store")
    return tuple(UUID(board) for _, board in rows if board is not None)


def removed_sources(records, run, *, schema=None):
    schema = schema or records.rotation_schema
    return execution_removed_sources(records, run, schema) | retired_sources(records, run, schema)


def execution_removed_sources(records, run, schema):
    return {
        UUID(row[0])
        for row in records.connection.execute(
            f"SELECT board FROM {schema}.rotation_run_removed WHERE run=?",  # noqa: S608 -- admitted schema
            (str(run.id),),
        )
    }


def validate_source_retirements(records, check):
    from .domain.rotation_json import identity as validate_identity

    for board, generation in records.connection.execute(
        "SELECT board,generation FROM rotation_source_retirements"
    ):
        check()
        validate_identity(board)
        if not 0 < generation <= records.generation:
            raise LibraryStorageError("invalid_library_store")


def validate(records, check):
    from .domain.rotation_json import identity as validate_identity

    # Reuse immutable decodes while checking each retained row and target link.
    decode = lru_cache(maxsize=8)(_decode_record)
    for (identity,) in records.connection.execute("SELECT id FROM rotation_history_hidden"):
        check()
        validate_identity(identity)

    for (identity,) in records.connection.execute("SELECT id FROM rotation_runs"):
        check()
        run = read(records, identity, _decode=decode)
        current = read(records, run.target, target=True, _decode=decode)
        if run.status in {RunStatus.ACTIVE, RunStatus.UNCERTAIN} and (
            current is None or current.id != run.id
        ):
            raise LibraryStorageError("invalid_library_store")
        key = records.connection.execute(
            "SELECT request_key FROM rotation_runs WHERE id=?", (identity,)
        ).fetchone()[0]
        expected = hashlib.sha256(
            codec.to_json(replace(run, revision=0, status=RunStatus.ACTIVE, slots=())).encode()
        ).digest()
        if key != expected:
            raise LibraryStorageError("invalid_library_store")
    for target, run in records.connection.execute(
        "SELECT target,run FROM rotation_execution_targets"
    ):
        check()
        value = read(records, run, _decode=decode)
        if value is None or str(value.target) != target:
            raise LibraryStorageError("invalid_library_store")
    for row in records.connection.execute(
        "SELECT id,target,group_id,publisher,revision,outcome,request_key FROM rotation_run_originals"
    ):
        check()
        try:
            validate_identity(row[0])
            validate_identity(row[2])
            if (
                str(UUID(row[1])) != row[1]
                or type(row[4]) is not int
                or row[4] < 1
                or row[5]
                not in {
                    status.value
                    for status in RunStatus
                    if status not in {RunStatus.ACTIVE, RunStatus.UNCERTAIN}
                }
                or type(row[6]) is not bytes
                or len(row[6]) != 32
                or (
                    row[3] is not None
                    and (
                        type(row[3]) is not str
                        or not 1 <= len(row[3]) <= 256
                        or any(not 33 <= ord(char) <= 126 for char in row[3])
                    )
                )
            ):
                raise ValueError()
            if (
                records.connection.execute(
                    "SELECT 1 FROM rotation_runs WHERE id=?", (row[0],)
                ).fetchone()
                is not None
            ):
                raise ValueError()
        except ValueError, TypeError:
            raise LibraryStorageError("invalid_library_store") from None
    for (board,) in records.connection.execute("SELECT board FROM rotation_run_removed"):
        check()
        if str(UUID(board)) != board or not UUID(board).int:
            raise LibraryStorageError("invalid_library_store")


def archive_payloads(records, *, schema=None):
    schema = schema or records.rotation_schema
    connection = records.connection
    rows = connection.execute(
        f"SELECT id,request_key FROM {schema}.rotation_runs "  # noqa: S608 -- admitted schema
        "WHERE status NOT IN ('active','uncertain') "
        "ORDER BY rowid DESC LIMIT -1 OFFSET ?",
        (RETAINED_TERMINAL_PAYLOADS,),
    ).fetchall()
    for identity, key in rows:
        run = read(records, identity, schema=schema)
        connection.execute(
            f"INSERT INTO {schema}.rotation_run_originals VALUES(?,?,?,?,?,?,?)",  # noqa: S608 -- admitted schema
            (
                str(run.id),
                str(run.target),
                str(run.group),
                run.publisher,
                run.revision,
                run.status.value,
                key,
            ),
        )
        connection.execute(
            f"DELETE FROM {schema}.rotation_execution_targets WHERE run=?", (str(run.id),)
        )
        connection.execute(f"DELETE FROM {schema}.rotation_run_removed WHERE run=?", (str(run.id),))
        # Remove the evidence in dependency order.
        connection.execute(f"DELETE FROM {schema}.rotation_run_slots WHERE run_id=?", (identity,))
        connection.execute(f"DELETE FROM {schema}.rotation_history_savers WHERE run=?", (identity,))
        connection.execute(
            f"DELETE FROM {schema}.rotation_run_definitions WHERE run_id=?", (identity,)
        )
        connection.execute(f"DELETE FROM {schema}.rotation_runs WHERE id=?", (str(run.id),))


def check_claim(run, claim, outcome):
    if (
        run.id != claim.id
        or run.target != claim.target
        or run.group != claim.group
        or run.definition != claim.definition
        or run.publisher != claim.publisher
        or run.started_utc != claim.started_utc
        or run.name != claim.name
        or run.slots[:-1] != claim.slots[:-1]
        or claim.last is None
        or claim.last.outcome != SlotOutcome.CLAIMED
        or run.last is None
        or replace(run.last, outcome=SlotOutcome.CLAIMED) != claim.last
        or run.revision != claim.revision + (run.last.outcome == outcome)
    ):
        raise RunError()


def settle_claim(records, identity, slot, outcome, *, claim=None, schema=None):
    """Settle the original claim inside its caller's admitted transaction."""
    schema = schema or records.rotation_schema
    run = read(records, identity, schema=schema, project=False)
    if (
        run is None
        or run.last is None
        or run.last.slot != slot
        or type(outcome) is not SlotOutcome
        or outcome == SlotOutcome.CLAIMED
    ):
        raise RunError()
    if claim is not None:
        check_claim(run, claim, outcome)
        current = records.connection.execute(
            f"SELECT run FROM {schema}.rotation_execution_targets WHERE target=?",  # noqa: S608 -- admitted schema
            (str(run.target),),
        ).fetchone()
        if current != (str(run.id),):
            raise RunError()
    if run.last.outcome == outcome:
        return run, False
    if run.last.outcome != SlotOutcome.CLAIMED:
        raise RunError()
    status = (
        RunStatus.UNCERTAIN
        if outcome == SlotOutcome.UNCERTAIN
        else RunStatus.BLOCKED
        if outcome == SlotOutcome.BLOCKED
        else run.status
    )
    # Source retirement is independent of a provider acknowledgement.
    available = {entry.board_id for entry in run.definition.entries} - removed_sources(
        records, run, schema=schema
    )
    source = run.definition.entries[run.last.entry_index].board_id
    if outcome == SlotOutcome.SKIPPED and (
        source not in available or membership_status(run.definition, available) == RunStatus.ACTIVE
    ):
        records.connection.execute(
            f"INSERT INTO {schema}.rotation_run_removed VALUES(?,?) ON CONFLICT DO NOTHING",  # noqa: S608 -- admitted schema
            (str(run.id), str(source)),
        )
        available.discard(source)
    if status == RunStatus.ACTIVE:
        status = membership_status(run.definition, available)
    settled = write(
        records,
        run,
        replace(
            run,
            revision=run.revision + 1,
            status=status,
            slots=(*run.slots[:-1], replace(run.last, outcome=outcome)),
        ),
        schema=schema,
    )
    if outcome == SlotOutcome.PUBLISHED:
        from .rotation_delivery_feed import append

        append(records.connection, settled, schema=schema)
    return settled, True


class RotationRuns:
    """Borrowed synchronous port; async callers use the existing retained worker."""

    def __init__(
        self, transaction, available, *, interrupt_group=None, maintenance_transaction=None
    ):
        self.transaction, self.available = transaction, available
        self.interrupt_group = interrupt_group
        self._maintenance = (
            transaction if maintenance_transaction is None else maintenance_transaction
        )

    def _write(self, operation, *, maintenance=False):
        def apply(records):
            result = operation(records)
            archive_payloads(records)
            return result

        transaction = self._maintenance if maintenance else self.transaction
        return transaction(apply, write=True)

    def original(self, identity):
        return self._maintenance(lambda records: read(records, identity), write=False)

    def original_evidence(self, identity):
        """Carry archived receipts through the service worker as data."""
        try:
            return self.original(identity), None
        except RotationOriginalArchived as error:
            return None, error.original

    def active(self, target):
        return self.transaction(lambda records: read(records, target, target=True), write=False)

    def active_status(self, target):
        """Avoid hydrating a definition unless a newer Library retirement can affect it."""

        def project(records):
            if records.rotation_schema is None:
                return None
            row = records.connection.execute(
                "SELECT r.status,r.admitted_generation, EXISTS(SELECT 1 FROM main.rotation_source_retirements s "
                "WHERE s.generation>r.admitted_generation) "
                "FROM rotation_execution_targets t JOIN rotation_runs r ON r.id=t.run WHERE t.target=?",
                (str(target),),
            ).fetchone()
            if row is None:
                return None
            if row[1] > records.generation:
                raise LibraryStorageError("invalid_library_store")
            try:
                status = RunStatus(row[0])
            except ValueError, TypeError:
                raise LibraryStorageError("invalid_library_store") from None
            if status == RunStatus.ACTIVE and row[2]:
                status = read(records, target, target=True).status
            return status if status in {RunStatus.ACTIVE, RunStatus.UNCERTAIN} else None

        return self.transaction(project, write=False)

    def admit(self, candidate, expected=None, *, confirmed=False, scheduled=False, savers=None):
        encoded = codec.to_json(candidate)
        fingerprint = hashlib.sha256(encoded.encode()).digest()

        def apply(records):
            connection = records.connection
            if (
                connection.execute(
                    "SELECT 1 FROM rotation_run_originals WHERE id=?", (str(candidate.id),)
                ).fetchone()
                is not None
            ):
                read(records, candidate.id)
            original = connection.execute(
                "SELECT request_key FROM rotation_runs WHERE id=?", (str(candidate.id),)
            ).fetchone()
            if original is not None:
                if original[0] != fingerprint:
                    raise RunError()
                return read(records, candidate.id)
            if (
                not candidate.definition.can_admit
                or candidate.revision != 0
                or candidate.status != RunStatus.ACTIVE
                or candidate.slots
            ):
                raise RunError()
            previous = read(records, candidate.target, target=True)
            if previous and previous.status == RunStatus.UNCERTAIN:
                raise RunError()
            if (previous is None or previous.status != RunStatus.ACTIVE) and expected not in (
                None,
                UUID(int=0),
            ):
                raise RotationConflict(expected)
            status = RunStatus.ACTIVE
            removed = set()
            if previous and previous.status == RunStatus.ACTIVE:
                if previous.last and previous.last.outcome == SlotOutcome.CLAIMED:
                    raise RunError()
                if previous.id != expected:
                    raise RotationConflict(previous.id)
                if previous.group != candidate.group and scheduled:
                    status = RunStatus.BLOCKED
                elif previous.group != candidate.group and not confirmed:
                    raise RotationConflict(previous.id)
            if status == RunStatus.ACTIVE:
                if (
                    previous is None or previous.status != RunStatus.ACTIVE
                ) and records.connection.execute(
                    "SELECT COUNT(*) FROM rotation_runs WHERE status IN ('active','uncertain')"
                ).fetchone()[0] >= 100:
                    raise RunError()
                available = self.available(records, candidate)
                removed = {entry.board_id for entry in candidate.definition.entries} - available
                if removed and not scheduled:
                    raise RunError()
                status = membership_status(candidate.definition, available)
                if status == RunStatus.ACTIVE and previous and previous.status == RunStatus.ACTIVE:
                    write(
                        records,
                        previous,
                        replace(
                            previous, status=RunStatus.REPLACED, revision=previous.revision + 1
                        ),
                    )
            value = replace(candidate, status=status, revision=1)
            insert_run(records, value, fingerprint)
            for board in removed:
                connection.execute(
                    "INSERT INTO rotation_run_removed VALUES(?,?)", (str(value.id), str(board))
                )
            if status == RunStatus.ACTIVE:
                from .rotation_history_savers import capture

                capture(records, value, available, savers)
                connection.execute(
                    "INSERT INTO rotation_execution_targets VALUES(?,?) ON CONFLICT(target) DO UPDATE SET run=excluded.run",
                    (str(value.target), str(value.id)),
                )
            return value

        return self._write(apply)

    def claim(self, identity, elapsed_ticks):
        if type(elapsed_ticks) is not int or elapsed_ticks < 0:
            raise RunError()

        def apply(records):
            run = read(records, identity)
            if run is None:
                raise RunError()
            current = read(records, run.target, target=True)
            if (
                run.status != RunStatus.ACTIVE
                or current is None
                or current.id != run.id
                or run.last
                and run.last.outcome == SlotOutcome.CLAIMED
            ):
                return None
            if not run.definition.sources_eligible:
                return write(
                    records, run, replace(run, status=RunStatus.BLOCKED, revision=run.revision + 1)
                )
            removed = removed_sources(records, run)
            available = set(self.available(records, run)) - removed
            available &= {entry.board_id for entry in run.definition.entries}
            status = membership_status(run.definition, available)
            if (
                status != RunStatus.ACTIVE
                or elapsed_ticks >= run.definition.timing.duration_minutes * TICKS_PER_MINUTE
            ):
                return write(
                    records,
                    run,
                    replace(
                        run,
                        status=status if status != RunStatus.ACTIVE else RunStatus.COMPLETED,
                        revision=run.revision + 1,
                    ),
                )
            next_value = next_slot(run, elapsed_ticks, available)
            if next_value is None:
                return None
            slot, index = next_value
            claim = RunSlot(
                slot,
                run.definition.entries[index].id,
                index,
                SlotOutcome.CLAIMED,
                run.started_utc + timedelta(microseconds=elapsed_ticks // 10),
            )
            return write(
                records, run, replace(run, revision=run.revision + 1, slots=(*run.slots, claim))
            )

        return self._write(apply)

    def settle(self, identity, slot, outcome, *, claim=None):
        return self._write(
            lambda records: settle_claim(records, identity, slot, outcome, claim=claim)[0],
            maintenance=True,
        )

    def confirmed_claim(self, claim, outcome=SlotOutcome.PUBLISHED):
        def verify(records):
            run = read(records, claim.id)
            if run is None or run.last is None or run.last.outcome != outcome:
                return None
            check_claim(run, claim, outcome)
            return run

        return self._maintenance(verify, write=False)

    def end(self, identity, status):
        if type(status) is not RunStatus or status in {
            RunStatus.ACTIVE,
            RunStatus.UNCERTAIN,
            RunStatus.ACKNOWLEDGED,
        }:
            raise RunError()

        def apply(records):
            run = read(records, identity)
            if run is None:
                raise RunError()
            if run.status not in {RunStatus.ACTIVE, RunStatus.UNCERTAIN}:
                return run
            return write(
                records,
                run,
                replace(
                    run,
                    revision=run.revision + 1,
                    status=RunStatus.UNCERTAIN
                    if run.last and run.last.outcome == SlotOutcome.CLAIMED
                    else status,
                ),
            )

        return self._write(apply, maintenance=True)

    def acknowledge(self, identity, revision, *, admission=None):
        def apply(records):
            run = read(records, identity)
            if (
                run is None
                or run.status != RunStatus.UNCERTAIN
                or run.revision != revision
                or (current := read(records, run.target, target=True)) is None
                or current.id != run.id
            ):
                raise RunError()
            slots = run.slots
            if run.last and run.last.outcome == SlotOutcome.CLAIMED:
                slots = (*slots[:-1], replace(run.last, outcome=SlotOutcome.UNCERTAIN))
            result = write(
                records,
                run,
                replace(run, revision=run.revision + 1, status=RunStatus.ACKNOWLEDGED, slots=slots),
            )
            if admission is not None:
                admission()
            return result

        return self._write(apply)

    def interrupt(self):
        def apply(records):
            identities = records.connection.execute(
                "SELECT id FROM rotation_runs WHERE status='active'"
            ).fetchall()
            group = self.interrupt_group() if self.interrupt_group is not None else None
            interrupted = 0
            for (identity,) in identities:
                run = read(records, identity)
                if group is not None and run.group != group:
                    continue
                interrupted += 1
                write(
                    records,
                    run,
                    replace(
                        run,
                        revision=run.revision + 1,
                        status=RunStatus.UNCERTAIN
                        if run.last and run.last.outcome == SlotOutcome.CLAIMED
                        else RunStatus.INTERRUPTED,
                    ),
                )
            return interrupted

        return self._write(apply, maintenance=True)

    def history(self, limit):
        return self.transaction(lambda records: history(records, limit), write=False)


def history(records, limit):
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise RunError()
    if records.rotation_schema is None:
        return ()
    return tuple(
        read(records, row[0])
        for row in records.connection.execute(
            "SELECT id FROM rotation_runs ORDER BY started_utc DESC,id LIMIT ?",
            (limit,),
        )
    )
