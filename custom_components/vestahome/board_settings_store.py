"""Private SQLite metadata for Board Settings and its retained native-save intent."""

import hashlib
import json
import os
import sqlite3
import stat
from contextlib import closing, contextmanager
from pathlib import Path

from . import target_preferences
from .domain.board_save import BoardSaveIntent
from .domain.board_settings import MAX_PROFILES, BoardSettings, BoardSettingsError
from .library_database import _off_loop
from .note_target_settings import read_target
from .revision_originals import document as revision_document
from .revision_originals import original_key

APPLICATION_ID = 0x56484253
SCHEMA_VERSION = 4
ATTACHED_SCHEMA = "board_settings"
BOARD_SETTINGS_DIRECTORY = "board-settings"
BOARD_SETTINGS_DATABASE = BOARD_SETTINGS_DIRECTORY + "/settings.sqlite3"
MAX_INTENT = 1024 * 1024
MAX_DATABASE = 4 * MAX_INTENT
MAX_TARGET_ORIGINALS = 4096
NATIVE_INTENT = "native-save"
SCHEMA = {
    "preferences": "CREATE TABLE preferences(singleton INTEGER PRIMARY KEY CHECK(singleton=1),"
    "revision INTEGER NOT NULL CHECK(revision>=0),preferred TEXT,"
    "note_revision INTEGER NOT NULL CHECK(note_revision>=0)) STRICT",
    "target_preferences": target_preferences.TABLE,
    "settings_originals": "CREATE TABLE settings_originals(operation TEXT PRIMARY KEY,"
    "payload TEXT NOT NULL CHECK(length(payload)<=1048576),digest BLOB NOT NULL "
    "CHECK(length(digest)=32)) STRICT, WITHOUT ROWID",
}


def _plain(path, directory=False):
    metadata = path.lstat()
    if getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or not (
        stat.S_ISDIR(metadata.st_mode) if directory else stat.S_ISREG(metadata.st_mode)
    ):
        raise BoardSettingsError("invalid_board_settings")
    return metadata


def _pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            raise BoardSettingsError("invalid_board_settings")
        result[key] = value
    return result


def _decode_intent(payload, digest):
    if type(payload) is not str or hashlib.sha256(payload.encode("ascii")).digest() != digest:
        raise BoardSettingsError("invalid_board_settings")
    # The retained before/after images are read as a single exact value.
    value = json.loads(payload, object_pairs_hook=_pairs)
    intent = BoardSaveIntent.from_document(value)
    if _encode_intent(intent) != payload:
        raise BoardSettingsError("invalid_board_settings")
    return intent


def _encode_intent(intent):
    return json.dumps(intent.document(), ensure_ascii=True, separators=(",", ":"), sort_keys=True)


