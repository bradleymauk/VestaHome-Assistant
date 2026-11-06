"""Explicit private SQLite participant; no startup defaults, migrations or authority."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .board_settings_store import _plain
from .domain.board_settings import BoardSettingsError
from .domain.shared_settings import SharedSettings, SharedSettingsError, actor, identity
from .library_database import _off_loop

FILENAME = "shared-settings.sqlite3"
MARKER = "shared-settings.registered"
APPLICATION = 0x56534853
SCHEMA = (
    "CREATE TABLE settings (singleton INTEGER PRIMARY KEY CHECK(singleton=1), payload BLOB NOT NULL) STRICT",
    "CREATE TABLE receipts (operation TEXT PRIMARY KEY, actor TEXT NOT NULL, revision INTEGER NOT NULL UNIQUE, expected BLOB NOT NULL, proposed BLOB NOT NULL) STRICT",
)


class SharedSettingsStore:
    """Off-loop operations; one retained host serializes the fixed private directory."""

    def __init__(self, directory, context):
        self.directory = Path(directory)
        if not self.directory.is_absolute() or type(context) is not tuple or len(context) != 3:
            raise SharedSettingsError()
        self.context = (actor(context[0]), actor(context[1]), identity(context[2]))
        self.path = self.directory / FILENAME

    @classmethod
    def read_context(cls, directory, collection):
        """Discover local metadata only; validate the entire store before adoption.

        This grants no gateway authority. Remote first use may explicitly retain
        these existing independent IDs instead of rebinding native content.
        """
        _off_loop()
        probe = cls(directory, (collection, collection, collection))
        probe._parents()
        try:
            probe.directory.lstat()
        except FileNotFoundError:
            return None
        try:
            with closing(probe._connect()) as connection:
                connection.execute("PRAGMA query_only=ON")
                rows = connection.execute(
                    "SELECT payload FROM settings WHERE singleton=1"
                ).fetchall()
                if len(rows) != 1:
                    raise SharedSettingsError("shared_settings_unavailable")
                context = SharedSettings(rows[0][0]).context
            if context[2] != collection:
                raise SharedSettingsError("shared_settings_context_changed")
            cls(directory, context).read()
            return context
        except OSError, sqlite3.Error, BoardSettingsError:
            raise SharedSettingsError("shared_settings_unavailable") from None

    def _parents(self):
        for parent in self.directory.parents:
            _plain(parent, directory=True)

    def _connect(self):
        self._parents()
        _plain(self.directory, directory=True)
        _plain(self.path)
        marker = self.directory / MARKER
        _plain(marker)
        with marker.open("rb") as stream:
            if stream.read(3) != b"1\n":
                raise SharedSettingsError("shared_settings_unavailable")
        if any(
            (self.directory / (FILENAME + suffix)).exists()
            or (self.directory / (FILENAME + suffix)).is_symlink()
            for suffix in ("-wal", "-shm")
        ):
            raise SharedSettingsError("shared_settings_unavailable")
        connection = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=1)
        try:
            # Bound malicious restored rows before SQLite allocates result blobs.
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 3 * 65536)
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA synchronous=EXTRA")
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise SharedSettingsError("shared_settings_unavailable")
            return connection
        except BaseException:
            connection.close()
            raise

    def initialize(self, initial, available, zones, *, before_commit=None):
        """Reserve a wholly fresh participant explicitly; a partial failure stays blocked."""
        _off_loop()
        if (
            type(initial) is not SharedSettings
            or initial.context != self.context
            or initial.revision != 1
        ):
            raise SharedSettingsError()
        value = initial.document()
        from .domain.shared_board_profiles import profiles

        if value["quiet_hours"]["time_zone"] not in zones or any(
            board not in available for board in profiles(value)
        ):
            raise SharedSettingsError("unknown_shared_board")
        try:
            self._parents()
            self.directory.mkdir(mode=0o700)
            with self.path.open("xb"):
                pass
            os.chmod(self.path, 0o600)
            with closing(sqlite3.connect(self.path)) as connection:
                connection.execute("PRAGMA synchronous=EXTRA")
                connection.execute("PRAGMA journal_mode=DELETE")
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(f"PRAGMA application_id={APPLICATION}")
                connection.execute("PRAGMA user_version=1")
                for statement in SCHEMA:
                    connection.execute(statement)
                connection.execute("INSERT INTO settings VALUES(1,?)", (initial.export(),))
                if before_commit is not None:
                    before_commit()
                connection.commit()
            self._marker()
            result = self.read()
            from .refresh_changes import changed

            changed(self, "boards", "schedules")
            return result
        except OSError, sqlite3.Error, BoardSettingsError:
            raise SharedSettingsError("shared_settings_unavailable") from None

    def _marker(self):
        descriptor = os.open(self.directory / MARKER, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(b"1\n")
            stream.flush()
            os.fsync(stream.fileno())
        if os.name != "nt":
            descriptor = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)

    def _validate(self, connection):
        if (
            connection.execute("PRAGMA application_id").fetchone() != (APPLICATION,)
            or connection.execute("PRAGMA user_version").fetchone() != (1,)
            or connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]
            or connection.execute(
                "SELECT sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            != [(SCHEMA[1],), (SCHEMA[0],)]
        ):
            raise SharedSettingsError("shared_settings_unavailable")
        rows = connection.execute("SELECT singleton,payload FROM settings").fetchall()
        if len(rows) != 1 or rows[0][0] != 1:
            raise SharedSettingsError("shared_settings_unavailable")
        current = SharedSettings(rows[0][1])
        if current.context != self.context:
            raise SharedSettingsError("shared_settings_context_changed")
        receipts = connection.execute(
            "SELECT operation,actor,revision,expected,proposed FROM receipts ORDER BY revision LIMIT 257"
        ).fetchall()
        if len(receipts) > 256 or len(receipts) != current.revision - 1:
            raise SharedSettingsError("shared_settings_unavailable")
        previous = None
        for revision, row in enumerate(receipts, 2):
            identity(row[0])
            actor(row[1])
            before, after = SharedSettings(row[3]), SharedSettings(row[4])
            if (
                row[2] != revision
                or before.context != self.context
                or after.context != self.context
                or before.revision != revision - 1
                or after.revision != revision
                or before.document()["version"] > after.document()["version"]
                or before.values() == after.values()
                or previous is not None
                and before != previous
            ):
                raise SharedSettingsError("shared_settings_unavailable")
            previous = after
        if previous is not None and previous != current:
            raise SharedSettingsError("shared_settings_unavailable")
        return current

    def _run(self, call, *, write=False):
        _off_loop()
        try:
            with closing(self._connect()) as connection:
                if not write:
                    connection.execute("PRAGMA query_only=ON")
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                try:
                    current = self._validate(connection)
                    return call(connection, current)
                finally:
                    if connection.in_transaction:
                        connection.rollback()
        except OSError, sqlite3.Error, BoardSettingsError:
            raise SharedSettingsError("shared_settings_unavailable") from None

    def read(self):
        return self._run(lambda _connection, current: current)

    def _native_edit_revision(self, revision):
        """Internal original proof for native-only edits; never creates a receipt."""
        if type(revision) is not int or revision < 1:
            raise SharedSettingsError("shared_settings_unavailable")

        def read(connection, current):
            if revision == current.revision:
                return current
            if revision == 1:
                row = connection.execute(
                    "SELECT expected FROM receipts WHERE revision=2"
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT proposed FROM receipts WHERE revision=?", (revision,)
                ).fetchone()
            if row is None:
                raise SharedSettingsError("shared_settings_unavailable")
            snapshot = SharedSettings(row[0])
            if snapshot.context != self.context or snapshot.revision != revision:
                raise SharedSettingsError("shared_settings_unavailable")
            return snapshot

        return self._run(read)

    def snapshot(self):
        """Admit complete settings and every original within one read transaction."""
        return self._run(
            lambda connection, current: (
                current.export(),
                tuple(
                    connection.execute(
                        "SELECT operation,actor,revision,expected,proposed FROM receipts ORDER BY revision"
                    )
                ),
            )
        )

    def lookup(self, operation, trusted_actor):
        identity(operation)
        actor(trusted_actor)

        def lookup(connection, _current):
            row = connection.execute(
                "SELECT actor,proposed FROM receipts WHERE operation=?", (operation,)
            ).fetchone()
            if row is None:
                return None
            if row[0] != trusted_actor:
                raise SharedSettingsError("shared_settings_operation_mismatch")
            return SharedSettings(row[1])

        return self._run(lookup)

    def update(self, operation, trusted_actor, expected, proposed, available, zones, fence):
        """Exact original replay precedes CAS; the live one-use fence owns commit admission."""
        identity(operation)
        actor(trusted_actor)
        if (
            type(expected) is not SharedSettings
            or type(proposed) is not SharedSettings
            or fence is None
        ):
            raise SharedSettingsError()

        def update(connection, current):
            row = connection.execute(
                "SELECT actor,expected,proposed FROM receipts WHERE operation=?", (operation,)
            ).fetchone()
            if row is not None:
                if row != (trusted_actor, expected.export(), proposed.export()):
                    raise SharedSettingsError("shared_settings_operation_mismatch")
                return SharedSettings(row[2])
            if current != expected:
                raise SharedSettingsError("stale_shared_settings")
            expected.validate_update(proposed, available, zones)
            if current.revision >= 257:
                raise SharedSettingsError("shared_settings_receipt_limit")
            connection.execute(
                "UPDATE settings SET payload=? WHERE singleton=1", (proposed.export(),)
            )
            connection.execute(
                "INSERT INTO receipts VALUES(?,?,?,?,?)",
                (operation, trusted_actor, proposed.revision, expected.export(), proposed.export()),
            )
            fence.claim()
            connection.commit()
            from .refresh_changes import changed

            changed(self, "boards", "schedules")
            return proposed

        return self._run(update, write=True)

    def backup(self, destination):
        """Copy one admitted SQLite snapshot plus all originals to a fresh private directory."""
        target = SharedSettingsStore(destination, self.context)

        def backup(connection, current):
            target._parents()
            target.directory.mkdir(mode=0o700)
            with target.path.open("xb"):
                pass
            os.chmod(target.path, 0o600)
            with closing(sqlite3.connect(target.path)) as copied:
                connection.backup(copied)
            target._marker()
            if target.read() != current:
                raise SharedSettingsError("shared_settings_backup_mismatch")
            return target

        return self._run(backup)

    def restore(self, destination):
        """Explicit non-overwriting copy only; the returned owner has no runtime authority."""
        return self.backup(destination)
