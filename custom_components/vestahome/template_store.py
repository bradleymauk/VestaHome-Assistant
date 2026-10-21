"""Separate metadata-only starter lifecycle store, on the retained Library worker.

No automatic initialization, migration, parameter persistence or board content.
Every mutation binds the store/generation and retains its original receipt.
"""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID, uuid4

from .domain.template_presets import PRESETS, PresetError, preset
from .library_database import _off_loop

APPLICATION_ID = 0x56485450
LIMIT = 2**63 - 1
SCHEMA = (
    "CREATE TABLE metadata (store_id TEXT NOT NULL, generation INTEGER NOT NULL)",
    "CREATE TABLE states (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, "
    "hidden INTEGER NOT NULL, purged INTEGER NOT NULL)",
    "CREATE TABLE receipts (request_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, "
    "generation INTEGER NOT NULL)",
)


def identity(value):
    try:
        if type(value) is str and str(UUID(value)) == value and UUID(value).int:
            return value
    except ValueError:
        pass
    raise PresetError("invalid_template_request")


def mutation_fingerprint(command, store_id, generation, identities):
    """Admit a bounded immutable descriptor without opening a store."""
    identity(store_id)
    if (
        type(generation) is not int
        or not 0 <= generation < LIMIT
        or type(command) is not str
        or command not in ("hide", "restore", "purge")
        or type(identities) is not list
        or not 1 <= len(identities) <= len(PRESETS)
        or any(type(key) is not str for key in identities)
        or len(set(identities)) != len(identities)
    ):
        raise PresetError("invalid_template_request")
    for key in identities:
        preset(key)
    return hashlib.sha256(
        json.dumps([command, store_id, generation, identities], separators=(",", ":")).encode()
    ).hexdigest()


def _schema(value):
    # Internal constant aliases only; never interpolate a caller's SQL identifier.
    if value not in ("main", "recovery_templates"):
        raise PresetError("invalid_template_request")
    return value


