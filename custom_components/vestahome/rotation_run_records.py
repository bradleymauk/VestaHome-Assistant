"""Execution evidence inside the existing serialized Library transaction.

The host supplies the transaction and current source/authority reader. This
module never opens an independent database, timer or provider connection.
"""

import hashlib
from dataclasses import replace
from datetime import timedelta
from functools import lru_cache
from uuid import UUID

from .domain import rotation_run_json as codec
from .domain.rotation_execution import (
    RunError,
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


def schema_statements():
    return (
        "CREATE TABLE rotation_run_originals(id TEXT PRIMARY KEY,target TEXT NOT NULL,group_id TEXT NOT NULL,publisher TEXT,revision INTEGER NOT NULL CHECK(revision>0),outcome TEXT NOT NULL,request_key BLOB NOT NULL CHECK(length(request_key)=32)) STRICT",
        "CREATE TABLE rotation_runs(id TEXT PRIMARY KEY,target TEXT NOT NULL,request_key BLOB NOT NULL CHECK(length(request_key)=32),record TEXT NOT NULL CHECK(length(CAST(record AS BLOB))<=311296)) STRICT",
        "CREATE TABLE rotation_execution_targets(target TEXT PRIMARY KEY,run TEXT NOT NULL REFERENCES rotation_runs(id)) STRICT",
        "CREATE TABLE rotation_run_removed(run TEXT NOT NULL REFERENCES rotation_runs(id),board TEXT NOT NULL,PRIMARY KEY(run,board)) STRICT",
        "CREATE TABLE rotation_source_retirements(board TEXT PRIMARY KEY,generation INTEGER NOT NULL CHECK(generation>0)) STRICT",
        "CREATE TABLE rotation_history_hidden(id TEXT PRIMARY KEY) STRICT",
        "CREATE TABLE rotation_history_deletions(operation TEXT PRIMARY KEY,fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64)) STRICT",
    )


def read(records, identity, *, target=False, _decode=None, schema="main"):
    row = records.connection.execute(
        f"SELECT r.id,r.target,r.record FROM {schema}.rotation_execution_targets t "  # noqa: S608 -- admitted schema
        f"JOIN {schema}.rotation_runs r ON r.id=t.run WHERE t.target=?"
        if target
        else f"SELECT id,target,record FROM {schema}.rotation_runs WHERE id=?",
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
        decoder = codec.from_json if _decode is None else _decode
        value = decoder(row[2])
        if (str(value.id), str(value.target)) != row[:2]:
            raise RunError()
        return value
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None


def write(records, value, *, schema="main"):
    if (
        records.connection.execute(
            f"UPDATE {schema}.rotation_runs SET rowid=(SELECT COALESCE(MAX(rowid),0)+1 "  # noqa: S608 -- admitted schema
            f"FROM {schema}.rotation_runs),record=? WHERE id=?",
            (codec.to_json(value), str(value.id)),
        ).rowcount
        != 1
    ):
        raise RunError()
    return value


def remove_source(records, source):
    from .domain.rotation_sources import is_blank_source

    if is_blank_source(source):
        return
    records.connection.execute(
        "INSERT INTO rotation_source_retirements VALUES(?,?) ON CONFLICT(board) DO UPDATE SET generation=excluded.generation",
        (str(source), records.generation + 1),
    )
    # Permanent for this run: restoring the Library item cannot reenroll it.
    records.connection.execute(
        "INSERT INTO rotation_run_removed SELECT r.id,? FROM rotation_runs r WHERE json_extract(r.record,'$.status')='active' AND EXISTS(SELECT 1 FROM json_each(r.record,'$.definition.entries') e WHERE json_extract(e.value,'$.board')=?) ON CONFLICT DO NOTHING",
        (str(source), str(source)),
    )
    terminated = False
    for (identity,) in records.connection.execute(
        "SELECT run FROM rotation_run_removed WHERE board=?", (str(source),)
    ).fetchall():
        run = read(records, identity)
        if run.status != RunStatus.ACTIVE or run.last and run.last.outcome == SlotOutcome.CLAIMED:
            continue
        available = {entry.board_id for entry in run.definition.entries} - removed_sources(
            records, run
        )
        status = membership_status(run.definition, available)
        if status != run.status:
            write(records, replace(run, status=status, revision=run.revision + 1))
            terminated = True
    if terminated:
        archive_payloads(records)


def removed_sources(records, run, *, schema="main"):
    return {
        UUID(row[0])
        for row in records.connection.execute(
            f"SELECT board FROM {schema}.rotation_run_removed WHERE run=?",  # noqa: S608 -- admitted schema
            (str(run.id),),
        )
    }


def validate(records, check):
    from .domain.rotation_json import identity as validate_identity

    # Existing startup checks reread retained runs through the same snapshot.
    # Reuse only a successful immutable decode of the exact stored bytes.
    # The row identity/target and all relational checks still run on each read.
    decode = lru_cache(maxsize=8)(codec.from_json)

    for board, generation in records.connection.execute(
        "SELECT board,generation FROM rotation_source_retirements"
    ):
        check()
        validate_identity(board)
        if not 0 < generation <= records.generation:
            raise LibraryStorageError("invalid_library_store")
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


def archive_payloads(records, *, schema="main"):
    connection = records.connection
    rows = connection.execute(
        f"SELECT record,request_key FROM {schema}.rotation_runs "  # noqa: S608 -- admitted schema
        "WHERE json_extract(record,'$.status') NOT IN ('active','uncertain') "
        "ORDER BY rowid DESC LIMIT -1 OFFSET ?",
        (RETAINED_TERMINAL_PAYLOADS,),
    ).fetchall()
    for encoded, key in rows:
        run = codec.from_json(encoded)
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


def settle_claim(records, identity, slot, outcome, *, claim=None, schema="main"):
    """Settle the original claim inside its caller's admitted transaction."""
    run = read(records, identity, schema=schema)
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
        """Read only the admitted active status, without hydrating source payloads."""

        def project(records):
            row = records.connection.execute(
                "SELECT json_extract(r.record,'$.status') FROM rotation_execution_targets t JOIN rotation_runs r ON r.id=t.run WHERE t.target=?",
                (str(target),),
            ).fetchone()
            if row is None:
                return None
            try:
                status = RunStatus(row[0])
            except ValueError, TypeError:
                raise LibraryStorageError("invalid_library_store") from None
            # Target links retain the latest terminal original until replacement
            # or archival. Valid finished evidence means idle, not corruption.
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
                    "SELECT COUNT(*) FROM rotation_runs WHERE json_extract(record,'$.status') IN ('active','uncertain')"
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
                        replace(
                            previous, status=RunStatus.REPLACED, revision=previous.revision + 1
                        ),
                    )
            value = replace(candidate, status=status, revision=1)
            connection.execute(
                "INSERT INTO rotation_runs VALUES(?,?,?,?)",
                (str(value.id), str(value.target), fingerprint, codec.to_json(value)),
            )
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
                    records, replace(run, status=RunStatus.BLOCKED, revision=run.revision + 1)
                )
            removed = {
                UUID(row[0])
                for row in records.connection.execute(
                    "SELECT board FROM rotation_run_removed WHERE run=?", (str(run.id),)
                )
            }
            available = set(self.available(records, run)) - removed
            available &= {entry.board_id for entry in run.definition.entries}
            status = membership_status(run.definition, available)
            if (
                status != RunStatus.ACTIVE
                or elapsed_ticks >= run.definition.timing.duration_minutes * TICKS_PER_MINUTE
            ):
                return write(
                    records,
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
                records, replace(run, revision=run.revision + 1, slots=(*run.slots, claim))
            )

        return self._write(apply)

    def settle(self, identity, slot, outcome, *, claim=None):
        return self._write(
            lambda records: settle_claim(records, identity, slot, outcome, claim=claim)[0],
            maintenance=True,
        )

    def confirmed_claim(self, claim):
        def verify(records):
            run = read(records, claim.id)
            if run is None or run.last is None or run.last.outcome != SlotOutcome.PUBLISHED:
                return None
            check_claim(run, claim, SlotOutcome.PUBLISHED)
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
                replace(run, revision=run.revision + 1, status=RunStatus.ACKNOWLEDGED, slots=slots),
            )
            if admission is not None:
                admission()
            return result

        return self._write(apply)

    def interrupt(self):
        def apply(records):
            identities = records.connection.execute(
                "SELECT id FROM rotation_runs WHERE json_extract(record,'$.status')='active'"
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
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise RunError()
        return self.transaction(
            lambda records: tuple(
                read(records, row[0])
                for row in records.connection.execute(
                    "SELECT id FROM rotation_runs ORDER BY json_extract(record,'$.startedUtc') DESC,id LIMIT ?",
                    (limit,),
                )
            ),
            write=False,
        )
