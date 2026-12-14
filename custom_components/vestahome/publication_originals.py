"""Durable, payload-free publication originals on the Library worker."""

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .board_settings_store import _pairs, _plain
from .domain.library import LibraryError, _identity
from .library_database import _off_loop
from .revision_originals import document as revision_document
from .revision_originals import original_key

DATABASE = "publication-originals.sqlite3"
REGISTRATION = "publication-originals.registered"
MAXIMUM_ORIGINALS = 100_000
SCHEMA_VERSION = 2
_REGISTRATION_CONTENT = b"vestahome-publication-originals-v2\n"
_SCHEMA = (
    "CREATE TABLE originals(operation TEXT PRIMARY KEY,actor TEXT NOT NULL CHECK(length(actor)=64),"
    "receipt TEXT NOT NULL CHECK(length(CAST(receipt AS BLOB))<=4096),"
    "kind TEXT NOT NULL CHECK(kind IN ('permit','revision')),"
    "digest BLOB NOT NULL CHECK(length(digest)=32)) STRICT, WITHOUT ROWID"
)
ATTACHED_SCHEMA = "publication_original"
_STATES = {"uncertain", "published", "blocked"}


class PublicationOriginals:
    def __init__(self, root):
        self.path = Path(root) / DATABASE
        self.marker = self.path.with_name(REGISTRATION)

    def _present(self):
        try:
            _plain(self.marker)
        except FileNotFoundError:
            try:
                _plain(self.path)
            except FileNotFoundError:
                return False
            raise ValueError() from None
        with self.marker.open("rb") as marker:
            if marker.read(len(_REGISTRATION_CONTENT) + 1) != _REGISTRATION_CONTENT:
                raise ValueError()
        _plain(self.path)
        return True

    def _register(self):
        with self.marker.open("xb") as marker:
            marker.write(_REGISTRATION_CONTENT)
            marker.flush()
            os.fsync(marker.fileno())
        if os.name != "nt":
            parent = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)

    def admit(self):
        """Check the registered participant without changing it."""
        _off_loop()
        try:
            if self._present():
                with closing(self._open()) as connection:
                    self._check(connection)
        except sqlite3.Error, OSError, ValueError, KeyError, TypeError:
            raise LibraryError("publication_original_unavailable") from None

    def _open(self, *, write=False, create=False):
        mode = "rwc" if create else "rw" if write else "ro"
        connection = sqlite3.connect(self.path.as_uri() + "?mode=" + mode, uri=True, timeout=0.25)
        try:
            connection.execute("PRAGMA trusted_schema=OFF")
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise ValueError()
            if write:
                connection.execute("PRAGMA synchronous=EXTRA")
            return connection
        except BaseException:
            connection.close()
            raise

    @staticmethod
    def _check(connection, schema="main"):
        tables = connection.execute(
            f"SELECT name,sql FROM {schema}.sqlite_schema WHERE type='table'"
        ).fetchall()
        if connection.execute(f"PRAGMA {schema}.user_version").fetchone() != (
            SCHEMA_VERSION,
        ) or tables != [("originals", _SCHEMA)]:
            raise ValueError()

    @staticmethod
    def _create(connection):
        connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        connection.execute(_SCHEMA)

    def ensure(self):
        """Prepare the participant for an attached publication transaction."""
        _off_loop()
        try:
            if self._present():
                return
            self._register()
            with closing(self._open(write=True, create=True)) as connection, connection:
                connection.execute("BEGIN IMMEDIATE")
                self._create(connection)
        except sqlite3.Error, OSError, ValueError:
            raise LibraryError("publication_original_unavailable") from None

    @staticmethod
    def _proof(operation, actor, document, digest=None):
        if digest is not None and digest != _row_digest(operation, actor, document, "permit"):
            raise ValueError()
        receipt = json.loads(document, object_pairs_hook=_pairs)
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

    def read(self, operation):
        _off_loop()
        try:
            if not self._present():
                return None
            with closing(self._open()) as connection:
                self._check(connection)
                row = connection.execute(
                    "SELECT actor,receipt,digest FROM originals WHERE operation=? AND kind='permit'",
                    (_identity(operation),),
                ).fetchone()
                return None if row is None else self._proof(operation, *row)
        except sqlite3.Error, OSError, ValueError, KeyError, TypeError:
            raise LibraryError("publication_original_unavailable") from None

    def retain(self, actor, receipt, *, first):
        """A new dispatch owns its durable claim before any provider call."""
        _off_loop()
        operation = receipt["operation"]
        document = json.dumps(receipt, separators=(",", ":"))
        try:
            create = not self._present()
            if create:
                if not first:
                    raise ValueError()
                # Partial initialization is a recovery condition, never first use again.
                self._register()
            with closing(self._open(write=True, create=create)) as connection, connection:
                connection.execute("BEGIN IMMEDIATE")
                if create:
                    self._create(connection)
                self._check(connection)
                row = connection.execute(
                    "SELECT actor,receipt,digest FROM originals WHERE operation=? AND kind='permit'",
                    (_identity(operation),),
                ).fetchone()
                previous = None if row is None else self._proof(operation, *row)
                if first and previous is not None:
                    return previous
                self._proof(operation, actor, document)
                if first:
                    self._insert(connection, "main", operation, actor, document, "permit")
                else:
                    self._settle(connection, previous, actor, receipt, document)
                return None
        except _CapacityReached:
            raise LibraryError("publication_original_capacity") from None
        except sqlite3.Error, OSError, ValueError, KeyError, TypeError:
            raise LibraryError("publication_original_unavailable") from None

    def attach(self, connection):
        """Join the acknowledged History rollback-journal transaction."""
        _off_loop()
        if not self._present():
            raise LibraryError("publication_original_unavailable")
        connection.execute(
            "ATTACH DATABASE ? AS publication_original",
            (self.path.as_uri() + "?mode=rw",),
        )
        if connection.execute("PRAGMA publication_original.journal_mode").fetchone() != ("delete",):
            raise LibraryError("publication_original_unavailable")
        connection.execute("PRAGMA publication_original.synchronous=EXTRA")
        if connection.execute("PRAGMA publication_original.synchronous").fetchone() != (3,):
            raise LibraryError("publication_original_unavailable")
        try:
            self._check(connection, ATTACHED_SCHEMA)
        except ValueError:
            raise LibraryError("publication_original_unavailable") from None

    def attach_if_present(self, connection):
        """Read-only admission to an existing journal for cross-scope identity checks."""
        try:
            if not self._present():
                return False
            self.attach(connection)
            return True
        except OSError, ValueError, sqlite3.Error:
            raise LibraryError("publication_original_unavailable") from None

    @staticmethod
    def _revision_proof(operation, actor, document, digest):
        row = json.loads(document, object_pairs_hook=_pairs)
        if (
            revision_document(row, settings=False) != document
            or digest != _row_digest(operation, actor, document, "revision")
            or original_key(row["owner"]) != operation
            or row["owner"][0] != actor
        ):
            raise ValueError()
        return row

    def read_revision_attached(self, connection, owner):
        operation = original_key(owner)
        row = connection.execute(
            "SELECT actor,receipt,digest FROM publication_original.originals "
            "WHERE operation=? AND kind='revision'",
            (operation,),
        ).fetchone()
        return None if row is None else self._revision_proof(operation, *row)

    def retain_revision_attached(self, connection, row):
        try:
            self._insert(
                connection,
                ATTACHED_SCHEMA,
                original_key(row["owner"]),
                row["owner"][0],
                revision_document(row, settings=False),
                "revision",
            )
        except _CapacityReached:
            raise LibraryError("publication_original_capacity") from None

    @staticmethod
    def _insert(connection, schema, operation, actor, document, kind):
        if (
            connection.execute(f"SELECT COUNT(*) FROM {schema}.originals").fetchone()[0]
            >= MAXIMUM_ORIGINALS
        ):
            raise _CapacityReached()
        connection.execute(
            f"INSERT INTO {schema}.originals VALUES(?,?,?,?,?)",
            (operation, actor, document, kind, _row_digest(operation, actor, document, kind)),
        )

    def settle_attached(self, connection, actor, receipt):
        """Record publication only if the exact durable reservation belongs to this writer."""
        operation = receipt["operation"]
        document = json.dumps(receipt, separators=(",", ":"))
        self._proof(operation, actor, document)
        row = connection.execute(
            "SELECT actor,receipt,digest FROM publication_original.originals "
            "WHERE operation=? AND kind='permit'",
            (operation,),
        ).fetchone()
        previous = None if row is None else self._proof(operation, *row)
        self._settle(connection, previous, actor, receipt, document, attached=True)

    @staticmethod
    def _settle(connection, previous, actor, receipt, document, *, attached=False):
        if previous is None or previous["actor"] != actor:
            raise ValueError()
        if previous["receipt"] == receipt:
            return
        if previous["receipt"] != dict(receipt, state="uncertain"):
            raise ValueError()
        update = (
            "UPDATE publication_original.originals SET receipt=?,digest=? WHERE operation=?"
            if attached
            else "UPDATE originals SET receipt=?,digest=? WHERE operation=?"
        )
        operation = receipt["operation"]
        connection.execute(
            update, (document, _row_digest(operation, actor, document, "permit"), operation)
        )

    def validate(self, check):
        """Validate the participant and fingerprint the exact retained outcomes."""
        _off_loop()
        if not self._present():
            raise ValueError()
        digest = hashlib.sha256()
        with closing(self._open()) as connection:
            self._check(connection)
            for operation, actor, receipt, kind, binding in connection.execute(
                "SELECT operation,actor,receipt,kind,digest FROM originals ORDER BY operation"
            ):
                verify = self._proof if kind == "permit" else self._revision_proof
                verify(operation, actor, receipt, binding)
                digest.update(
                    json.dumps((operation, actor, receipt, kind), separators=(",", ":")).encode()
                )
                check()
        return digest.hexdigest()


class _CapacityReached(Exception):
    pass


def _digest(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _row_digest(operation, actor, receipt, kind):
    value = json.dumps((operation, actor, receipt, kind), separators=(",", ":"))
    return hashlib.sha256(value.encode("ascii")).digest()
