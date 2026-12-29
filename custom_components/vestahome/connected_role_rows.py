"""Private SQLite persistence for connected Library roles and originals."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager

from .computer_policy import MAX_POLICY_BYTES
from .gateway_approval_store import _plain
from .gateway_approvals import ApprovalError
from .library_database import _off_loop

APPLICATION_ID = 0x5648524C
ROLE_DATABASE = "roles.sqlite3"
SCHEMA_VERSION = 1
MAX_DATABASE_BYTES = 8 * 1024 * 1024
SCHEMA = {
    "role_state": "CREATE TABLE role_state(singleton INTEGER PRIMARY KEY CHECK(singleton=1),revision INTEGER NOT NULL CHECK(revision>=0),auto_approve INTEGER NOT NULL CHECK(auto_approve IN (0,1)),restore_pending INTEGER NOT NULL CHECK(restore_pending IN (0,1))) STRICT",
    "role_groups": "CREATE TABLE role_groups(id TEXT PRIMARY KEY,role TEXT NOT NULL CHECK(role IN ('User','Owner','Admin'))) STRICT, WITHOUT ROWID",
    "role_computers": "CREATE TABLE role_computers(id TEXT PRIMARY KEY,user TEXT NOT NULL,token TEXT NOT NULL,approved INTEGER NOT NULL CHECK(approved IN (0,1)),group_id TEXT NOT NULL REFERENCES role_groups(id)) STRICT, WITHOUT ROWID",
    "role_client_platforms": "CREATE TABLE role_client_platforms(id TEXT PRIMARY KEY REFERENCES role_computers(id),binding TEXT NOT NULL CHECK(length(binding)=64),platform TEXT NOT NULL CHECK(platform IN ('Windows','macOS'))) STRICT, WITHOUT ROWID",
    "role_aliases": "CREATE TABLE role_aliases(id TEXT PRIMARY KEY REFERENCES role_groups(id),target TEXT NOT NULL REFERENCES role_groups(id) CHECK(target<>id)) STRICT, WITHOUT ROWID",
    "role_originals": "CREATE TABLE role_originals(id TEXT PRIMARY KEY,outcome TEXT NOT NULL) STRICT, WITHOUT ROWID",
    "role_options": "CREATE TABLE role_options(id TEXT PRIMARY KEY,payload TEXT NOT NULL) STRICT, WITHOUT ROWID",
}
_TABLES = (
    ("role_groups", "id,role"),
    ("role_computers", "id,user,token,approved,group_id"),
    ("role_client_platforms", "id,binding,platform"),
    ("role_aliases", "id,target"),
    ("role_originals", "id,outcome"),
    ("role_options", "id,payload"),
)
_OPTIONS = (
    "client_versions",
    "client_labels",
    "customizations",
    "customization_operations",
    "auto_approval",
    "category_permissions",
    "forgotten_computers",
    "schedule_revocations",
)


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _decode(value):
    try:
        result = json.loads(value)
        if value == _encode(result):
            return result
    except ValueError, RecursionError:
        pass
    raise ApprovalError()


def _exists(path, *, directory=False):
    try:
        return _plain(path, directory=directory)
    except FileNotFoundError:
        return None


def _check_path(path, marker, marker_bytes):
    _off_loop()
    for parent in path.parents:
        _exists(parent, directory=True)
    registered = _exists(marker)
    metadata = _exists(path)
    for suffix in ("-journal", "-wal", "-shm"):
        sidecar = _exists(path.with_name(path.name + suffix))
        if sidecar is not None and (
            metadata is None or suffix != "-journal" or sidecar.st_size > MAX_DATABASE_BYTES
        ):
            raise ApprovalError()
    if registered is None and metadata is None:
        return False
    if (
        registered is None
        or metadata is None
        or registered.st_size != len(marker_bytes)
        or marker.read_bytes() != marker_bytes
        or metadata.st_size > MAX_DATABASE_BYTES
    ):
        raise ApprovalError()
    with path.open("rb") as stream:
        header = stream.read(100)
    if (
        len(header) != 100
        or header[:16] != b"SQLite format 3\0"
        or int.from_bytes(header[60:64], "big") != SCHEMA_VERSION
        or int.from_bytes(header[68:72], "big") != APPLICATION_ID
    ):
        raise ApprovalError()
    return True


def _create_file(path, contents=b""):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        stream = os.fdopen(descriptor, "wb")
    except BaseException:
        try:
            os.close(descriptor)
        except OSError:
            pass  # Preserve the original creation failure.
        raise
    with stream as file:
        file.write(contents)
        file.flush()
        os.fsync(file.fileno())


@contextmanager
def open_role_rows(path, marker, marker_bytes, *, write=False, create=False):
    """Admit the owned store, never replacing an existing or damaged candidate."""
    try:
        exists = _check_path(path, marker, marker_bytes)
        if not exists:
            if not create:
                yield None
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            _create_file(path)
        # Read opens can recover a hot rollback journal. The role worker never
        # uses WAL and content backup holds a separate read-only snapshot.
        with closing(
            sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, autocommit=True, timeout=0.25)
        ) as connection:
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_POLICY_BYTES + 4096)
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA foreign_keys=ON")
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise ApprovalError()
            connection.execute("PRAGMA synchronous=EXTRA")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if exists:
                if (
                    connection.execute("PRAGMA application_id").fetchone() != (APPLICATION_ID,)
                    or connection.execute("PRAGMA user_version").fetchone() != (SCHEMA_VERSION,)
                    or dict(connection.execute("SELECT name,sql FROM sqlite_schema")) != SCHEMA
                ):
                    raise ApprovalError()
            else:
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                for statement in SCHEMA.values():
                    connection.execute(statement)
            yield connection
            connection.execute("COMMIT")
        if not exists:
            _create_file(marker, marker_bytes)
            if os.name == "posix":
                descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
    except sqlite3.Error:
        raise ApprovalError() from None


def read_role_rows(connection):
    state = connection.execute(
        "SELECT revision,auto_approve,restore_pending FROM role_state WHERE singleton=1"
    ).fetchone()
    if state is None or any(field not in (0, 1) for field in state[1:]):
        raise ApprovalError()
    groups = tuple(
        tuple(connection.execute(f"SELECT {columns} FROM {table} ORDER BY id LIMIT 257"))
        for table, columns in _TABLES
    )
    if any(len(group) > 256 for group in groups):
        raise ApprovalError()
    return (state, *groups)


def decode_role_rows(rows):
    (revision, auto, restore), groups, computers, platforms, aliases, originals, options = rows
    if any(name not in _OPTIONS for name, _ in options) or any(
        approved not in (0, 1) for _, _, _, approved, _ in computers
    ):
        raise ApprovalError()
    return dict(
        version=2,
        revision=revision,
        auto_approve=bool(auto),
        restore_pending=bool(restore),
        groups=dict(groups),
        computers={
            identity: dict(user=user, token=token, approved=bool(approved), group=group)
            for identity, user, token, approved, group in computers
        },
        aliases=dict(aliases),
        operations={identity: _decode(outcome) for identity, outcome in originals},
        **(
            {
                "client_platforms": {
                    identity: {"binding": binding, "platform": platform}
                    for identity, binding, platform in platforms
                }
            }
            if platforms
            else {}
        ),
        **{name: _decode(payload) for name, payload in options},
    )


def write_role_rows(connection, current, proposed):
    """Write the revision and changed rows in the already admitted transaction."""
    connection.execute(
        "INSERT INTO role_state VALUES(1,?,?,?) ON CONFLICT(singleton) DO UPDATE SET "
        "revision=excluded.revision,auto_approve=excluded.auto_approve,"
        "restore_pending=excluded.restore_pending",
        (proposed["revision"], proposed["auto_approve"], proposed["restore_pending"]),
    )
    updated = (
        proposed["groups"],
        {
            identity: tuple(row[key] for key in ("user", "token", "approved", "group"))
            for identity, row in proposed["computers"].items()
        },
        {
            identity: (entry["binding"], entry["platform"])
            for identity, entry in proposed.get("client_platforms", {}).items()
        },
        proposed["aliases"],
        {key: _encode(value) for key, value in proposed["operations"].items()},
        {key: _encode(proposed[key]) for key in _OPTIONS if key in proposed},
    )
    for (table, _), old, new in zip(
        reversed(_TABLES), reversed(current[1:]), reversed(updated), strict=True
    ):
        if table != "role_groups":
            connection.executemany(
                f"DELETE FROM {table} WHERE id=?", ((row[0],) for row in old if row[0] not in new)
            )
    for (table, columns), old, new in zip(_TABLES, current[1:], updated, strict=True):
        prior = {row[0]: row[1:] for row in old}
        assignments = ",".join(f"{column}=excluded.{column}" for column in columns.split(",")[1:])
        placeholders = ",".join("?" for _ in columns.split(","))
        connection.executemany(
            f"INSERT INTO {table} VALUES({placeholders}) ON CONFLICT(id) DO UPDATE SET {assignments}",
            (
                (identity, *values)
                for identity, value in new.items()
                if (values := value if isinstance(value, tuple) else (value,))
                != prior.get(identity)
            ),
        )
    connection.executemany(
        "DELETE FROM role_groups WHERE id=?",
        ((row[0],) for row in current[1] if row[0] not in proposed["groups"]),
    )
