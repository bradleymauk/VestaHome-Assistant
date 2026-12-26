"""Atomic additive profile/binding registration using SQLite's super-journal."""

import json
import sqlite3
from contextlib import closing

from .domain.board_provisioning import MAX_BYTES
from .domain.board_settings import BoardSettingsError
from .domain.shared_settings import SharedSettings, SharedSettingsError, actor, identity
from .library_database import _off_loop


def register(
    store,
    private,
    expected,
    profile,
    native,
    available,
    zones,
    operation,
    publisher,
    fence,
    *,
    credential=None,
):
    _off_loop()
    identity(operation)
    actor(publisher)
    if store.context != private.context or store.directory.parent != private.directory.parent:
        raise SharedSettingsError("shared_settings_context_changed")
    # Existing owner validation checks regular local paths, registration markers
    # and forbidden WAL/SHM state. ATTACH uses mode=rw so it cannot create a file.
    try:
        with closing(private._connect()):
            if private.path.stat().st_dev != store.path.stat().st_dev:
                raise SharedSettingsError("board_provisioning_unavailable")
        with closing(store._connect()) as connection:
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, max(MAX_BYTES + 1024, 3 * 65536))
            connection.execute(
                "ATTACH DATABASE ? AS board_registry", (private.path.as_uri() + "?mode=rw",)
            )
            connection.execute("PRAGMA board_registry.synchronous=EXTRA")
            if (
                connection.execute("PRAGMA board_registry.journal_mode").fetchone() != ("delete",)
                or connection.execute("PRAGMA board_registry.synchronous").fetchone() != (3,)
                or connection.execute("PRAGMA main.synchronous").fetchone() != (3,)
            ):
                raise SharedSettingsError("board_provisioning_unavailable")
            connection.execute("BEGIN IMMEDIATE")
            try:
                current = store._validate(connection)
                bindings = private._validate(connection, "board_registry")
                if current != expected or current.context != bindings.context:
                    raise SharedSettingsError("stale_shared_settings")
                if connection.execute(
                    "SELECT 1 FROM receipts WHERE operation=?", (operation,)
                ).fetchone():
                    raise SharedSettingsError("shared_settings_operation_mismatch")
                if current.revision >= 257 or profile["board"] in bindings.bindings:
                    raise SharedSettingsError("shared_settings_receipt_limit")
                changed = bindings.bind(profile["board"], native, available)
                if credential is not None:
                    # Initial own-source import only. Existing registration callers
                    # never pass credentials and cannot replace a bound native key.
                    from uuid import UUID, uuid5

                    for kind, value in credential.items():
                        if value is not None:
                            changed, _receipt = changed.receive(
                                str(uuid5(UUID(operation), kind)),
                                publisher,
                                profile["board"],
                                kind,
                                "1",
                                value,
                            )
                value = current.document()
                value["revision"] = str(current.revision + 1)
                value["boards"] = sorted([*value["boards"], profile], key=lambda row: row["board"])
                proposed = SharedSettings(json.dumps(value).encode())
                current.validate_update(proposed, frozenset(changed.bindings), zones)
                connection.execute(
                    "UPDATE settings SET payload=? WHERE singleton=1", (proposed.export(),)
                )
                connection.execute(
                    "INSERT INTO receipts VALUES(?,?,?,?,?)",
                    (operation, publisher, proposed.revision, current.export(), proposed.export()),
                )
                connection.execute(
                    "UPDATE board_registry.state SET payload=? WHERE singleton=1",
                    (changed.private_bytes(),),
                )
                fence.claim()
                connection.commit()
                return proposed
            finally:
                if connection.in_transaction:
                    connection.rollback()
    except OSError, sqlite3.Error, BoardSettingsError:
        raise SharedSettingsError("shared_settings_unavailable") from None
