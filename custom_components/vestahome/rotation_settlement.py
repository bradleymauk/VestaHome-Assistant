"""Settle an exact Rotation claim in History with a read-only Library fence."""

import stat
from dataclasses import dataclass

from .domain.rotation_execution import FirstSlotOutcome, RunError, SlotOutcome
from .library_database import APPLICATION_ID
from .library_records import LibraryRecords
from .publication_scope import SCHEDULE_PUBLICATION_COMMIT
from .rotation_run_records import archive_payloads, check_claim, settle_claim
from .rotation_storage import registered_history, verify_collection

SCHEMA = "publication_rotation"


@dataclass(frozen=True, slots=True)
class SettledOccurrence:
    """The initial slot and its occurrence have already committed together."""

    outcome: FirstSlotOutcome

    def schedule_reason(self, *, manual: bool) -> str:
        return self.outcome.schedule_reason(manual=manual)


def scheduled_result(run, captured):
    """Adopt only this occurrence's initial evidence, never a later successful slot."""
    if str(run.id) != captured["claim"]:
        raise RunError()
    schedule = SCHEDULE_PUBLICATION_COMMIT.get()
    if schedule is not None:
        if schedule.captured != captured:
            raise RunError()
        if schedule.rotation_claim is not None:
            if run.last is None or run.last.outcome is SlotOutcome.CLAIMED:
                raise RunError()
            check_claim(run, schedule.rotation_claim, run.last.outcome)
            return SettledOccurrence(run.first_outcome)
    return run.first_outcome


@dataclass(frozen=True, slots=True, repr=False)
class RotationPublicationCommit:
    repository: object
    history: object
    collection: str
    run: object
    virtual: bool
    activity: object = None
    schedule: object = None
    outcome: SlotOutcome = SlotOutcome.PUBLISHED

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
        connection.execute(f"ATTACH DATABASE ? AS {SCHEMA}", (path.as_uri() + "?mode=ro",))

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
        history_identity = connection.execute(
            "SELECT store_id FROM main.state WHERE singleton=1"
        ).fetchone()
        if not verify_collection(connection, "main", self.collection) or history_identity != (
            registered_history(connection, schema=SCHEMA),
        ):
            raise RunError()
        records = LibraryRecords(connection, metadata[1])
        records.rotation_schema = "main"
        records.source_retirement_schema = SCHEMA
        run, written = settle_claim(
            records,
            self.run.id,
            self.run.last.slot,
            self.outcome,
            claim=self.run,
        )
        if written:
            archive_payloads(records)
        return run, written

    def finish_physical(self):
        from .history_publication import settle_publication

        self.history.prepare_capture()
        return settle_publication(self.history.repository, rotation=self, refresh_scope=())


def capture(service, run, native, *, virtual, note=False, outcome=SlotOutcome.PUBLISHED):
    """Bind trusted service owners and the admitted target to one claim."""
    from .history_installation import HistoryInstallation
    from .publication_activity import capture as activity

    schedule = SCHEDULE_PUBLICATION_COMMIT.get() if run.last.slot == 0 else None
    history = (
        service._configured_rotation_history()
        if schedule is not None
        else getattr(service, "_history", None)
    )
    if not isinstance(history, HistoryInstallation):
        return None
    collection = service._startup_collection
    if collection is None:
        raise RunError()
    if schedule is not None:
        if (
            schedule.captured["claim"] != str(run.id)
            or schedule.store is not service._schedules
            or schedule.rotation_service is not service
            or schedule.rotation_claim not in (None, run)
        ):
            raise RunError()
        schedule.rotation_claim = run
    return RotationPublicationCommit(
        service._repository,
        history,
        collection,
        run,
        virtual,
        activity(service, native, note=note, source="rotation")
        if outcome == SlotOutcome.PUBLISHED
        else None,
        schedule,
        outcome,
    )