class TemplateStore:
    """Explicit-path metadata owner; no HA imports or production path discovery."""

    def __init__(self, path):
        self.path = Path(path)
        if not self.path.is_absolute():
            raise PresetError("templates_unavailable")

    def _guard_header(self):
        with self.path.open("rb") as source:
            header = source.read(100)
        if (
            len(header) != 100
            or header[:16] != b"SQLite format 3\x00"
            or int.from_bytes(header[68:72], "big") != APPLICATION_ID
            or int.from_bytes(header[60:64], "big") != 1
        ):
            self._invalid()

    def _connection(self, *, write=False, initializing=False):
        if self.path.is_symlink() or self.path.parent.is_symlink():
            raise PresetError("templates_unavailable")
        if write and not initializing:
            self._guard_header()
        connection = sqlite3.connect(
            self.path.as_uri() + ("?mode=rw" if write else "?mode=ro"), uri=True, timeout=1
        )
        try:
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA synchronous=FULL")
            if not write:
                connection.execute("PRAGMA query_only=ON")
            return connection
        except BaseException:
            connection.close()
            raise

    def _validate(self, connection, *, schema="main"):
        schema = _schema(schema)

        def require(condition):
            if not condition:
                self._invalid()

        require(self.path.stat().st_size <= 2 * 1024 * 1024)
        require(
            connection.execute(f"PRAGMA {schema}.application_id").fetchone() == (APPLICATION_ID,)
        )
        require(connection.execute(f"PRAGMA {schema}.user_version").fetchone() == (1,))
        require(connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() == ("delete",))
        require(connection.execute(f"PRAGMA {schema}.quick_check").fetchall() == [("ok",)])
        actual = {
            row[0]
            for row in connection.execute(
                f"SELECT sql FROM {schema}.sqlite_schema "
                "WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'"
            )
        }
        require(actual == set(SCHEMA))
        rows = connection.execute(f"SELECT store_id,generation FROM {schema}.metadata").fetchall()
        require(len(rows) == 1)
        store_id, generation = rows[0]
        identity(store_id)
        require(type(generation) is int and 0 <= generation <= LIMIT)
        states = connection.execute(
            f"SELECT id,revision,hidden,purged FROM {schema}.states"
        ).fetchall()
        require(
            len(states) == len(PRESETS) and {row[0] for row in states} == {p.id for p in PRESETS}
        )
        for _, revision, hidden, purged in states:
            require(type(revision) is int and 1 <= revision <= min(LIMIT, generation + 1))
            require(hidden in (0, 1) and purged in (0, 1) and (not purged or hidden))
        receipts = connection.execute(f"SELECT * FROM {schema}.receipts").fetchall()
        require(len(receipts) <= 256)
        for request_id, fingerprint, committed in receipts:
            identity(request_id)
            require(type(fingerprint) is str and len(fingerprint) == 64)
            require(all(char in "0123456789abcdef" for char in fingerprint))
            require(type(committed) is int and 1 <= committed <= generation)
        return store_id, generation, states

    @staticmethod
    def _invalid():
        raise PresetError("templates_unavailable")

    def initialize(self):
        """Reserve a missing file only after an explicit Initialize action."""
        _off_loop()
        try:
            if self.path.exists():
                return self.snapshot()
            if self.path.is_symlink() or self.path.parent.is_symlink():
                self._invalid()
            with self.path.open("xb"):
                pass
            with closing(self._connection(write=True, initializing=True)) as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute("PRAGMA user_version=1")
                for statement in SCHEMA:
                    connection.execute(statement)
                connection.execute("INSERT INTO metadata VALUES (?,0)", (str(uuid4()),))
                connection.executemany(
                    "INSERT INTO states VALUES (?,1,0,0)", ((p.id,) for p in PRESETS)
                )
                self._before_commit(connection)
                connection.commit()
            return self.snapshot()
        except FileExistsError:
            return self.snapshot()
        except OSError, sqlite3.Error:
            raise PresetError("templates_unavailable") from None

    def snapshot(self):
        _off_loop()
        return self._snapshot()

    def _snapshot(self, *, recover=False):
        try:
            if not self.path.exists() and not self.path.is_symlink():
                return {"state": "uninitialized"}
            with closing(self._connection(write=recover)) as connection:
                if recover:
                    # Only a guarded owned header permits SQLite's native hot-
                    # journal recovery. Semantic admission stays read-only.
                    connection.execute("SELECT 1 FROM metadata LIMIT 1")
                    connection.execute("PRAGMA query_only=ON")
                connection.execute("BEGIN")
                store_id, generation, states = self._validate(connection)
                return {
                    "state": "ready",
                    "store_id": store_id,
                    "generation": str(generation),
                    "entries": [
                        {
                            "id": key,
                            "revision": str(revision),
                            "hidden": bool(hidden),
                            "purged": bool(purged),
                        }
                        for key, revision, hidden, purged in states
                    ],
                }
        except sqlite3.Error as error:
            if (
                not recover
                and getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
            ):
                return self._snapshot(recover=True)
            raise PresetError("templates_unavailable") from None
        except OSError:
            raise PresetError("templates_unavailable") from None

    def mutate(self, command, request_id, store_id, generation, identities):
        _off_loop()
        identity(request_id)
        fingerprint = mutation_fingerprint(command, store_id, generation, identities)
        try:
            with closing(self._connection(write=True)) as connection:
                connection.execute("BEGIN IMMEDIATE")
                current_id, current, states = self._validate(connection)
                if current_id != store_id:
                    raise PresetError("template_store_changed")
                receipt = connection.execute(
                    "SELECT fingerprint,generation FROM receipts WHERE request_id=?", (request_id,)
                ).fetchone()
                if receipt:
                    if receipt[0] != fingerprint:
                        raise PresetError("template_operation_reused")
                    return {"store_id": store_id, "generation": str(receipt[1])}
                self._apply(connection, command, generation, identities, current, states)
                connection.execute(
                    "INSERT INTO receipts VALUES (?,?,?)", (request_id, fingerprint, generation + 1)
                )
                connection.execute(
                    "DELETE FROM receipts WHERE request_id IN "
                    "(SELECT request_id FROM receipts ORDER BY generation DESC "
                    "LIMIT -1 OFFSET 256)"
                )
                self._before_commit(connection)
                connection.commit()
                self._after_commit()
                return {"store_id": store_id, "generation": str(generation + 1)}
        except OSError, sqlite3.Error:
            raise PresetError("templates_unavailable") from None

    @staticmethod
    def _apply(connection, command, generation, identities, current, states, *, schema="main"):
        """Stage admitted lifecycle changes; the caller owns validation and COMMIT."""
        schema = _schema(schema)
        if current != generation:
            raise PresetError("stale_templates")
        selected = [row for row in states if row[0] in identities]
        for _, revision, hidden, purged in selected:
            if revision == LIMIT or purged or bool(hidden) != (command != "hide"):
                raise PresetError("stale_templates")
        connection.executemany(
            f"UPDATE {schema}.states SET revision=revision+1,hidden=?,purged=? WHERE id=?",
            ((int(command != "restore"), int(command == "purge"), key) for key in identities),
        )
        connection.execute(f"UPDATE {schema}.metadata SET generation=generation+1")

    def _before_commit(self, _connection):
        """Private fault-injection seam; production has no callback."""

    def _after_commit(self):
        """Private lost-reply seam; the retained receipt is already durable."""
