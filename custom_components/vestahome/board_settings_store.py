"""Private SQLite metadata for Board Settings and its retained native-save intent."""

import hashlib
import json
import stat
from dataclasses import replace
from pathlib import Path

from . import target_preferences
from .domain.board_save import BoardSaveIntent, board_name
from .domain.board_settings import (
    MAX_PROFILES,
    VIRTUAL_NOTE_STARTUP_ENTRY_ID,
    BoardSettings,
    BoardSettingsError,
)
from .domain.history import HistoryError
from .domain.history import identity as portable_identity
from .history_installation import PUBLICATION_DATABASE, HistoryInstallation
from .library_database import _off_loop
from .note_target_settings import read_target, write_target
from .revision_originals import document as revision_document
from .revision_originals import original_key, unique_fields

MAX_INTENT = 1024 * 1024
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


def _decode_intent(payload, digest):
    if type(payload) is not str or hashlib.sha256(payload.encode("ascii")).digest() != digest:
        raise BoardSettingsError("invalid_board_settings")
    # The retained before/after images are read as a single exact value.
    value = json.loads(payload, object_pairs_hook=unique_fields)
    intent = BoardSaveIntent.from_document(value)
    if _encode_intent(intent) != payload:
        raise BoardSettingsError("invalid_board_settings")
    return intent


def _encode_intent(intent):
    return json.dumps(intent.document(), ensure_ascii=True, separators=(",", ":"), sort_keys=True)


def _target_key(owner, field):
    if len(owner) != 4:
        raise BoardSettingsError("invalid_board_settings")
    return f"{field}:{original_key(owner[:3])}:{portable_identity(owner[3])}"


def _target_original(row):
    if type(row) is dict and row.get("kind") in ("native_visibility", "native_name"):
        field = "visible" if row["kind"] == "native_visibility" else "name"
        if (
            set(row) != {"kind", "owner", field}
            or type(row["owner"]) is not list
            or (field == "visible" and type(row["visible"]) is not bool)
        ):
            raise BoardSettingsError("invalid_board_settings")
        if field == "name":
            board_name(row["name"])
        key = _target_key(row["owner"], "visibility" if field == "visible" else "name")
        return key, json.dumps(row, separators=(",", ":"), sort_keys=True)
    payload = revision_document(row, settings=True)
    return original_key(row["owner"]), payload