class BoardSettingsStore:
    """Off-loop CAS operations over one settings database and one native-save slot."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / "settings.sqlite3"

    @classmethod
    def for_content(cls, directory):
        return cls(Path(directory) / BOARD_SETTINGS_DIRECTORY)

    def ensure(self):
        if self._exists():
            return
        with self._transaction(write=True, create=True):
            pass

    def attach_note_target(self, connection, history_path):
        if not self._exists():
            return
        self.attach_for_visibility(connection, history_path)
        self._validate_schema(connection, ATTACHED_SCHEMA)

    def backup_snapshot(self):
        with self._transaction() as connection:
            if connection is None:
                return None
            return (
                self._read(connection),
                read_target(connection, "main"),
                self._read_intent(connection),
                self._backup_originals(connection),
            )

    def _exists(self):
        for parent in self.directory.parents:
            _plain(parent, directory=True)
        try:
            _plain(self.directory, directory=True)
        except FileNotFoundError:
            return False
        if _plain(self.path).st_size > MAX_DATABASE:
            raise BoardSettingsError("invalid_board_settings")
        with self.path.open("rb") as source:
            header = source.read(100)
        if (
            len(header) != 100
            or header[:16] != b"SQLite format 3\0"
            or int.from_bytes(header[60:64], "big") != SCHEMA_VERSION
            or int.from_bytes(header[68:72], "big") != APPLICATION_ID
        ):
            raise BoardSettingsError("invalid_board_settings")
        for suffix in ("-journal", "-wal", "-shm"):
            try:
                auxiliary = _plain(self.path.with_name(self.path.name + suffix))
            except FileNotFoundError:
                continue
            if suffix != "-journal" or auxiliary.st_size > MAX_DATABASE:
                raise BoardSettingsError("invalid_board_settings")
        return True

    @contextmanager
    def _transaction(self, *, write=False, create=False):
        _off_loop()
        try:
            exists = self._exists()
            if not exists and not create:
                yield None
                return
            if not exists:
                self.directory.mkdir(mode=0o700)
                os.close(os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
            with closing(
                sqlite3.connect(
                    self.path.absolute().as_uri() + "?mode=rw", uri=True, autocommit=True, timeout=1
                )
            ) as connection:
                connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_INTENT + 4096)
                connection.execute("PRAGMA trusted_schema=OFF")
                connection.execute("PRAGMA synchronous=EXTRA")
                if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                    raise BoardSettingsError("invalid_board_settings")
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                if not exists:
                    connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                    connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                    for statement in SCHEMA.values():
                        connection.execute(statement)
                    connection.execute("INSERT INTO preferences VALUES(1,0,NULL,0)")
                self._validate_schema(connection, "main")
                yield connection
                if write:
                    self._before_commit(connection)
                connection.execute("COMMIT")
                if write:
                    self._after_commit()
        except OSError, sqlite3.Error, ValueError, RecursionError:
            raise BoardSettingsError() from None

    def _before_commit(self, connection):
        """Fault injection boundary before the durable commit."""

    def _after_commit(self):
        """Fault injection boundary after the durable commit."""

    @staticmethod
    def _validate_schema(connection, schema):
        if (
            connection.execute(f"PRAGMA {schema}.application_id").fetchone() != (APPLICATION_ID,)
            or connection.execute(f"PRAGMA {schema}.user_version").fetchone() != (SCHEMA_VERSION,)
            or dict(
                connection.execute(
                    f"SELECT name,sql FROM {schema}.sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
                )
            )
            != SCHEMA  # noqa: S608 -- fixed internal schema aliases
        ):
            raise BoardSettingsError("invalid_board_settings")

    def attach_for_visibility(self, connection, schedule_path):
        """Join the Schedule writer with the prepared settings database."""
        if not self._exists() or self.path.stat().st_dev != schedule_path.stat().st_dev:
            raise BoardSettingsError("board_save_recovery_required")
        connection.execute(
            f"ATTACH DATABASE ? AS {ATTACHED_SCHEMA}", (self.path.absolute().as_uri() + "?mode=rw",)
        )
        for schema in ("main", ATTACHED_SCHEMA):
            if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
                raise BoardSettingsError("board_save_recovery_required")
            connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")

    def settle_visibility(self, connection, intent):
        self._validate_schema(connection, ATTACHED_SCHEMA)
        if self._read_intent(connection, ATTACHED_SCHEMA) != intent:
            raise BoardSettingsError("board_save_recovery_required")
        current = self._read(connection, ATTACHED_SCHEMA)
        if current not in (intent.before, intent.after):
            raise BoardSettingsError("board_save_recovery_required")
        self._save(connection, current, intent.after, ATTACHED_SCHEMA)
        self._before_commit(connection)

    def settle_hidden_note_startup(self, connection, previous, intent):
        """Clear the reviewed favorite in the virtual Note visibility transaction."""
        self._validate_schema(connection, ATTACHED_SCHEMA)
        if (
            not intent.completed
            or intent.before == intent.after
            or intent.native_before != intent.native_after
            or intent.before.clear_hidden_note_startup() != intent.after
            or self._read_intent(connection, ATTACHED_SCHEMA) != previous
            or self._read(connection, ATTACHED_SCHEMA) != intent.before
        ):
            raise BoardSettingsError("board_settings_changed")
        self._save(connection, intent.before, intent.after, ATTACHED_SCHEMA)
        self._write_intent(connection, intent, ATTACHED_SCHEMA)
        self._before_commit(connection)

    @staticmethod
    def _read(connection, schema="main"):
        if connection is None:
            return BoardSettings()
        row = connection.execute(
            f"SELECT revision,preferred,note_revision FROM {schema}.preferences WHERE singleton=1"
        ).fetchone()
        if row is None:
            raise BoardSettingsError("invalid_board_settings")
        revision, preferred, note_revision = row
        profiles = target_preferences.read_native(connection, schema, MAX_PROFILES + 1)
        if any(hidden not in (0, 1) for _, _, hidden in profiles):
            raise BoardSettingsError("invalid_board_settings")
        return BoardSettings.from_document(
            BoardSettings(
                revision,
                tuple((key, appearance) for key, appearance, _ in profiles),
                preferred,
                tuple(key for key, _, hidden in profiles if hidden),
                note_revision,
            ).document()
        )

    @staticmethod
    def _read_intent(connection, schema="main"):
        if connection is None:
            return None
        row = BoardSettingsStore._read_original(connection, schema, NATIVE_INTENT)
        return None if row is None else _decode_intent(*row)

    @staticmethod
    def _read_original(connection, schema, key):
        return connection.execute(
            f"SELECT payload,digest FROM {schema}.settings_originals WHERE operation=?", (key,)
        ).fetchone()

    @staticmethod
    def _decode_target_original(key, payload, digest):
        row = json.loads(payload, object_pairs_hook=_pairs)
        if (
            revision_document(row, settings=True) != payload
            or original_key(row["owner"]) != key
            or hashlib.sha256(payload.encode("ascii")).digest() != digest
        ):
            raise BoardSettingsError("invalid_board_settings")
        return row

    @classmethod
    def _backup_originals(cls, connection):
        rows = connection.execute(
            "SELECT operation,payload,digest FROM settings_originals WHERE operation<>? "
            "ORDER BY operation LIMIT ?",
            (NATIVE_INTENT, MAX_TARGET_ORIGINALS + 1),
        ).fetchall()
        if len(rows) > MAX_TARGET_ORIGINALS:
            raise BoardSettingsError("invalid_board_settings")
        return tuple(cls._decode_target_original(*row) for row in rows)

    @classmethod
    def read_target_original(cls, connection, schema, owner):
        key = original_key(owner)
        row = cls._read_original(connection, schema, key)
        return None if row is None else cls._decode_target_original(key, *row)

    @staticmethod
    def retain_target_original(connection, schema, row):
        count = connection.execute(
            f"SELECT COUNT(*) FROM {schema}.settings_originals WHERE operation<>?", (NATIVE_INTENT,)
        ).fetchone()[0]
        if count >= MAX_TARGET_ORIGINALS:
            raise BoardSettingsError("board_settings_limit")
        payload = revision_document(row, settings=True)
        connection.execute(
            f"INSERT INTO {schema}.settings_originals VALUES(?,?,?)",  # noqa: S608
            (original_key(row["owner"]), payload, hashlib.sha256(payload.encode("ascii")).digest()),
        )

    def load(self):
        with self._transaction() as connection:
            return self._read(connection)

    def load_intent(self):
        with self._transaction() as connection:
            return self._read_intent(connection)

    def save(self, expected, proposed):
        with self._transaction(write=True, create=proposed != expected) as connection:
            if self._read(connection) != expected:
                raise BoardSettingsError("stale_board_settings")
            self._save(connection, expected, proposed, "main")
        return proposed

    @staticmethod
    def _save(connection, expected, proposed, schema):
        if proposed == expected:
            return
        BoardSettings.from_document(proposed.document())
        before_hidden, after_hidden = frozenset(expected.hidden), frozenset(proposed.hidden)
        before = {key: (appearance, key in before_hidden) for key, appearance in expected.profiles}
        after = {key: (appearance, key in after_hidden) for key, appearance in proposed.profiles}
        target_preferences.remove(connection, schema, before.keys() - after.keys())
        target_preferences.save_native(
            connection,
            schema,
            ((key, *values) for key, values in after.items() if before.get(key) != values),
        )
        connection.execute(
            f"UPDATE {schema}.preferences SET revision=?,preferred=?,note_revision=? WHERE singleton=1",  # noqa: S608
            (proposed.revision, proposed.preferred, proposed.note_startup_revision),
        )

    def replace_intent(self, expected, proposed):
        with self._transaction(write=True, create=proposed is not None) as connection:
            if self._read_intent(connection) != expected:
                raise BoardSettingsError("stale_board_settings")
            if proposed is None:
                if expected is not None:
                    connection.execute(
                        "DELETE FROM settings_originals WHERE operation=?", (NATIVE_INTENT,)
                    )
            else:
                self._write_intent(connection, proposed, "main")
        return proposed

    @staticmethod
    def _write_intent(connection, proposed, schema):
        value = BoardSaveIntent.from_document(proposed.document())
        payload = _encode_intent(value)
        if len(payload) > MAX_INTENT:
            raise BoardSettingsError("board_settings_limit")
        connection.execute(
            f"INSERT INTO {schema}.settings_originals VALUES(?,?,?) ON CONFLICT(operation) "  # noqa: S608 -- fixed schema
            "DO UPDATE SET payload=excluded.payload,digest=excluded.digest",
            (NATIVE_INTENT, payload, hashlib.sha256(payload.encode("ascii")).digest()),
        )
