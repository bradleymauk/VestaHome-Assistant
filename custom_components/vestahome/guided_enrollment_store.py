"""Private SQLite owner for proved enrollments and encrypted delivery originals."""

import base64
import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

from .guided_enrollment import (
    MAX_PENDING,
    EnrollmentConsent,
    EnrollmentRequest,
    PendingEnrollment,
    _canonical_uuid,
    delivery_token_id,
)
from .library_database import _off_loop

ENROLLMENT_SCHEMA_VERSION = 1
_APPLICATION_ID = 0x5648454E
_MAX_ENVELOPE = 16384
_REQUESTS = """
CREATE TABLE enrollment_requests(
    operation TEXT PRIMARY KEY NOT NULL CHECK(length(operation)=36),
    request_id TEXT UNIQUE NOT NULL CHECK(length(request_id)=36),
    label TEXT NOT NULL CHECK(length(CAST(label AS BLOB)) BETWEEN 1 AND 128),
    client_key BLOB NOT NULL CHECK(length(client_key) BETWEEN 32 AND 384),
    display_name TEXT,
    accent TEXT,
    preview TEXT,
    app_version TEXT,
    user_id TEXT,
    reviewer_id TEXT,
    policy_revision INTEGER,
    automatic INTEGER,
    CHECK((display_name IS NULL)=(accent IS NULL) AND (accent IS NULL)=(preview IS NULL)),
    CHECK((user_id IS NULL)=(reviewer_id IS NULL) AND
          (reviewer_id IS NULL)=(policy_revision IS NULL) AND
          (policy_revision IS NULL)=(automatic IS NULL)),
    CHECK(automatic IN (0,1))
) STRICT
"""
_DELIVERIES = f"""
CREATE TABLE enrollment_delivery(
    operation TEXT PRIMARY KEY NOT NULL CHECK(length(operation)=36),
    request_id TEXT NOT NULL CHECK(length(request_id)=36),
    binding TEXT NOT NULL CHECK(length(binding)=64),
    envelope BLOB CHECK(length(envelope) BETWEEN 1 AND {_MAX_ENVELOPE}),
    token_id TEXT CHECK(length(token_id) BETWEEN 1 AND 128),
    CHECK((envelope IS NULL)=(token_id IS NULL))
) STRICT
"""
_DEFINITIONS = {
    "enrollment_requests": _REQUESTS.strip(),
    "enrollment_delivery": _DELIVERIES.strip(),
}
_SELECT_REQUESTS = """
SELECT r.*, d.token_id
FROM enrollment_requests r LEFT JOIN enrollment_delivery d USING(operation, request_id)
ORDER BY r.rowid
"""
_UPSERT = """
INSERT INTO enrollment_requests VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
ON CONFLICT(operation) DO UPDATE SET
    user_id=excluded.user_id, reviewer_id=excluded.reviewer_id,
    policy_revision=excluded.policy_revision, automatic=excluded.automatic
WHERE enrollment_requests.request_id=excluded.request_id
"""


@dataclass(frozen=True, slots=True, repr=False)
class DeliveryReservation:
    state: str
    envelope: bytes | None = None
    token_id: str | None = None


