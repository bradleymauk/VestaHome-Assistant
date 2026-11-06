"""Durable credential delivery reservation; never stores plaintext credentials."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass

_MAX_ENVELOPE = 16384
_SCHEMA = """
CREATE TABLE IF NOT EXISTS enrollment_delivery(
    request TEXT PRIMARY KEY NOT NULL,
    binding TEXT NOT NULL,
    envelope BLOB
) STRICT
"""


@dataclass(frozen=True, slots=True, repr=False)
class DeliveryReservation:
    state: str
    envelope: bytes | None = None


class EnrollmentDeliveryStore:
    """Reserve before minting. A reservation without an envelope is uncertain."""

    def __init__(self, path):
        self._path = path

    def reserve(self, request, binding):
        """Return reserved only once, even across process restarts."""
        with closing(sqlite3.connect(self._path)) as connection, connection:
            connection.execute(_SCHEMA)
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT binding, envelope FROM enrollment_delivery WHERE request = ?", (request,)
            ).fetchone()
            if row is not None:
                if row[0] != binding:
                    return DeliveryReservation("conflict")
                if row[1] is None:
                    return DeliveryReservation("uncertain")
                if type(row[1]) is not bytes or not 0 < len(row[1]) <= _MAX_ENVELOPE:
                    raise ValueError("Invalid enrollment delivery receipt")
                return DeliveryReservation("issued", row[1])
            connection.execute(
                "INSERT INTO enrollment_delivery(request, binding) VALUES (?, ?)",
                (request, binding),
            )
            return DeliveryReservation("reserved")

    def commit(self, request, binding, envelope):
        """Persist the exact encrypted envelope before returning it to Windows."""
        if type(envelope) is not bytes or not 0 < len(envelope) <= _MAX_ENVELOPE:
            raise ValueError("Invalid enrollment delivery envelope")
        with closing(sqlite3.connect(self._path)) as connection, connection:
            changed = connection.execute(
                """UPDATE enrollment_delivery SET envelope = ?
                   WHERE request = ? AND binding = ? AND envelope IS NULL""",
                (envelope, request, binding),
            ).rowcount
            if changed != 1:
                raise ValueError("Enrollment delivery reservation changed")
