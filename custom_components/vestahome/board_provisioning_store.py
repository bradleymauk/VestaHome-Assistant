"""Configuration-owned private credential/binding participant, outside content bundles.

This HA facility is not encrypted at rest. Standard HA backups may include keys.
"""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .board_settings_store import _plain
from .domain.board_provisioning import MAX_BYTES, BoardProvisioning
from .domain.board_settings import BoardSettingsError
from .domain.shared_settings import SharedSettingsError, actor, identity
from .library_database import _off_loop

FILENAME = "board-provisioning.sqlite3"
MARKER = "board-provisioning.registered"
APPLICATION = 0x56534250
SCHEMA = "CREATE TABLE state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), payload BLOB NOT NULL) STRICT"


class BoardProvisioningStore:
    """One retained worker owns native transactions; data never establishes authority."""

    def __init__(self, directory, context):
        self.directory = Path(directory)
        if (
            not self.directory.is_absolute()
            or str(self.directory).startswith("\\\\")
            or type(context) is not tuple
            or len(context) != 3
        ):
            raise SharedSettingsError("invalid_board_provisioning")
        self.context = actor(context[0]), actor(context[1]), identity(context[2])
        self.path = self.directory / FILENAME

    def _parents(self):
        for parent in self.directory.parents:
            _plain(parent, directory=True)

    def initialize(self, fence, *, initial=None):
        _off_loop()
        initial = BoardProvisioning.empty(self.context) if initial is None else initial
        if type(initial) is not BoardProvisioning or initial.context != self.context:
            raise SharedSettingsError("invalid_board_provisioning")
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
                connection.execute(SCHEMA)
                connection.execute(
                    "INSERT INTO state VALUES(1,?)",
                    (initial.private_bytes(),),
                )
                fence.claim()
                connection.commit()
            descriptor = os.open(
                self.directory / MARKER, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
            )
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
            return self.read()
        except OSError, sqlite3.Error, BoardSettingsError:
            raise SharedSettingsError("board_provisioning_unavailable") from None

    def _registered_uri(self):
        self._parents()
        _plain(self.directory, directory=True)
        _plain(self.path)
        _plain(self.directory / MARKER)
        with (self.directory / MARKER).open("rb") as stream:
            if stream.read(3) != b"1\n":
                raise SharedSettingsError("board_provisioning_unavailable")
        if any(
            (self.directory / (FILENAME + suffix)).exists()
            or (self.directory / (FILENAME + suffix)).is_symlink()
            for suffix in ("-wal", "-shm")
        ):
            raise SharedSettingsError("board_provisioning_unavailable")
        return self.path.as_uri() + "?mode=rw"

    @staticmethod
    def _configure(connection, schema):
        if schema not in {"main", "board_registry"}:
            raise SharedSettingsError("board_provisioning_unavailable")
        connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")
        if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() != (
            "delete",
        ) or connection.execute(f"PRAGMA {schema}.synchronous").fetchone() != (3,):
            raise SharedSettingsError("board_provisioning_unavailable")

    def attach(self, connection, settings_path):
        """Join private bindings to the settings owner before its writer lock."""
        uri = self._registered_uri()
        if self.path.stat().st_dev != settings_path.stat().st_dev:
            raise SharedSettingsError("board_provisioning_unavailable")
        connection.execute("ATTACH DATABASE ? AS board_registry", (uri,))
        self._configure(connection, "board_registry")

    def _connect(self):
        connection = sqlite3.connect(self._registered_uri(), uri=True, timeout=1)
        try:
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_BYTES + 1024)
            connection.execute("PRAGMA trusted_schema=OFF")
            self._configure(connection, "main")
            return connection
        except BaseException:
            connection.close()
            raise

    def _validate(self, connection, schema="main"):
        if schema not in {"main", "board_registry"}:
            raise SharedSettingsError("board_provisioning_unavailable")
        if (
            connection.execute(f"PRAGMA {schema}.application_id").fetchone() != (APPLICATION,)
            or connection.execute(f"PRAGMA {schema}.user_version").fetchone() != (1,)
            or connection.execute(f"PRAGMA {schema}.quick_check").fetchall() != [("ok",)]
            or connection.execute(
                f"SELECT sql FROM {schema}.sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
            ).fetchall()
            != [(SCHEMA,)]
        ):
            raise SharedSettingsError("board_provisioning_unavailable")
        rows = connection.execute(f"SELECT singleton,payload FROM {schema}.state").fetchall()
        if len(rows) != 1 or rows[0][0] != 1:
            raise SharedSettingsError("board_provisioning_unavailable")
        current = BoardProvisioning(rows[0][1])
        if current.context != self.context:
            raise SharedSettingsError("board_provisioning_context_changed")
        return current

    def _run(self, operation, *, fence=None):
        _off_loop()
        try:
            with closing(self._connect()) as connection:
                if fence is None:
                    connection.execute("PRAGMA query_only=ON")
                connection.execute("BEGIN" if fence is None else "BEGIN IMMEDIATE")
                try:
                    current = self._validate(connection)
                    replacement, result = operation(current)
                    if replacement is not current:
                        if fence is None:
                            raise SharedSettingsError("board_provisioning_unavailable")
                        connection.execute(
                            "UPDATE state SET payload=? WHERE singleton=1",
                            (replacement.private_bytes(),),
                        )
                        fence.claim()
                        connection.commit()
                    return result
                finally:
                    if connection.in_transaction:
                        connection.rollback()
        except OSError, sqlite3.Error, BoardSettingsError:
            raise SharedSettingsError("board_provisioning_unavailable") from None

    def read(self):
        return self._run(lambda current: (current, current))

    def bind(self, board, native, available, fence):
        def bind(current):
            changed = current.bind(board, native, available)
            return changed, changed

        return self._run(bind, fence=fence)

    def receive(self, operation, owner, board, kind, revision, value, fence):
        return self._run(
            lambda current: current.receive(operation, owner, board, kind, revision, value),
            fence=fence,
        )

    def lookup(self, operation, owner):
        return self._run(lambda current: (current, current.lookup(operation, owner)))
