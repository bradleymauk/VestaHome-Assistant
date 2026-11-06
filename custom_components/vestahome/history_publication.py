"""One rollback-journal commit for virtual Current and operational History.

No HA host, default path, schema migration, physical send or automatic retry.
The caller's serialized worker owns both repositories for the operation.
"""

import stat
from datetime import datetime

from . import library_playground
from .connected_library_authority import AccessContext
from .connected_library_repository import ConnectedLibraryRepository
from .domain.history import HistoryError, HistoryRecord
from .history_repository import HistoryRepository, _off_loop
from .library_catalog_repository import CatalogRepository
from .library_catalog_schema import CATALOG_SCHEMA_VERSION
from .library_database import APPLICATION_ID as LIBRARY_APPLICATION_ID
from .library_database import SCHEMA_VERSION as LIBRARY_SCHEMA_VERSION
from .library_records import LibraryRecords
from .library_repository import SqliteLibrary
from .publication_author import ASSISTANT_ACTOR


def publish_playground(
    history, library, record, current_revision, history_revision, *, access=None, before_commit=None
):
    """Commit both stores or neither; exact retained retry never republishes."""
    _off_loop()
    if (
        type(record) is not HistoryRecord
        or type(history) is not HistoryRepository
        or record.summary.source != "playground"
        or type(current_revision) is not int
        or not 0 <= current_revision < 2**63 - 1
        or type(history_revision) is not int
        or not 0 <= history_revision < 2**63 - 1
        or type(library) not in (SqliteLibrary, CatalogRepository, ConnectedLibraryRepository)
    ):
        raise HistoryError("invalid_history_publication")
    connected = type(library) is ConnectedLibraryRepository
    if connected:
        if (
            type(access) is not AccessContext
            or not access.actor.controller
            or access.actor.user != ASSISTANT_ACTOR
            or access.actor.token != ASSISTANT_ACTOR
            or access.authority.store.path != library.database._path.with_name("roles.json")
        ):
            raise HistoryError("invalid_history_publication")
        access.check()
    elif access is not None:
        raise HistoryError("invalid_history_publication")
    path = library.database._path
    if path.parent != history._path.parent or path == history._path:
        raise HistoryError("invalid_history_publication")
    try:
        if not stat.S_ISREG(path.lstat().st_mode) or not stat.S_ISREG(
            history._path.lstat().st_mode
        ):
            raise HistoryError("invalid_history_publication")
    except OSError:
        raise HistoryError("history_unavailable") from None
    # Full Library semantic admission precedes attachment. The same transaction
    # then rechecks collection identity and schema before touching Current.
    metadata = library.validate_startup()
    version = (
        library.schema_version
        if connected
        else (
            CATALOG_SCHEMA_VERSION if type(library) is CatalogRepository else LIBRARY_SCHEMA_VERSION
        )
    )

    def attach(connection):
        connection.execute(
            "ATTACH DATABASE ? AS publication_library", (path.as_uri() + "?mode=rw",)
        )
        for schema in ("main", "publication_library"):
            if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
                raise HistoryError("unsafe_publication_journal")
            connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")
            if connection.execute(f"PRAGMA {schema}.synchronous").fetchone() != (3,):
                raise HistoryError("unsafe_publication_journal")

    def commit(connection, state):
        if (
            connection.execute("PRAGMA publication_library.application_id").fetchone()
            != (LIBRARY_APPLICATION_ID,)
            or connection.execute("PRAGMA publication_library.user_version").fetchone()
            != (version,)
            or connection.execute(
                "SELECT collection_id,generation FROM publication_library.collection WHERE singleton=1"
            ).fetchone()
            != (metadata.collection_id, metadata.generation)
        ):
            raise HistoryError("history_library_changed")
        # History admits only state/entries and v2 deletion receipts. Consequently
        # the existing Current owner's unqualified playground SQL resolves only
        # to the admitted attachment; no parallel Current format is introduced.
        records = LibraryRecords(connection, metadata.generation)
        current = library_playground.read(records)
        existing = connection.execute(
            "SELECT sequence FROM main.entries WHERE id=?", (record.summary.identity,)
        ).fetchone()
        history._append_record(connection, state, record, history_revision)
        if existing is not None:
            if (
                current.revision != current_revision + 1
                or current.message != record.message
                or current.published_utc != record.summary.published_utc
            ):
                raise HistoryError("stale_history_publication")
            return current
        return library_playground.publish(
            records,
            record.message,
            current_revision,
            lambda: datetime.fromisoformat(record.summary.published_utc),
        )

    def authorize_commit():
        if connected:
            access.check()
        if before_commit is not None:
            before_commit()

    result = history._run(
        commit,
        write=True,
        prepare=attach,
        before_commit=authorize_commit if connected or before_commit is not None else None,
    )
    if connected:
        access.check()
    return result
