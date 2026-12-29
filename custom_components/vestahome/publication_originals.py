"""Exact publication originals owned by the History SQLite transaction."""

import hashlib
import json
from dataclasses import dataclass

from .domain.library import LibraryError, _identity
from .revision_originals import document as revision_document
from .revision_originals import original_key, unique_fields

MAXIMUM_ORIGINALS = 100_000
SCHEMA = (
    "CREATE TABLE publication_originals("
    "operation TEXT PRIMARY KEY,actor TEXT NOT NULL CHECK(length(actor)=64),"
    "receipt TEXT NOT NULL CHECK(length(CAST(receipt AS BLOB))<=4096),"
    "kind TEXT NOT NULL CHECK(kind IN ('permit','revision')),"
    "digest BLOB NOT NULL CHECK(length(digest)=32)) STRICT, WITHOUT ROWID"
)
_STATES = {"uncertain", "published", "blocked"}


def command_fingerprint(
    target, message, options, *, source_id=None, revision=None, quiet_override=False
):
    """Bind a reviewed frame and its effects independently of actor and operation keys."""
    # A missing optional step and its explicit device default have the same
    # meaning. Zero delay is a real selection and must survive normalization.
    effects = {key: value for key, value in (options or {}).items() if value is not None}
    if quiet_override:
        effects["quiet_override"] = True
    command = [target, message.to_data(), effects, source_id]
    if revision is not None:
        command.append(revision)
    encoded = json.dumps(command, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class VirtualOriginal:
    """A native virtual write has no physical claim before its only transaction."""

    actor: str
    receipt: dict

    def insert(self, connection):
        operation = self.receipt["operation"]
        document = json.dumps(self.receipt, separators=(",", ":"))
        _permit_proof(operation, self.actor, document)
        if self.receipt["state"] != "published" or read_permit(connection, operation):
            raise LibraryError("invalid_publication")
        _insert(connection, operation, self.actor, document, "permit")


def _permit_proof(operation, actor, document, digest=None):
    if digest is not None and digest != _row_digest(operation, actor, document, "permit"):
        raise ValueError()
    receipt = json.loads(document, object_pairs_hook=unique_fields)
    if (
        type(receipt) is not dict
        or set(receipt)
        != {
            "collection",
            "operation",
            "permit",
            "target",
            "name",
            "zone",
            "quiet_blocked",
            "fingerprint",
            "state",
        }
        or receipt["operation"] != _identity(operation)
        or receipt["state"] not in _STATES
        or not _digest(actor)
        or not _digest(receipt["fingerprint"])
        or type(receipt["quiet_blocked"]) is not bool
        or type(receipt["name"]) is not str
        or type(receipt["zone"]) is not str
    ):
        raise ValueError()
    for field in ("collection", "permit", "target"):
        _identity(receipt[field])
    return dict(actor=actor, receipt=receipt)


def _revision_proof(operation, actor, document, digest):
    row = json.loads(document, object_pairs_hook=unique_fields)
    if (
        revision_document(row, settings=False) != document
        or digest != _row_digest(operation, actor, document, "revision")
        or original_key(row["owner"]) != operation
        or row["owner"][0] != actor
    ):
        raise ValueError()
    return row


def _find(connection, operation, kind):
    return connection.execute(
        "SELECT actor,receipt,digest FROM publication_originals WHERE operation=? AND kind=?",
        (operation, kind),
    ).fetchone()


def read_permit(connection, operation):
    row = _find(connection, _identity(operation), "permit")
    return None if row is None else _permit_proof(operation, *row)


def claim_permit(connection, actor, receipt):
    """Reserve an exact uncertain delivery before it can reach a provider."""
    operation = receipt["operation"]
    document = json.dumps(receipt, separators=(",", ":"))
    previous = read_permit(connection, operation)
    if previous is not None:
        return previous
    _permit_proof(operation, actor, document)
    if receipt["state"] != "uncertain":
        raise ValueError()
    _insert(connection, operation, actor, document, "permit")
    return None


def settle_permit(connection, actor, receipt):
    """Adopt a terminal outcome only for the exact durable reservation."""
    operation = receipt["operation"]
    document = json.dumps(receipt, separators=(",", ":"))
    _permit_proof(operation, actor, document)
    if receipt["state"] not in {"published", "blocked"}:
        raise ValueError()
    previous = read_permit(connection, operation)
    if previous is None or previous["actor"] != actor:
        raise ValueError()
    if previous["receipt"] == receipt:
        return
    if previous["receipt"] != dict(receipt, state="uncertain"):
        raise ValueError()
    connection.execute(
        "UPDATE publication_originals SET receipt=?,digest=? WHERE operation=?",
        (document, _row_digest(operation, actor, document, "permit"), operation),
    )


def read_revision(connection, owner):
    operation = original_key(owner)
    row = _find(connection, operation, "revision")
    return None if row is None else _revision_proof(operation, *row)


def retain_revision(connection, row):
    _insert(
        connection,
        original_key(row["owner"]),
        row["owner"][0],
        revision_document(row, settings=False),
        "revision",
    )


def _insert(connection, operation, actor, document, kind):
    if (
        connection.execute("SELECT COUNT(*) FROM publication_originals").fetchone()[0]
        >= MAXIMUM_ORIGINALS
    ):
        raise LibraryError("publication_original_capacity")
    connection.execute(
        "INSERT INTO publication_originals VALUES(?,?,?,?,?)",
        (operation, actor, document, kind, _row_digest(operation, actor, document, kind)),
    )


def fingerprint(connection, check):
    """Bind backup admission to exact originals independently of History revision."""
    digest = hashlib.sha256()
    for operation, actor, receipt, kind, binding in connection.execute(
        "SELECT operation,actor,receipt,kind,digest FROM publication_originals ORDER BY operation"
    ):
        verify = _permit_proof if kind == "permit" else _revision_proof
        verify(operation, actor, receipt, binding)
        digest.update(json.dumps((operation, actor, receipt, kind), separators=(",", ":")).encode())
        check()
    return digest.hexdigest()


def _digest(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _row_digest(operation, actor, receipt, kind):
    value = json.dumps((operation, actor, receipt, kind), separators=(",", ":"))
    return hashlib.sha256(value.encode("ascii")).digest()
