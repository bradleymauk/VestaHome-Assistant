"""SQLite attribution participant using the content owner's rollback-journal commit."""

import re
import sqlite3
import stat
from contextlib import closing, contextmanager
from contextvars import ContextVar
from pathlib import Path
from uuid import UUID

from .domain.board_settings import identity as board_identity
from .library_database import LOCK_TIMEOUT_SECONDS, LibraryStorageError, _off_loop

APPLICATION_ID = 0x56484154
SCHEMA_VERSION = 2
REGISTRATION = b"attribution-v2\n"
SCHEMA = "CREATE TABLE actions(scope TEXT NOT NULL,action TEXT NOT NULL,subject TEXT NOT NULL,actor TEXT NOT NULL,PRIMARY KEY(scope,action,subject)) STRICT"
NATIVE_REMOVALS_SCHEMA = (
    "CREATE TABLE native_removals(entry_id TEXT NOT NULL PRIMARY KEY,"
    "operation TEXT NOT NULL,actor TEXT NOT NULL) STRICT, WITHOUT ROWID"
)
NATIVE_REMOVAL_LIMIT = 1024
LIMIT = 20_000
CAPACITY_REFUSED = "attribution_capacity"
_CATEGORY_ONLY_MOVES = frozenset({"move", "move_original", "rotation_move"})
_PURGE_ACTIONS = frozenset({"purge", "purge_selected", "rotation_purge", "rotation_purge_selected"})
_BOARD_RECORD_ACTIONS = ("create", "delete", "move", "overwrite", "rename", "restore", "set_tags")
_ROTATION_RECORD_ACTIONS = (
    "rotation_delete",
    "rotation_move",
    "rotation_rename",
    "rotation_restore",
    "rotation_save",
    "rotation_set_tags",
)
_CATEGORY_METADATA_ACTIONS = frozenset(
    {
        "add_category",
        "rename_category",
        "reorder_categories",
        "reorder_items",
        "rotation_add_category",
        "rotation_update_category",
    }
)
_LIBRARY_ONLY = _CATEGORY_ONLY_MOVES | _CATEGORY_METADATA_ACTIONS
_CURRENT = ContextVar("vestahome_attribution", default=None)
PUBLICATION_ACTOR = ContextVar("vestahome_publication_actor", default=None)
NATIVE_ACTOR = ContextVar("vestahome_native_actor", default=None)
COMPUTER_ACTOR = ContextVar("vestahome_schedule_computer", default=None)


def _fail():
    raise LibraryStorageError("attribution_unavailable")


def valid_actor(actor):
    return type(actor) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", actor) is not None


@contextmanager
def attributed(store, actor, action, subject, *, creator=None, saver=None):
    """Only trusted host callers establish actor context, never wire payloads."""
    if store is None or actor is None:
        yield
        return
    if (
        not valid_actor(actor)
        or type(action) is not str
        or not 1 <= len(action) <= 64
        or type(subject) is not str
        or not 1 <= len(subject) <= 256
    ):
        _fail()
    token = _CURRENT.set((store, actor, action, subject, creator, saver))
    try:
        yield
    finally:
        _CURRENT.reset(token)


def prepare(connection, existing_store=None, *, ensure=False):
    """Attach before BEGIN; every database must participate in super-journal commit."""
    current = _CURRENT.get()
    if current is not None:
        # Category operations only write Library rows and the original receipt.
        # Purges still attach to retire old stamps even though they add none.
        if current[2] in _LIBRARY_ONLY and existing_store is None and not ensure:
            if connection.execute("PRAGMA main.journal_mode").fetchone() != (
                "delete",
            ) or connection.execute("PRAGMA main.synchronous").fetchone() != (3,):
                _fail()
            return
        current[0].attach(connection)
    elif existing_store is not None and (
        ensure or existing_store.path.exists() or existing_store.marker.exists()
    ):
        existing_store.attach(connection)