class BoardSettingsStore:
    """Board preferences and native-save receipts on the registered publication owner."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / PUBLICATION_DATABASE
        self._publication = HistoryInstallation(self.path)

    def _run(self, operation, *, write=False, create=False):
        """Reuse publication admission, rollback and identity checks without reading History."""
        _off_loop()
        owner = self._publication
        try:
            for parent in self.directory.parents:
                _plain(parent, directory=True)
            _plain(self.directory, directory=True)
            if not owner._admit_existing():
                if not create:
                    return operation(None)
                owner.initialize()
            _plain(self.path)
            _plain(owner._marker)
            expected = owner._read_registration()

            def apply(connection, state):
                if state.store_id != expected:
                    raise BoardSettingsError("invalid_board_settings")
                result = operation(connection)
                if write:
                    self._before_commit(connection)
                return result

            result = owner.repository._run(apply, write=write, original_only=True)
            if write:
                self._after_commit()
            return result
        except HistoryError as error:
            if error.code != "history_unavailable":
                raise BoardSettingsError("invalid_board_settings") from None
            raise BoardSettingsError() from None
        except OSError, ValueError, RecursionError:
            raise BoardSettingsError() from None

    @classmethod
    def backup_snapshot(cls, connection):
        return (
            cls._read(connection),
            read_target(connection),
            cls._read_intent(connection),
            cls._backup_originals(connection),
        )

    def _before_commit(self, connection):
        """Fault injection boundary before the durable commit."""

    def _after_commit(self):
        """Fault injection boundary after the durable commit."""

    def demand_publication(self, connection, path):
        """Refuse a reviewed Hide presented to another installation."""
        if (
            path != self.path
            or Path(connection.execute("PRAGMA database_list").fetchone()[2]) != path
        ):
            raise BoardSettingsError("board_save_recovery_required")
        registered = self._publication._read_registration()
        if (
            self._publication._ready and registered != self._publication.repository._store_id
        ) or connection.execute("SELECT store_id FROM main.state").fetchone() != (registered,):
            raise BoardSettingsError("board_save_recovery_required")

    def settle_visibility(self, connection, intent):
        self._settle_visibility(connection, intent)
        self._before_commit(connection)

    def settle_show(self, intent):
        """Show has no Schedule effects. Keep its result atomic with visibility."""
        if intent.visibility_owner is None or set(intent.after.hidden) - set(intent.before.hidden):
            raise BoardSettingsError("board_save_recovery_required")
        self._run(lambda connection: self._settle_visibility(connection, intent), write=True)

    def _settle_visibility(self, connection, intent):
        if connection is None or self._read_intent(connection) != intent:
            raise BoardSettingsError("board_save_recovery_required")
        current = self._read(connection)
        if current not in (intent.before, intent.after):
            raise BoardSettingsError("board_save_recovery_required")
        owner = intent.visibility_owner
        if owner is not None:
            (target,) = set(intent.before.hidden) ^ set(intent.after.hidden)
            visible = intent.after.is_visible(target)
            if current == intent.after:
                # Explicit Finish may see a durable change after a lost commit reply.
                if self._read_visibility(connection, owner) is not visible:
                    raise BoardSettingsError("board_save_recovery_required")
                return
            self.retain_target_original(
                connection,
                {"kind": "native_visibility", "owner": list(owner), "visible": visible},
            )
        self._save(connection, current, intent.after)

    def settle_hidden_note_startup(self, connection, previous, intent):
        """Clear the reviewed favorite in the virtual Note visibility transaction."""
        self.demand_publication(connection, self.path)
        if (
            not intent.completed
            or intent.before == intent.after
            or intent.native_before != intent.native_after
            or intent.before.preferred != VIRTUAL_NOTE_STARTUP_ENTRY_ID
            or intent.before.select_startup(str(intent.before.revision), None, available=())
            != intent.after
            or self._read_intent(connection) != previous
            or self._read(connection) != intent.before
        ):
            raise BoardSettingsError("board_settings_changed")
        self._save(connection, intent.before, intent.after)
        self._write_intent(connection, intent)
        self._before_commit(connection)

    @staticmethod
    def _read(connection):
        if connection is None:
            return BoardSettings()
        row = connection.execute(
            "SELECT revision,preferred,note_revision FROM main.preferences WHERE singleton=1"
        ).fetchone()
        if row is None:
            raise BoardSettingsError("invalid_board_settings")
        revision, preferred, note_revision = row
        profiles = target_preferences.read_native(connection, MAX_PROFILES + 1)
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
    def _read_intent(connection):
        if connection is None:
            return None
        row = BoardSettingsStore._read_original(connection, NATIVE_INTENT)
        return None if row is None else _decode_intent(*row)

    @staticmethod
    def _read_original(connection, key):
        return connection.execute(
            "SELECT payload,digest FROM main.settings_originals WHERE operation=?", (key,)
        ).fetchone()

    @staticmethod
    def _decode_target_original(key, payload, digest):
        row = json.loads(payload, object_pairs_hook=unique_fields)
        if (
            _target_original(row) != (key, payload)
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
    def read_target_original(cls, connection, owner):
        key = original_key(owner)
        row = cls._read_original(connection, key)
        return None if row is None else cls._decode_target_original(key, *row)

    @staticmethod
    def _check_capacity(connection):
        count = connection.execute(
            "SELECT COUNT(*) FROM main.settings_originals WHERE operation<>?", (NATIVE_INTENT,)
        ).fetchone()[0]
        if count >= MAX_TARGET_ORIGINALS:
            raise BoardSettingsError("board_settings_limit")

    @classmethod
    def retain_target_original(cls, connection, row):
        cls._check_capacity(connection)
        key, payload = _target_original(row)
        connection.execute(
            "INSERT INTO main.settings_originals VALUES(?,?,?)",
            (key, payload, hashlib.sha256(payload.encode("ascii")).digest()),
        )

    @classmethod
    def _read_visibility(cls, connection, owner):
        if connection is None:
            return None
        key = _target_key(owner, "visibility")
        row = cls._read_original(connection, key)
        return None if row is None else cls._decode_target_original(key, *row)["visible"]

    def inspect(self):
        """Keep native recovery evidence and the settings it describes in one SQLite snapshot."""
        return self._run(lambda connection: (self._read(connection), self._read_intent(connection)))

    def inspect_visibility(self, owner):
        """Read the live settings, recovery intent and one exact outcome together."""
        return self._run(
            lambda connection: (
                self._read(connection),
                self._read_intent(connection),
                self._read_visibility(connection, owner),
            )
        )

    @classmethod
    def _read_name(cls, connection, owner):
        if connection is None:
            return None
        key = _target_key(owner, "name")
        row = cls._read_original(connection, key)
        return None if row is None else cls._decode_target_original(key, *row)["name"]

    def inspect_rename(self, owner):
        return self._run(
            lambda connection: (
                self._read(connection),
                self._read_intent(connection),
                self._read_name(connection, owner),
            )
        )

    def load(self):
        return self._run(self._read)

    def load_intent(self):
        return self._run(self._read_intent)

    def save(self, expected, proposed):
        def apply(connection):
            if self._read(connection) != expected:
                raise BoardSettingsError("stale_board_settings")
            self._save(connection, expected, proposed)
            return proposed

        return self._run(apply, write=True, create=proposed != expected)

    @staticmethod
    def _save(connection, expected, proposed):
        if proposed == expected:
            return
        BoardSettings.from_document(proposed.document())
        before_hidden, after_hidden = frozenset(expected.hidden), frozenset(proposed.hidden)
        before = {key: (appearance, key in before_hidden) for key, appearance in expected.profiles}
        after = {key: (appearance, key in after_hidden) for key, appearance in proposed.profiles}
        target_preferences.remove(connection, before.keys() - after.keys())
        target_preferences.save_native(
            connection,
            ((key, *values) for key, values in after.items() if before.get(key) != values),
        )
        connection.execute(
            "UPDATE main.preferences SET revision=?,preferred=?,note_revision=? WHERE singleton=1",
            (proposed.revision, proposed.preferred, proposed.note_startup_revision),
        )

    def replace_intent(self, expected, proposed):
        def apply(connection):
            if self._read_intent(connection) != expected:
                raise BoardSettingsError("stale_board_settings")
            if proposed is None:
                if expected is not None:
                    connection.execute(
                        "DELETE FROM settings_originals WHERE operation=?", (NATIVE_INTENT,)
                    )
            else:
                if not proposed.completed and self._read(connection) != proposed.before:
                    raise BoardSettingsError("board_settings_changed")
                if proposed.note_profile is not None:
                    # Restoring an already completed journal after a registry race
                    # must never reapply a profile or require its old target revision.
                    if not proposed.completed:
                        self._settle_note_profile(connection, proposed)
                    elif expected is not None and not expected.completed:
                        if proposed != replace(expected, completed=True):
                            raise BoardSettingsError("board_settings_changed")
                        self._settle_note_profile(connection, proposed)
                if not proposed.completed and proposed.visibility_owner is not None:
                    self._check_capacity(connection)
                    if self._read_visibility(connection, proposed.visibility_owner) is not None:
                        raise BoardSettingsError("board_settings_changed")
                if (owner := proposed.rename_owner) is not None:
                    if not proposed.completed:
                        self._check_capacity(connection)
                        if self._read_name(connection, owner) is not None:
                            raise BoardSettingsError("board_settings_changed")
                    elif expected is not None and not expected.completed:
                        if (
                            proposed != replace(expected, completed=True)
                            or self._read(connection) != proposed.before
                        ):
                            raise BoardSettingsError("board_settings_changed")
                        self.retain_target_original(
                            connection,
                            {
                                "kind": "native_name",
                                "owner": list(owner),
                                "name": proposed.renamed_value(),
                            },
                        )
                self._write_intent(connection, proposed)
            return proposed

        return self._run(apply, write=True, create=proposed is not None)

    @staticmethod
    def _settle_note_profile(connection, intent):
        """Check the target at prepare and settle its color with the completion marker."""
        row = read_target(connection)
        revision, appearance = intent.note_profile
        if (
            row is None
            or row[1]["revision"] != revision
            or (intent.completed and BoardSettingsStore._read(connection) != intent.before)
        ):
            raise BoardSettingsError("board_settings_changed")
        history, data = row
        if intent.completed and data.get("profile", {}).get("appearance", "Black") != appearance:
            write_target(
                connection,
                history,
                data | {"revision": revision + 1, "profile": {"appearance": appearance}},
            )

    @staticmethod
    def _write_intent(connection, proposed):
        value = BoardSaveIntent.from_document(proposed.document())
        payload = _encode_intent(value)
        if len(payload) > MAX_INTENT:
            raise BoardSettingsError("board_settings_limit")
        connection.execute(
            "INSERT INTO main.settings_originals VALUES(?,?,?) ON CONFLICT(operation) "
            "DO UPDATE SET payload=excluded.payload,digest=excluded.digest",
            (NATIVE_INTENT, payload, hashlib.sha256(payload.encode("ascii")).digest()),
        )
