"""Bounded local retry identities; not a public HA command or sync protocol."""

import hashlib
import inspect
import json
from dataclasses import dataclass
from uuid import uuid4

from .domain.library import LibraryCategory, LibraryError, LibraryItem, _identity
from .domain.library_mutations import LibraryMutations
from .domain.message import LogicalMessage, NoteMessage
from .library_database import LibraryStorageError

RECEIPT_WINDOW = 256
REQUEST_BYTES = 256 * 1024
ORDER_IDS = 5000
COMMANDS = {
    name: getattr(LibraryMutations, name)
    for name in (
        "create",
        "set_tags",
        "add_category",
        "rename_category",
        "delete_category",
        "overwrite",
        "rename",
        "move",
        "edit",
        "move_to_new_category",
        "delete",
        "delete_selected",
        "restore",
        "restore_selected",
        "purge",
        "purge_selected",
        "reorder_categories",
        "reorder_items",
    )
}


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


def request(command, args, kwargs, *, products=False):
    """Freeze a bounded request before I/O and bind it to an explicit command."""
    return _request(command, args, kwargs, COMMANDS, products=products)


def _request(command, args, kwargs, commands, *, products=False):
    """Shared scalar/order freezing; only internal owners provide an allowlist."""
    from .domain.hashtags import HashtagSet

    if type(command) is not str or command not in commands:
        raise LibraryError("invalid_operation")
    try:
        bound = inspect.signature(commands[command]).bind(None, *args, **kwargs)
    except TypeError:
        raise LibraryError("invalid_operation") from None
    bound.apply_defaults()
    frozen = {}
    encoded = {}
    for key, value in bound.arguments.items():
        if key == "self":
            continue
        if isinstance(value, LogicalMessage) or (products and isinstance(value, NoteMessage)):
            frozen[key], encoded[key] = value, {"message": value.to_json()}
        elif type(value) is HashtagSet:
            frozen[key], encoded[key] = value, {"tags": list(value.display)}
        elif type(value) in (tuple, list):
            if len(value) > ORDER_IDS:
                raise LibraryError("operation_too_large")
            frozen[key] = tuple(_identity(part) for part in value)
            encoded[key] = list(value)
        elif type(value) is str and len(value) <= 320:
            frozen[key] = encoded[key] = value
        elif type(value) is int and 0 <= value <= 2**63 - 1:
            frozen[key] = encoded[key] = value
        else:
            raise LibraryError("invalid_operation")
    try:
        payload = json.dumps([command, encoded], sort_keys=True, ensure_ascii=False).encode("utf-8")
    except UnicodeError:
        raise LibraryError("invalid_operation") from None
    if len(payload) > REQUEST_BYTES:
        raise LibraryError("operation_too_large")
    return frozen, hashlib.sha256(payload).digest()


def reserve(records, fingerprint):
    connection = records.connection
    collection, sequence = connection.execute(
        "UPDATE collection SET operation_sequence=operation_sequence+1 WHERE singleton=1 "
        "RETURNING collection_id,operation_sequence"
    ).fetchone()
    token = OperationToken(collection, sequence, str(uuid4()))
    connection.execute("DELETE FROM receipts WHERE sequence<=?", (sequence - RECEIPT_WINDOW,))
    connection.execute(
        "INSERT INTO receipts VALUES (?,?,?,NULL)", (sequence, token.nonce, fingerprint)
    )
    return token


def lookup(records, token):
    if (
        type(token) is not OperationToken
        or type(token.sequence) is not int
        or not 1 <= token.sequence <= 2**63 - 1
    ):
        raise LibraryError("invalid_operation_token")
    _identity(token.collection_id)
    _identity(token.nonce)
    collection, sequence = records.connection.execute(
        "SELECT collection_id,operation_sequence FROM collection WHERE singleton=1"
    ).fetchone()
    if token.collection_id != collection or token.sequence > sequence:
        raise LibraryError("invalid_operation_token")
    if token.sequence <= sequence - RECEIPT_WINDOW:
        raise LibraryError("operation_expired")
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


def execute(records, token, command, arguments, fingerprint, *, new_id, now):
    original, payload = lookup(records, token)
    if original != fingerprint:
        raise LibraryError("operation_mismatch")
    if payload is not None:
        return decode_result(payload)
    result = COMMANDS[command](LibraryMutations(records, new_id=new_id, now=now), **arguments)
    references = ()
    affected = None
    if isinstance(result, (LibraryItem, LibraryCategory)):
        references = ((result.id, result.revision),)
    elif type(result) is tuple:
        references = tuple((item.id, item.revision) for item in result)
    elif type(result) is int:
        affected = result
    generation = records.generation + int(records.changed)
    payload = json.dumps([generation, references, affected], separators=(",", ":"))
    records.connection.execute(
        "UPDATE receipts SET result=? WHERE sequence=?", (payload, token.sequence)
    )
    return decode_result(payload)
