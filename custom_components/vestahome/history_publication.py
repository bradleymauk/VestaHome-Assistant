"""One rollback-journal commit for acknowledged publication settlement.

No HA host, default path, schema migration, physical send or automatic retry.
The caller's serialized worker owns both repositories for the operation.
"""

import stat
from datetime import UTC, datetime

from .connected_library_authority import AccessContext
from .connected_library_repository import is_connected_repository
from .connected_library_schema import OPERATION_PRODUCT_VERSION
from .connected_role_rows import ROLE_DATABASE
from .domain.history import HistoryError, HistoryRecord
from .domain.library import LibraryError
from .domain.message import LogicalMessage
from .history_repository import HistoryRepository, _off_loop
from .library_database import APPLICATION_ID as LIBRARY_APPLICATION_ID
from .publication_author import ASSISTANT_ACTOR
from .publication_originals import VirtualOriginal, settle_permit
from .virtual_board_current import publish_flagship, read_flagship


def settle_publication(
    history,
    write_current=None,
    *,
    captures=(),
    expected_history_revision=None,
    prepare=None,
    verify_current=None,
    before_commit=None,
    refresh_scope="history",
    original=None,
    attribution=None,
    schedule=None,
    activity=(),
    rotation=None,
    replacement=None,
):
    """Own Current, History, attribution, Activity and original settlement."""
    from .publication_activity import append as enqueue_activity

    if replacement is not None and (rotation is not None or write_current is None or not captures):
        raise HistoryError("invalid_history_publication")
    if rotation is not None:
        if schedule is not None and schedule is not rotation.schedule:
            raise HistoryError("stale_history_publication")
        schedule = rotation.schedule
    events = dict(activity)
    activity_queued = False
    schedule_settled = False
    misses = ()
    replaced = None

    def attach(connection):
        if prepare is not None:
            prepare(connection)
        if schedule is not None:
            schedule.admit(connection, history._path)
        if rotation is not None:
            rotation.attach(connection, history._path)

    def commit(connection, state):
        nonlocal activity_queued, schedule_settled, misses, replaced
        current = write_current(connection, state) if write_current is not None else None
        if replacement is not None:
            replaced = replacement.settle(connection)
        # With no captured History, only a changed virtual Current row affects
        # the History digest. Note preferences have their own integrity check.
        if not captures and current is not None:
            history._advance(connection, state, state.revision)
        for record in captures:
            expected = (
                state.revision if expected_history_revision is None else expected_history_revision
            )
            updated = history._append_record(connection, state, record, expected)
            if updated.revision != state.revision and (
                event := events.get(record.summary.identity)
            ):
                enqueue_activity(connection, event)
                activity_queued = True
            state = updated
        if verify_current is not None:
            verify_current(current)
        if isinstance(original, VirtualOriginal):
            if write_current is None or not captures:
                raise HistoryError("invalid_history_publication")
            original.insert(connection)
        elif original is not None:
            settle_permit(connection, *original)
        result = state if write_current is None else current
        settle_schedule = schedule is not None
        if rotation is not None:
            run, changed = rotation.settle(connection)
            if not changed and write_current is not None:
                # An already-settled slot cannot advance virtual Current again.
                raise HistoryError("stale_history_publication")
            settle_schedule = settle_schedule and changed
            if changed and rotation.activity is not None:
                enqueue_activity(connection, rotation.activity)
                activity_queued = True
            if write_current is None:
                result = run
        if settle_schedule:
            misses = schedule.settle(connection, rotation=run if rotation is not None else None)
            schedule_settled = True
        return result

    def refresh():
        # The repository calls this after COMMIT, before a lost worker reply
        # can prevent the target gate from retiring the predecessor's clock.
        if replacement is not None:
            replacement.committed = replaced
        if misses and schedule.on_missed is not None:
            schedule.on_missed(misses)
        scope = refresh_scope() if callable(refresh_scope) else refresh_scope
        if not activity_queued and not schedule_settled:
            return scope
        scopes = (scope,) if isinstance(scope, str) else scope
        if schedule_settled and "schedules" not in scopes:
            scopes = (*scopes, "schedules")
        return (*scopes, "publication_activity") if activity_queued else scopes

    def authorize_commit():
        if before_commit is not None:
            before_commit()
        if schedule_settled:
            schedule.authorize_commit()

    return history._run(
        commit,
        write=True,
        prepare=attach,
        before_commit=authorize_commit,
        refresh_scope=refresh,
        publication_captures=captures,
        publication_attribution=attribution,
    )


