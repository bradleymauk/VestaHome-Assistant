"""Bounded local retry identities; not a public HA command or sync protocol."""

import json
from dataclasses import dataclass
from uuid import uuid4

from .domain.library import LibraryError, _identity
from .library_database import LibraryStorageError

RECEIPT_WINDOW = 256
REQUEST_BYTES = 256 * 1024
ORDER_IDS = 5000


@dataclass(frozen=True, slots=True, repr=False)
class OperationToken:
    """Persistently reserved identity; reuse exactly this token after a lost reply."""

    collection_id: str
    sequence: int
    nonce: str


@dataclass(frozen=True, slots=True, repr=False)
class OperationResult:
    """Original committed metadata, not a possibly newer item or board payload."""

    generation: int
    references: tuple[tuple[str, int], ...] = ()
    affected: int | None = None


def reserve(records, fingerprint, *, nonce=None, payload=None):
    connection = records.connection
    collection, sequence = connection.execute(
        "UPDATE collection SET operation_sequence=operation_sequence+1 WHERE singleton=1 "
        "RETURNING collection_id,operation_sequence"
    ).fetchone()
    token = OperationToken(
        collection, sequence, str(uuid4()) if nonce is None else _identity(nonce)
    )
    if sequence > RECEIPT_WINDOW:
        connection.execute("DELETE FROM receipts WHERE sequence<=?", (sequence - RECEIPT_WINDOW,))
    connection.execute(
        "INSERT INTO receipts VALUES (?,?,?,?)", (sequence, token.nonce, fingerprint, payload)
    )
    return token


def validate_token(token, collection, sequence):
    if (
        type(token) is not OperationToken
        or type(token.sequence) is not int
        or not 1 <= token.sequence <= 2**63 - 1
    ):
        raise LibraryError("invalid_operation_token")
    _identity(token.collection_id)
    _identity(token.nonce)
    if token.collection_id != collection or token.sequence > sequence:
        raise LibraryError("invalid_operation_token")
    if token.sequence <= sequence - RECEIPT_WINDOW:
        raise LibraryError("operation_expired")


def lookup(records, token):
    validate_token(
        token,
        *records.connection.execute(
            "SELECT collection_id,operation_sequence FROM collection WHERE singleton=1"
        ).fetchone(),
    )
    row = records.connection.execute(
        "SELECT nonce,fingerprint,result FROM receipts WHERE sequence=?", (token.sequence,)
    ).fetchone()
    if row is None:
        raise LibraryStorageError("invalid_library_store")
    if row[0] != token.nonce:
        raise LibraryError("invalid_operation_token")
    return row[1], row[2]


def decode_result(payload):
    try:
        value = json.loads(payload)
        generation, references, affected = value
        if (
            type(generation) is not int
            or generation < 0
            or type(references) is not list
            or len(references) > 2
        ):
            raise ValueError()
        for identity, revision in references:
            _identity(identity)
            if type(revision) is not int or revision < 1:
                raise ValueError()
        if affected is not None and (type(affected) is not int or affected < 0):
            raise ValueError()
        return OperationResult(generation, tuple(tuple(part) for part in references), affected)
    except ValueError, TypeError, RecursionError:
        raise LibraryStorageError("invalid_library_store") from None
