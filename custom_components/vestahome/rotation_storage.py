"""Join execution evidence to Library source decisions on the owning worker."""

import stat

from .domain.history import HistoryError
from .library_database import LibraryStorageError

HISTORY_ALIAS = "rotation_history"


def attach_history(connection, history, library_path, *, required, write):
    """Attach the registered execution store before beginning a Library transaction."""
    path = history._store._path
    try:
        if path.parent != library_path.parent or path == library_path:
            raise HistoryError("invalid_history_registration")
        if not history._admit_existing():
            if registered_history(connection) is not None:
                raise HistoryError("history_store_changed")
            if not required or not write:
                return False
            history.prepare_capture()
        marker_id = history._read_registration()
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_dev != library_path.stat().st_dev:
            raise HistoryError("invalid_history_registration")
        mode = "rw" if write else "ro"
        connection.execute(
            f"ATTACH DATABASE ? AS {HISTORY_ALIAS}", (path.as_uri() + "?mode=" + mode,)
        )
        if connection.execute(f"PRAGMA {HISTORY_ALIAS}.journal_mode").fetchone() != ("delete",):
            raise HistoryError("invalid_history_store")
        if write:
            if connection.execute("PRAGMA main.journal_mode").fetchone() != ("delete",):
                raise HistoryError("invalid_history_store")
            connection.execute(f"PRAGMA {HISTORY_ALIAS}.synchronous=EXTRA")
            if connection.execute(f"PRAGMA {HISTORY_ALIAS}.synchronous").fetchone() != (3,):
                raise HistoryError("invalid_history_store")
        return marker_id
    except HistoryError, OSError:
        raise LibraryStorageError("rotation_history_unavailable") from None


def admit_history(connection, history, marker_id, collection, *, register):
    try:
        state = history.repository._state(connection, schema=HISTORY_ALIAS)
        if state.store_id != marker_id or state.store_id != history.repository._store_id:
            raise HistoryError("history_store_changed")
        catalog_binding = registered_history(connection)
        history_bound = verify_collection(connection, HISTORY_ALIAS, collection)
        if catalog_binding != (state.store_id if history_bound else None):
            raise HistoryError("history_store_changed")
        if catalog_binding is None and register:
            connection.execute(
                "INSERT INTO main.rotation_history_registration VALUES(1,?)", (state.store_id,)
            )
            connection.execute(
                f"INSERT INTO {HISTORY_ALIAS}.rotation_execution_registration VALUES(1,?)",  # noqa: S608 -- internal alias
                (collection,),
            )
            connection.execute(
                f"UPDATE {HISTORY_ALIAS}.rotation_delivery_feed SET token=? WHERE sequence=0",  # noqa: S608 -- internal alias
                (collection,),
            )
    except HistoryError:
        raise LibraryStorageError("rotation_history_unavailable") from None


def registered_history(connection, *, schema="main"):
    row = connection.execute(
        f"SELECT store_id FROM {schema}.rotation_history_registration WHERE singleton=1"  # noqa: S608 -- internal alias
    ).fetchone()
    return row[0] if row is not None else None


def verify_collection(connection, schema, collection):
    row = connection.execute(
        f"SELECT collection_id FROM {schema}.rotation_execution_registration WHERE singleton=1"  # noqa: S608 -- internal alias
    ).fetchone()
    if row is not None and row != (collection,):
        raise HistoryError("history_store_changed")
    return row is not None
