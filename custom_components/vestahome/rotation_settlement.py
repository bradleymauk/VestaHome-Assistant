"""Attach the admitted Library's exact Rotation claim to History settlement."""

import stat
from dataclasses import dataclass
from pathlib import Path

from .domain.rotation_execution import RunError, SlotOutcome
from .library_database import APPLICATION_ID
from .library_records import LibraryRecords
from .rotation_run_records import archive_payloads, settle_claim

SCHEMA = "publication_rotation"


@dataclass(frozen=True, slots=True, repr=False)
class RotationPublicationCommit:
    repository: object
    history: object
    collection: str
    run: object
    virtual: bool
    activity: object = None
    schedule: object = None

    def library(self):
        from .connected_library_repository import is_connected_repository
        from .library_installation import InstallationRepository

        owner = self.repository
        if isinstance(owner, InstallationRepository):
            owner = owner.repository
        if not is_connected_repository(owner):
            raise RunError()
        return owner

    def attach(self, connection, history_path):
        repository = self.library()
        path = repository.database._path
        if (
            not repository._admitted
            or path.parent != history_path.parent
            or path == history_path
            or not stat.S_ISREG(path.lstat().st_mode)
            or path.stat().st_dev != history_path.stat().st_dev
        ):
            raise RunError()
        connection.execute(f"ATTACH DATABASE ? AS {SCHEMA}", (path.as_uri() + "?mode=rw",))
        for schema in ("main", SCHEMA):
            if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
                raise RunError()
            connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")
            if connection.execute(f"PRAGMA {schema}.synchronous").fetchone() != (3,):
                raise RunError()
        if self.schedule is not None:
            from .schedule_store import NOTE_LEDGER_SCHEMA

            attached = next(
                (
                    path
                    for _, schema, path in connection.execute("PRAGMA database_list")
                    if schema == NOTE_LEDGER_SCHEMA
                ),
                None,
            )
            if attached is None:
                self.schedule.attach(connection, history_path)
            elif Path(attached) != self.schedule.store.path:
                raise RunError()

    def settle(self, connection):
        if connection.execute(f"PRAGMA {SCHEMA}.application_id").fetchone() != (
            APPLICATION_ID,
        ) or connection.execute(f"PRAGMA {SCHEMA}.user_version").fetchone() != (
            self.library().schema_version,
        ):
            raise RunError()
        metadata = connection.execute(
            f"SELECT collection_id,generation FROM {SCHEMA}.collection WHERE singleton=1"  # noqa: S608 -- fixed schema
        ).fetchone()
        if (
            metadata is None
            or metadata[0] != self.collection
            or type(metadata[1]) is not int
            or metadata[1] < 0
        ):
            raise RunError()
        records = LibraryRecords(connection, metadata[1])
        run, written = settle_claim(
            records,
            self.run.id,
            self.run.last.slot,
            SlotOutcome.PUBLISHED,
            claim=self.run,
            schema=SCHEMA,
        )
        if written:
            archive_payloads(records, schema=SCHEMA)
            if self.schedule is not None:
                self.schedule.settle(connection)
        return run, written

    def finish_physical(self):
        from .history_publication import settle_publication

        self.history.prepare_capture()
        return settle_publication(self.history.repository, rotation=self, refresh_scope=())


def capture(service, run, native, *, virtual, note=False):
    """Bind trusted service owners and the admitted target to one claim."""
    from .history_installation import HistoryInstallation
    from .publication_activity import capture as activity
    from .publication_scope import SCHEDULE_PUBLICATION_COMMIT

    history = getattr(service, "_history", None)
    if not isinstance(history, HistoryInstallation):
        return None
    collection = service._startup_collection
    if collection is None:
        raise RunError()
    schedule = SCHEDULE_PUBLICATION_COMMIT.get() if run.last.slot == 0 else None
    if schedule is not None and (
        schedule.captured["claim"] != str(run.id) or schedule.store is not service._schedules
    ):
        raise RunError()
    return RotationPublicationCommit(
        service._repository,
        history,
        collection,
        run,
        virtual,
        activity(service, native, note=note, source="rotation"),
        schedule,
    )