def _attached(connection):
    return any(row[1] == "actor_metadata" for row in connection.execute("PRAGMA database_list"))


def retire_purged_record(connection, identity, revision, *, rotation=False):
    """Remove display stamps for a permanently removed record, preserving operation keys."""
    if not _attached(connection):
        return
    scope = connection.execute("SELECT collection_id FROM main.collection").fetchone()[0]
    prefix = "record:" + identity + ":"
    end = prefix[:-1] + ";"
    actions = _ROTATION_RECORD_ACTIONS if rotation else _BOARD_RECORD_ACTIONS
    cutoff = prefix + str(revision)
    start = len(prefix) + 1
    # Decimal revisions sort numerically by length then lexical order.
    # Check both so malformed or out-of-range stamps remain outside the purge.
    connection.execute(
        "DELETE FROM actor_metadata.actions WHERE scope=?"
        f" AND action IN ({','.join('?' for _ in actions)})"
        " AND subject>=? AND subject<?"
        " AND instr(subject,char(0))=0"
        " AND substr(subject,?) GLOB '[1-9]*'"
        " AND substr(subject,?) NOT GLOB '*[^0-9]*'"
        " AND (length(subject)<? OR (length(subject)=? AND subject<=?))",
        (scope, *actions, prefix, end, start, start, len(cutoff), len(cutoff), cutoff),
    )


def retire_history_records(connection, scope, identities):
    """Retire only stamps for the exact History identities owned by this transaction."""
    if not identities or not _attached(connection):
        return
    connection.executemany(
        "DELETE FROM actor_metadata.actions WHERE scope=? AND action='publish' AND subject=?",
        ((scope, identity) for identity in identities),
    )
    connection.executemany(
        "DELETE FROM actor_metadata.actions"
        " WHERE scope=? AND action='history_saver' AND subject>=? AND subject<?",
        ((scope, identity + ":", identity + ";") for identity in identities),
    )


def commit(connection, scope, result=None):
    """Called inside the content transaction, before its fault/revocation seam."""
    current = _CURRENT.get()
    if current is not None:
        store, actor, action, subject, creator, saver = current
        if action in _LIBRARY_ONLY or action in _PURGE_ACTIONS:
            # These operations keep their authorized receipts independently.
            return
        embedded = None
        if action == "publish":
            capture = connection.execute(
                "SELECT actor FROM main.entries WHERE id=?", (subject,)
            ).fetchone()
            if capture is None:
                # An out-of-order capture can be inserted and evicted in one commit.
                return
            embedded = capture[0]
            if embedded is not None and embedded != actor:
                _fail()
        if (
            creator is not None
            and connection.execute(
                "SELECT 1 FROM actor_metadata.actions WHERE scope=? AND action='schedule_creator' AND subject=?",
                (scope, creator),
            ).fetchone()
            is not None
        ):
            # Replaying a receipt never reaches this mutation hook. A new create
            # must not recycle a removed schedule identity and inherit its actor.
            _fail()
        # An embedded publisher already travels with the capture and its hash.
        # The independently reviewed last saver still needs its own stamp.
        if embedded is None:
            store.write(connection, scope, action, subject, actor)
        if saver is not None:
            saver_actor, saved = saver
            if not valid_actor(saver_actor):
                _fail()
            store.write(connection, scope, "history_saver", subject + ":" + saved, saver_actor)
        for identity, revision in getattr(result, "references", ()):
            store.write(
                connection, scope, action, "record:" + identity + ":" + str(revision), actor
            )
        if creator is not None:
            store.write(connection, scope, "schedule_creator", creator, actor)
            computer = COMPUTER_ACTOR.get()
            if computer is not None:
                store.write(connection, scope, "schedule_computer", creator, computer)


