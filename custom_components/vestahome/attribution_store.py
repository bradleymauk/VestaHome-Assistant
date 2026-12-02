"""SQLite attribution participant using the content owner's rollback-journal commit."""

import re
import sqlite3
import stat
from contextlib import closing, contextmanager
from contextvars import ContextVar
from pathlib import Path

from .library_database import LOCK_TIMEOUT_SECONDS, LibraryStorageError, _off_loop

APPLICATION_ID = 0x56484154
SCHEMA = "CREATE TABLE actions(scope TEXT NOT NULL,action TEXT NOT NULL,subject TEXT NOT NULL,actor TEXT NOT NULL,PRIMARY KEY(scope,action,subject)) STRICT"
LIMIT = 20_000
_CATEGORY_ONLY_MOVES = frozenset({"move", "move_original", "rotation_move"})
_PURGE_ACTIONS = frozenset({"purge", "purge_selected", "rotation_purge", "rotation_purge_selected"})
_BOARD_RECORD_ACTIONS = ("create", "delete", "move", "overwrite", "rename", "restore", "set_tags")
_ROTATION_RECORD_ACTIONS = (
    "rotation_delete",
    "rotation_move",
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


def prepare(connection, existing_store=None):
    """Attach before BEGIN; every database must participate in super-journal commit."""
    current = _CURRENT.get()
    if current is not None:
        current[0].attach(connection)
    elif existing_store is not None and (
        existing_store.path.exists() or existing_store.marker.exists()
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
    for action in actions:
        rows = connection.execute(
            "SELECT subject FROM actor_metadata.actions"
            " WHERE scope=? AND action=? AND subject>=? AND subject<?",
            (scope, action, prefix, end),
        ).fetchall()
        connection.executemany(
            "DELETE FROM actor_metadata.actions WHERE scope=? AND action=? AND subject=?",
            (
                (scope, action, subject)
                for (subject,) in rows
                if re.fullmatch(r"[1-9][0-9]{0,18}", subject[len(prefix) :])
                and int(subject[len(prefix) :]) <= revision
            ),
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
        if action in _CATEGORY_ONLY_MOVES | _CATEGORY_METADATA_ACTIONS | _PURGE_ACTIONS:
            # These operations keep their authorized receipts independently.
            return
        if (
            action == "publish"
            and connection.execute("SELECT 1 FROM main.entries WHERE id=?", (subject,)).fetchone()
            is None
        ):
            # An out-of-order capture may be inserted and evicted in one commit.
            return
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

    def _plain(self):
        for parent in self.path.parents:
            if parent.exists() and (
                parent.is_symlink()
                or not parent.is_dir()
                or getattr(parent.lstat(), "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                _fail()
        if self.path.exists() and (
            self.path.is_symlink()
            or not stat.S_ISREG(self.path.lstat().st_mode)
            or getattr(self.path.lstat(), "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            _fail()

    def initialize(self):
        _off_loop()
        self._plain()
        try:
            if self.path.exists():
                if (
                    not self.marker.is_file()
                    or self.marker.is_symlink()
                    or getattr(self.marker.lstat(), "st_file_attributes", 0)
                    & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or self.marker.stat().st_size != len(b"attribution-v1\n")
                    or self.marker.read_bytes() != b"attribution-v1\n"
                ):
                    _fail()
                with self.path.open("rb") as stream:
                    header = stream.read(100)
                if (
                    len(header) != 100
                    or header[:16] != b"SQLite format 3\0"
                    or int.from_bytes(header[60:64], "big") != 1
                    or int.from_bytes(header[68:72], "big") != APPLICATION_ID
                ):
                    _fail()
                return
            if self.marker.exists() or self.path.is_symlink():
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
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute("PRAGMA user_version=1")
                connection.execute("COMMIT")
            with self.marker.open("xb") as marker:
                marker.write(b"attribution-v1\n")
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
        for row in connection.execute("PRAGMA database_list"):
            schema = row[1]
            if not row[2] or Path(row[2]).parent.resolve() != self.path.parent.resolve():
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
        ) or connection.execute("PRAGMA actor_metadata.user_version").fetchone() != (1,):
            _fail()
        if connection.execute(
            "SELECT name,sql FROM actor_metadata.sqlite_master WHERE sql IS NOT NULL"
        ).fetchall() != [("actions", SCHEMA)]:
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
        if connection.execute("SELECT count(*) FROM actor_metadata.actions").fetchone()[0] >= LIMIT:
            _fail()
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
        if len(records) > 1024:
            _fail()
        for action, subject, actor in records:
            with attributed(self, actor, action, subject):
                if actor is None:
                    _fail()
        if records and (type(scope) is not str or not 1 <= len(scope) <= 128):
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

    def _snapshot(self, *, readonly):
        try:
            with closing(
                sqlite3.connect(":memory:", uri=True, autocommit=True, timeout=LOCK_TIMEOUT_SECONDS)
            ) as connection:
                connection.execute(
                    "ATTACH DATABASE ? AS actor_metadata",
                    (self.path.as_uri() + ("?mode=ro" if readonly else "?mode=rw"),),
                )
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
                return rows
        except sqlite3.Error as error:
            if (
                readonly
                and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
            ):
                return self._snapshot(readonly=False)
            _fail()
        except OSError:
            _fail()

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
