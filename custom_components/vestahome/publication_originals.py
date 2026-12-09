"""Durable, payload-free physical publication originals on the Library worker."""

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .board_settings_store import _pairs, _plain
from .domain.library import LibraryError, _identity
from .library_database import _off_loop

DATABASE = "publication-originals.sqlite3"
REGISTRATION = "publication-originals.registered"
MAXIMUM_ORIGINALS = 100_000
_REGISTRATION_CONTENT = b"physical-publication-originals-v1\n"
_SCHEMA = (
    "CREATE TABLE originals(operation TEXT PRIMARY KEY,actor TEXT NOT NULL CHECK(length(actor)=64),"
    "receipt TEXT NOT NULL CHECK(length(CAST(receipt AS BLOB))<=4096)) STRICT"
)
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

    def admit(self, claim_registration):
        """Admit existing storage or validate and register an earlier intact store."""
        _off_loop()
        try:
            if not self.marker.exists() and not self.marker.is_symlink():
                try:
                    _plain(self.path)
                except FileNotFoundError:
                    return
                self.validate(lambda: None, registered=False)
                claim_registration()
                self._register()
            else:
                self._present()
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
    def _check(connection):
        tables = connection.execute(
            "SELECT name,sql FROM sqlite_schema WHERE type='table'"
        ).fetchall()
        if tables != [("originals", _SCHEMA)]:
            raise ValueError()

    @staticmethod
    def _proof(operation, actor, document):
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
                    "SELECT actor,receipt FROM originals WHERE operation=?", (_identity(operation),)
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
                    connection.execute(_SCHEMA)
                self._check(connection)
                row = connection.execute(
                    "SELECT actor,receipt FROM originals WHERE operation=?", (_identity(operation),)
                ).fetchone()
                previous = None if row is None else self._proof(operation, *row)
                if first and previous is not None:
                    return previous
                if not first and (
                    previous is None
                    or previous["actor"] != actor
                    or previous["receipt"] != dict(receipt, state="uncertain")
                ):
                    raise ValueError()
                self._proof(operation, actor, document)
                if first:
                    if (
                        connection.execute("SELECT COUNT(*) FROM originals").fetchone()[0]
                        >= MAXIMUM_ORIGINALS
                    ):
                        raise _CapacityReached()
                    connection.execute(
                        "INSERT INTO originals VALUES(?,?,?)", (operation, actor, document)
                    )
                else:
                    connection.execute(
                        "UPDATE originals SET receipt=? WHERE operation=?", (document, operation)
                    )
                return None
        except _CapacityReached:
            raise LibraryError("publication_original_capacity") from None
        except sqlite3.Error, OSError, ValueError, KeyError, TypeError:
            raise LibraryError("publication_original_unavailable") from None

    def validate(self, check, *, registered=True):
        """Validate a stopped or privately staged participant before activation."""
        _off_loop()
        if registered and not self._present():
            raise ValueError()
        _plain(self.path)
        with closing(self._open()) as connection:
            self._check(connection)
            for operation, actor, receipt in connection.execute(
                "SELECT operation,actor,receipt FROM originals"
            ):
                self._proof(operation, actor, receipt)
                check()


class _CapacityReached(Exception):
    pass


def _digest(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)