class AttributionStore:
    """Private actor references; names remain in the independently editable profile."""

    def __init__(self, path):
        self.path = Path(path)
        self.marker = self.path.with_suffix(".registered")
        if not self.path.is_absolute():
            _fail()

    @staticmethod
    def _metadata(path, *, directory=False):
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            return None
        expected_type = stat.S_ISDIR if directory else stat.S_ISREG
        if not expected_type(metadata.st_mode) or (
            getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            _fail()
        return metadata

    def initialize(self):
        _off_loop()
        try:
            for parent in self.path.parents:
                self._metadata(parent, directory=True)
            database = self._metadata(self.path)
            registration = self._metadata(self.marker)
            if database is not None:
                if (
                    registration is None
                    or registration.st_size != len(REGISTRATION)
                    or self.marker.read_bytes() != REGISTRATION
                ):
                    _fail()
                with self.path.open("rb") as stream:
                    header = stream.read(100)
                if (
                    len(header) != 100
                    or header[:16] != b"SQLite format 3\0"
                    or int.from_bytes(header[60:64], "big") != SCHEMA_VERSION
                    or int.from_bytes(header[68:72], "big") != APPLICATION_ID
                ):
                    _fail()
                return
            if registration is not None:
                _fail()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # Exclusive reservation makes an interrupted initialization fail closed.
            with self.path.open("xb"):
                pass
            with closing(
                sqlite3.connect(self.path, autocommit=True, timeout=LOCK_TIMEOUT_SECONDS)
            ) as connection:
                connection.execute("PRAGMA journal_mode=DELETE")
                connection.execute("PRAGMA synchronous=EXTRA")
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(SCHEMA)
                connection.execute(NATIVE_REMOVALS_SCHEMA)
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                connection.execute("COMMIT")
            with self.marker.open("xb") as marker:
                marker.write(REGISTRATION)
                marker.flush()
                import os

                os.fsync(marker.fileno())
        except OSError, sqlite3.Error:
            _fail()

    def attach(self, connection):
        self.initialize()
        # URI mode forbids re-creating a file removed between admission and ATTACH.
        connection.execute(
            "ATTACH DATABASE ? AS actor_metadata", (self.path.as_uri() + "?mode=rw",)
        )
        root = self.path.parent.resolve()
        for row in connection.execute("PRAGMA database_list"):
            schema = row[1]
            if not row[2]:
                _fail()
            path = Path(row[2])
            if path.parent.resolve() != root or path.stat().st_dev != self.path.stat().st_dev:
                _fail()
            if not re.fullmatch(r"[A-Za-z_]+", schema):
                _fail()
            if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
                _fail()
            connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")
            if connection.execute(f"PRAGMA {schema}.synchronous").fetchone() != (3,):
                _fail()
        self._validate(connection)

    @staticmethod
    def _validate(connection):
        if connection.execute("PRAGMA actor_metadata.application_id").fetchone() != (
            APPLICATION_ID,
        ) or connection.execute("PRAGMA actor_metadata.user_version").fetchone() != (
            SCHEMA_VERSION,
        ):
            _fail()
        if connection.execute(
            "SELECT name,sql FROM actor_metadata.sqlite_master WHERE sql IS NOT NULL ORDER BY name"
        ).fetchall() != [("actions", SCHEMA), ("native_removals", NATIVE_REMOVALS_SCHEMA)]:
            _fail()
        if connection.execute("PRAGMA actor_metadata.quick_check(1)").fetchone() != ("ok",):
            _fail()
        if connection.execute("SELECT count(*) FROM actor_metadata.actions").fetchone()[0] > LIMIT:
            _fail()

    @staticmethod
    def write(connection, scope, action, subject, actor):
        if type(scope) is not str or not 1 <= len(scope) <= 128:
            _fail()
        existing = connection.execute(
            "SELECT actor FROM actor_metadata.actions WHERE scope=? AND action=? AND subject=?",
            (scope, action, subject),
        ).fetchone()
        if existing is not None:
            if not valid_actor(existing[0]):
                _fail()
            return
        count = connection.execute("SELECT count(*) FROM actor_metadata.actions").fetchone()[0]
        if count > LIMIT:
            _fail()
        if count == LIMIT:
            # The enclosing transaction rolls back. This is a valid full store,
            # so exact originals and reads must still be admitted.
            raise LibraryStorageError(CAPACITY_REFUSED)
        connection.execute(
            "INSERT INTO actor_metadata.actions VALUES(?,?,?,?)", (scope, action, subject, actor)
        )

    def resolve(self, scope, action, subject):
        _off_loop()
        if not self.path.exists() and not self.marker.exists():
            return None
        self.initialize()
        return self._resolve(scope, action, subject, readonly=True)

    def record(self, scope, records):
        """Idempotently project a retained native receipt in one metadata commit."""
        _off_loop()
        records = tuple(records)
        if not records:
            return
        if len(records) > 1024:
            _fail()
        for action, subject, actor in records:
            with attributed(self, actor, action, subject):
                if actor is None:
                    _fail()
        if type(scope) is not str or not 1 <= len(scope) <= 128:
            _fail()
        self.initialize()
        try:
            with closing(
                sqlite3.connect(":memory:", uri=True, autocommit=True, timeout=LOCK_TIMEOUT_SECONDS)
            ) as connection:
                # Metadata-only projection has one disk participant; no content
                # owner is being committed through this connection.
                connection.execute(
                    "ATTACH DATABASE ? AS actor_metadata", (self.path.as_uri() + "?mode=rw",)
                )
                if connection.execute("PRAGMA actor_metadata.journal_mode").fetchone() != (
                    "delete",
                ):
                    _fail()
                connection.execute("PRAGMA actor_metadata.synchronous=EXTRA")
                self._validate(connection)
                # Existing immutable receipts need no writer reservation. Keep
                # the proof in one read snapshot; missing rows use the original
                # write transaction and recheck each key there, never a cache.
                connection.execute("BEGIN")
                if self._recorded(connection, scope, records):
                    connection.execute("COMMIT")
                    return
                connection.execute("ROLLBACK")
                connection.execute("BEGIN IMMEDIATE")
                for action, subject, actor in records:
                    self.write(connection, scope, action, subject, actor)
                connection.execute("COMMIT")
        except OSError, sqlite3.Error:
            _fail()

    @staticmethod
    def _recorded(connection, scope, records):
        for action, subject, _actor in records:
            row = connection.execute(
                "SELECT actor FROM actor_metadata.actions WHERE scope=? AND action=? AND subject=?",
                (scope, action, subject),
            ).fetchone()
            if row is None:
                return False
            if not valid_actor(row[0]):
                _fail()
        return True

    def snapshot(self):
        """Read bounded, validated private rows without initializing missing stores."""
        _off_loop()
        if not self.path.exists() and not self.marker.exists():
            return None
        self.initialize()
        return self._snapshot(readonly=True)

    def backup_snapshot(self):
        """Capture attribution and native removal originals in one read snapshot."""
        _off_loop()
        if self._missing():
            return None, ()
        self.initialize()
        return self._snapshot(readonly=True, include_removals=True)

    def _snapshot(self, *, readonly, include_removals=False):
        try:
            with self._open_metadata(readonly=readonly) as connection:
                if include_removals:
                    connection.execute("BEGIN")
                self._validate(connection)
                rows = tuple(
                    connection.execute(
                        "SELECT scope,action,subject,actor FROM actor_metadata.actions ORDER BY scope,action,subject"
                    )
                )
                for scope, action, subject, actor in rows:
                    if type(scope) is not str or not 1 <= len(scope) <= 128:
                        _fail()
                    with attributed(self, actor, action, subject):
                        if actor is None:
                            _fail()
                return (rows, self._removal_rows(connection)) if include_removals else rows
        except sqlite3.Error as error:
            if (
                readonly
                and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
            ):
                return self._snapshot(readonly=False, include_removals=include_removals)
            _fail()
        except OSError:
            _fail()

    @staticmethod
    def _validate_removal(entry_id, operation, actor):
        board_identity(entry_id)
        try:
            if not valid_actor(actor) or type(operation) is not str:
                _fail()
            identity = UUID(operation)
            if not identity.int or str(identity) != operation:
                _fail()
        except ValueError:
            _fail()

    @classmethod
    def _removal_rows(cls, connection):
        rows = tuple(
            connection.execute(
                "SELECT entry_id,operation,actor FROM actor_metadata.native_removals "
                "ORDER BY entry_id LIMIT ?",
                (NATIVE_REMOVAL_LIMIT + 1,),
            )
        )
        if len(rows) > NATIVE_REMOVAL_LIMIT:
            _fail()
        for row in rows:
            cls._validate_removal(*row)
        return rows

    def native_removal_rows(self, *, readonly=True):
        _off_loop()
        if self._missing():
            return ()
        self.initialize()
        try:
            with self._open_metadata(readonly=readonly) as connection:
                connection.execute("BEGIN")
                self._validate(connection)
                return self._removal_rows(connection)
        except sqlite3.Error as error:
            if (
                readonly
                and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
            ):
                return self.native_removal_rows(readonly=False)
            _fail()
        except OSError:
            _fail()

    def retain_native_removal(self, entry_id, operation, actor):
        """Only the first operation and actor for a removed native entry are durable."""
        _off_loop()
        self._validate_removal(entry_id, operation, actor)
        self.initialize()
        try:
            with self._open_metadata(readonly=False) as connection:
                connection.execute("BEGIN IMMEDIATE")
                self._validate(connection)
                old = connection.execute(
                    "SELECT operation,actor FROM actor_metadata.native_removals WHERE entry_id=?",
                    (entry_id,),
                ).fetchone()
                if old is not None:
                    self._validate_removal(entry_id, *old)
                    return old
                if (
                    connection.execute(
                        "SELECT count(*) FROM actor_metadata.native_removals"
                    ).fetchone()[0]
                    >= NATIVE_REMOVAL_LIMIT
                ):
                    raise LibraryStorageError("board_settings_limit")
                connection.execute(
                    "INSERT INTO actor_metadata.native_removals VALUES(?,?,?)",
                    (entry_id, operation, actor),
                )
                connection.execute("COMMIT")
                return operation, actor
        except OSError, sqlite3.Error:
            _fail()

    def _missing(self):
        return not any(path.exists() or path.is_symlink() for path in (self.path, self.marker))

    @contextmanager
    def _open_metadata(self, *, readonly):
        with closing(
            sqlite3.connect(":memory:", uri=True, autocommit=True, timeout=LOCK_TIMEOUT_SECONDS)
        ) as connection:
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute(
                "ATTACH DATABASE ? AS actor_metadata",
                (self.path.as_uri() + ("?mode=ro" if readonly else "?mode=rw"),),
            )
            if connection.execute("PRAGMA actor_metadata.journal_mode").fetchone() != ("delete",):
                _fail()
            if not readonly:
                connection.execute("PRAGMA actor_metadata.synchronous=EXTRA")
            yield connection

    def _resolve(self, scope, action, subject, *, readonly):
        try:
            with closing(
                sqlite3.connect(":memory:", uri=True, autocommit=True, timeout=LOCK_TIMEOUT_SECONDS)
            ) as connection:
                connection.execute(
                    "ATTACH DATABASE ? AS actor_metadata",
                    (self.path.as_uri() + ("?mode=ro" if readonly else "?mode=rw"),),
                )
                self._validate(connection)
                value = connection.execute(
                    "SELECT actor FROM actor_metadata.actions WHERE scope=? AND action=? AND subject=?",
                    (scope, action, subject),
                ).fetchone()
                if value is not None and not valid_actor(value[0]):
                    _fail()
                return value[0] if value is not None else None
        except sqlite3.Error as error:
            if (
                readonly
                and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
            ):
                # Only guarded native rollback may write during this read.
                return self._resolve(scope, action, subject, readonly=False)
            _fail()
        except OSError:
            _fail()