def publish_current(installation, message, revision, now, *, before_commit, rotation=None):
    """Settle a slot to shared Current without duplicating its Rotation History."""
    _off_loop()
    if (
        not isinstance(message, LogicalMessage)
        or type(revision) is not int
        or not 0 <= revision < 2**63 - 1
    ):
        raise LibraryError("invalid_operation")
    installation.prepare_capture()
    history = installation.repository

    def write_current(connection, state):
        timestamp = now()
        if not isinstance(timestamp, datetime) or timestamp.utcoffset() is None:
            raise LibraryError("invalid_clock")
        published = timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return publish_flagship(
            connection, read_flagship(connection, state), message, revision, published
        )

    return settle_publication(
        history, write_current, before_commit=before_commit, refresh_scope=(), rotation=rotation
    )


def publish_playground(
    history,
    library,
    record,
    current_revision,
    history_revision,
    *,
    access=None,
    before_commit=None,
    original=None,
    attribution=None,
    schedule=None,
    activity=(),
    replacement=None,
):
    """Commit both stores or neither; exact retained retry never republishes."""
    _off_loop()
    if (
        type(record) is not HistoryRecord
        or type(history) is not HistoryRepository
        or record.summary.source != "playground"
        or replacement is not None
        and replacement.target != record.summary.target_id
        or not isinstance(record.message, LogicalMessage)
        or type(current_revision) is not int
        or not 0 <= current_revision < 2**63 - 1
        or type(history_revision) is not int
        or not 0 <= history_revision < 2**63 - 1
        or not is_connected_repository(library)
        or type(access) is not AccessContext
        or not access.actor.controller
        or access.actor.user != ASSISTANT_ACTOR
        or access.actor.token != ASSISTANT_ACTOR
        or access.authority.store.path != library.database._path.with_name(ROLE_DATABASE)
    ):
        raise HistoryError("invalid_history_publication")
    access.check()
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
    # A matching generation cannot certify semantic integrity. Check the bound
    # catalog without re-running startup or temporarily revoking other readers.
    metadata = library.validate_publication()

    def attach(connection):
        # Current belongs to History in fresh installations. Keep only the
        # Library read lock needed to fence the independently admitted catalog.
        connection.execute(
            "ATTACH DATABASE ? AS publication_library", (path.as_uri() + "?mode=ro",)
        )
        for schema in ("main", "publication_library"):
            if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
                raise HistoryError("unsafe_publication_journal")
            if schema == "publication_library":
                continue
            connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")
            if connection.execute(f"PRAGMA {schema}.synchronous").fetchone() != (3,):
                raise HistoryError("unsafe_publication_journal")

    def write_current(connection, state):
        if (
            connection.execute("PRAGMA publication_library.application_id").fetchone()
            != (LIBRARY_APPLICATION_ID,)
            or connection.execute("PRAGMA publication_library.user_version").fetchone()
            != (OPERATION_PRODUCT_VERSION,)
            or connection.execute(
                "SELECT collection_id,generation FROM publication_library.collection WHERE singleton=1"
            ).fetchone()
            != (metadata.collection_id, metadata.generation)
        ):
            raise HistoryError("history_library_changed")
        current = read_flagship(connection, state)
        existing = connection.execute(
            "SELECT sequence FROM main.entries WHERE id=?", (record.summary.identity,)
        ).fetchone()
        if existing is None:
            # The History digest must include the new Current row on advancement.
            current = publish_flagship(
                connection, current, record.message, current_revision, record.summary.published_utc
            )
        elif replacement is not None:
            raise HistoryError("stale_history_publication")
        return current

    def verify_current(current):
        if (
            current.revision != current_revision + 1
            or current.message != record.message
            or current.published_utc != record.summary.published_utc
        ):
            raise HistoryError("stale_history_publication")

    def authorize_commit():
        access.check()
        if before_commit is not None:
            before_commit()

    result = settle_publication(
        history,
        write_current,
        captures=(record,),
        expected_history_revision=history_revision,
        prepare=attach,
        verify_current=verify_current,
        before_commit=authorize_commit,
        original=original,
        attribution=attribution,
        schedule=schedule,
        activity=activity,
        replacement=replacement,
    )
    access.check()
    return result