class EnrollmentStore:
    """Keep approved identity references and the sealed original in one private store."""

    def __init__(self, path, execute):
        self._path, self._execute = Path(path), execute

    async def async_load(self):
        return await self._execute(self._load)

    async def async_save(self, expected, replacement):
        await self._execute(self._save, expected, replacement)

    async def async_reserve(self, pending, binding):
        return await self._execute(self._reserve, pending, binding)

    async def async_commit(self, pending, binding, envelope, token_id):
        await self._execute(self._commit, pending, binding, envelope, token_id)

    @contextmanager
    def _transaction(self):
        _off_loop()
        try:
            directory = self._path.parent
            directory.mkdir(mode=0o700, exist_ok=True)
            if directory.is_symlink() or (os.name != "nt" and directory.stat().st_mode & 0o077):
                raise ValueError()
            for suffix in ("", "-journal", "-wal", "-shm"):
                entry = self._path.with_name(self._path.name + suffix)
                if entry.is_symlink() or (
                    entry.exists()
                    and (not entry.is_file() or (os.name != "nt" and entry.stat().st_mode & 0o077))
                ):
                    raise ValueError()
            try:
                descriptor = os.open(self._path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(descriptor)
            with closing(sqlite3.connect(self._path)) as connection, connection:
                if connection.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                    raise ValueError()
                connection.execute("PRAGMA synchronous=FULL")
                connection.execute("BEGIN IMMEDIATE")
                self._require_schema(connection)
                yield connection
        except OSError, sqlite3.Error, ValueError:
            raise OSError("Guided enrollment storage unavailable.") from None

    @staticmethod
    def _require_schema(connection):
        schema = connection.execute("PRAGMA user_version").fetchone()[0]
        identity = connection.execute("PRAGMA application_id").fetchone()[0]
        definitions = dict(
            connection.execute("SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL")
        )
        if (schema, identity) == (0, 0) and not definitions:
            for statement in _DEFINITIONS.values():
                connection.execute(statement)
            connection.execute(f"PRAGMA application_id={_APPLICATION_ID}")
            connection.execute(f"PRAGMA user_version={ENROLLMENT_SCHEMA_VERSION}")
        elif (schema, identity, definitions) != (
            ENROLLMENT_SCHEMA_VERSION,
            _APPLICATION_ID,
            _DEFINITIONS,
        ):
            raise ValueError()

    @staticmethod
    def _row(record):
        request = record.request
        consent = record.consent
        return (
            str(request.operation),
            str(record.request_id),
            request.label,
            request.client_key,
            *(request.profile or (None,) * 3),
            request.app_version,
            *(
                (consent.user, consent.token, consent.policy_revision, consent.automatic)
                if consent is not None
                else (None,) * 4
            ),
        )

    @staticmethod
    def _read(connection):
        rows = connection.execute(_SELECT_REQUESTS + " LIMIT ?", (MAX_PENDING + 1,)).fetchall()
        if len(rows) > MAX_PENDING:
            raise ValueError()
        records = {}
        for *fields, delivered in rows:
            (
                operation,
                identity,
                label,
                key,
                name,
                accent,
                preview,
                app,
                user,
                token,
                revision,
                auto,
            ) = fields
            request = EnrollmentRequest.from_metadata(
                operation,
                label,
                base64.urlsafe_b64encode(key).rstrip(b"=").decode(),
                (name, accent, preview) if name is not None else None,
                app,
            )
            consent = (
                EnrollmentConsent.read(
                    dict(user=user, token=token, policy_revision=revision, automatic=bool(auto))
                )
                if user is not None and auto in (0, 1)
                else None
            )
            if (user is not None and consent is None) or (
                delivered is not None and (consent is None or not delivery_token_id(delivered))
            ):
                raise ValueError()
            records[request.operation] = PendingEnrollment(
                _canonical_uuid(identity),
                request,
                None,
                proved=True,
                consent=consent,
                delivered_token=delivered,
            )
        return records

    def _load(self):
        with self._transaction() as connection:
            return self._read(connection)

    def _save(self, expected, replacement):
        if len(replacement) > MAX_PENDING:
            raise OSError("Guided enrollment capacity exceeded.")
        with self._transaction() as connection:
            existing = self._read(connection)
            if {key: self._row(value) for key, value in existing.items()} != {
                key: self._row(value) for key, value in expected.items()
            }:
                raise ValueError()
            for operation in expected.keys() - replacement.keys():
                connection.execute(
                    "DELETE FROM enrollment_requests WHERE operation=?", (str(operation),)
                )
            for operation, row in replacement.items():
                previous = expected.get(operation)
                values = self._row(row)
                if previous is not None:
                    old = self._row(previous)
                    if old[:8] != values[:8] or (
                        previous.consent and previous.consent != row.consent
                    ):
                        raise ValueError()
                    if old == values:
                        continue
                connection.execute(_UPSERT, values)

    def _admitted(self, connection, pending):
        actual = connection.execute(
            "SELECT * FROM enrollment_requests WHERE operation=?",
            (str(pending.request.operation),),
        ).fetchone()
        if pending.consent is None or actual != self._row(pending):
            raise ValueError()
        return str(pending.request.operation)

    def _reserve(self, pending, binding):
        with self._transaction() as connection:
            operation = self._admitted(connection, pending)
            row = connection.execute(
                "SELECT request_id,binding,envelope,token_id FROM enrollment_delivery WHERE operation=?",
                (operation,),
            ).fetchone()
            if row is not None:
                if row[:2] != (str(pending.request_id), binding):
                    return DeliveryReservation("conflict")
                if row[2] is None:
                    return DeliveryReservation("uncertain")
                return DeliveryReservation("issued", row[2], row[3])
            if pending.delivered_token is not None:
                return DeliveryReservation("uncertain")
            connection.execute(
                "INSERT INTO enrollment_delivery(operation,request_id,binding) VALUES (?,?,?)",
                (operation, str(pending.request_id), binding),
            )
            return DeliveryReservation("reserved")

    def _commit(self, pending, binding, envelope, token_id):
        if (
            type(envelope) is not bytes
            or not 0 < len(envelope) <= _MAX_ENVELOPE
            or not delivery_token_id(token_id)
        ):
            raise OSError("Invalid guided enrollment original.")
        with self._transaction() as connection:
            operation = self._admitted(connection, pending)
            changed = connection.execute(
                """UPDATE enrollment_delivery SET envelope=?, token_id=?
                   WHERE operation=? AND request_id=? AND binding=? AND envelope IS NULL""",
                (envelope, token_id, operation, str(pending.request_id), binding),
            ).rowcount
            if changed != 1:
                raise ValueError()
