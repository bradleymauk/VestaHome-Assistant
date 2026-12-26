"""Coherent content snapshots and backup verification in private temporary roots."""

import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from test_board_settings import draft as board_settings_draft
from test_history_repository import capture
from test_scheduling import NOW, definition, request

from custom_components.vestahome import content_backup as backup
from custom_components.vestahome.board_provisioning_store import BoardProvisioningStore
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.rotation_execution import RunRecord, RunStatus, SlotOutcome
from custom_components.vestahome.domain.rotations import (
    BoardRotation,
    RotationEntry,
    RotationTiming,
)
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_publication import publish_playground
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.native_playground_authority import access
from custom_components.vestahome.rotation_run_records import RotationRuns
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from custom_components.vestahome.template_store import TemplateStore
from tests import owned_merge_backup_fixture as merge
from tests.library_header_fixture import seed_retired_library_header
from tests.test_shared_settings import BOARD, BOARDS, ZONES, Permit, next_state, profile_state

ROOT = Path(__file__).resolve().parents[1]


def current_installation(directory):
    return InstallationRepository(directory / "library.sqlite3")


def archived_templates(directory):
    archive = current_installation(directory)
    archive.validate_existing()
    return TemplateStore(archive.repository, access(archive.repository), lambda: None)


def rotation_execution(owner):
    def transaction(operation, *, write):
        return owner.repository._run(
            lambda connection, _: operation(
                SimpleNamespace(connection=connection, generation=0, rotation_schema="main")
            ),
            write=write,
            original_only=True,
        )

    return RotationRuns(
        transaction, lambda _, run: {entry.board_id for entry in run.definition.entries}
    )


class ContentBackupTests(unittest.TestCase):
    def test_pending_events_require_delivery_validity_before_sealing_and_after_repair(self):
        from custom_components.vestahome.publication_activity import PAGE_SIZE, pending_rows

        self.populate()
        identities = [str(uuid4()) for _ in range(PAGE_SIZE + 2)]
        occurred = "2026-12-01T12:00:00+00:00"
        with closing(sqlite3.connect(self.data / "publication.sqlite3", autocommit=True)) as db:
            db.executemany(
                "INSERT INTO publication_activity VALUES(?,?,'office',0,'manual',?)",
                [(n, key, occurred) for n, key in enumerate(identities, 1)],
            )
            for change in (
                {"sequence": 0},
                {"sequence": -1},
                {"id": "x" * 36},
                {"entry_id": "a\nb"},
                {"occurred_utc": "bad"},
                {"occurred_utc": "2026-12-01T12:00:00+01:00"},
            ):
                field, value = next(iter(change.items()))
                with self.subTest(field=field):
                    db.execute(
                        f"UPDATE publication_activity SET {field}=? WHERE sequence=?",
                        (value, PAGE_SIZE + 1),
                    )
                    with self.assertRaisesRegex(backup.BackupError, "invalid_publication_activity"):
                        self.seal()
                    self.assertFalse(self.destination.exists())
                    db.execute(
                        "UPDATE publication_activity SET sequence=?,id=?,entry_id='office',"
                        "occurred_utc=? WHERE sequence=?",
                        (
                            PAGE_SIZE + 1,
                            identities[PAGE_SIZE],
                            occurred,
                            change.get("sequence", PAGE_SIZE + 1),
                        ),
                    )
        self.seal()
        backup.validate_backup(self.destination)
        with closing(sqlite3.connect(self.destination / "publication.sqlite3")) as db:
            self.assertEqual(
                [row.identity for _, row in pending_rows(db, lambda: None)], identities
            )

    def test_settings_and_originals_travel_in_the_registered_publication_file(self):
        settings = BoardSettingsStore(self.data)
        initial = settings.load()
        saved = settings.save(initial, initial.edit(board_settings_draft(), {"board-a"}))
        exported = self.seal()
        self.assertEqual(exported.board_settings[0], saved)
        self.assertEqual(BoardSettingsStore(self.destination).load(), saved)
        contents = json.loads((self.destination / backup.COMPLETE).read_bytes())
        self.assertEqual(contents["stores"][backup.PUBLICATION_DATABASE], "ready")
        self.assertFalse((self.destination / "board-settings").exists())
        self.assertEqual(backup.validate_backup(self.destination), exported)

    def test_backup_refuses_retired_adoption_files_without_omitting_originals(self):
        for name in ("adoption-receipts.sqlite3", "adoption-receipts.registered"):
            with self.subTest(name=name):
                path = self.data / name
                path.write_bytes(b"retired fixture")
                with self.assertRaisesRegex(backup.BackupError, "content_store_missing"):
                    self.seal()
                self.assertFalse(self.destination.exists())
                self.assertEqual(path.read_bytes(), b"retired fixture")
                path.unlink()

    def test_backup_rejects_a_merge_original_whose_result_has_a_different_identity(self):
        merge.enroll(self.library)
        value = merge.proposal(self.collection)
        outcome = merge.exchange(self.library, value) | {"identity": str(uuid4())}
        path = self.data / backup.LIBRARY_DATABASE
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute(
                "UPDATE owned_merge_operations SET result=? WHERE operation=?",
                (json.dumps(outcome, separators=(",", ":")), value["operation"]),
            )
        before = path.read_bytes()
        with self.assertRaisesRegex(backup.BackupError, "invalid_merge_original"):
            self.seal()
        self.assertFalse(self.destination.exists())
        self.assertEqual(path.read_bytes(), before)

    def test_reopen_recovers_merge_originals_and_never_replays_closed_operations(self):
        merge.enroll(self.library)
        value = merge.proposal(self.collection)
        committed = merge.exchange(self.library, value)
        late = merge.proposal(self.collection)
        closed = merge.exchange(self.library, merge.original_request(late, "merge_resolve"))
        self.assertEqual(closed["reason"], "merge_operation_closed")
        expected = self.seal()
        self.assertEqual(expected, backup.validate_backup(self.destination))
        reopened = current_installation(self.data)
        metadata = reopened.validate_existing()
        self.assertEqual(
            committed, merge.exchange(reopened.repository, merge.original_request(value))
        )
        self.assertEqual(closed, merge.exchange(reopened.repository, merge.original_request(late)))
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            merge.exchange(reopened.repository, late)
        self.assertEqual(metadata, reopened.validate_existing())

    def test_schema_four_cannot_be_backed_up(self):
        retired = self.root / "retired"
        library = retired / "library.sqlite3"
        seed_retired_library_header(self.data / "library.sqlite3", library, 4)
        original = library.read_bytes()
        with self.assertRaisesRegex(backup.BackupError, "unsupported_library_schema"):
            backup.backup(retired, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertEqual(library.read_bytes(), original)

    def test_backup_never_recreates_a_source_removed_during_admission(self):
        original = self.root / "moved-source"
        inventory = backup._presence
        inventories = 0

        def move_after_inventory(directory):
            nonlocal inventories
            files = inventory(directory)
            inventories += 1
            if inventories == 2:
                directory.rename(original)
            return files

        with patch.object(backup, "_presence", side_effect=move_after_inventory):
            with self.assertRaisesRegex(backup.BackupError, "content_backup_unavailable"):
                backup.backup(self.data, self.destination)
        self.assertFalse(self.data.exists())
        self.assertFalse(self.destination.exists())
        self.assertTrue((original / "library.sqlite3").is_file())

    def test_content_bundle_refuses_partial_shared_settings_participant(self):
        (self.data / "shared-settings").mkdir()
        with self.assertRaises(backup.BackupError):
            backup.backup(self.data, self.destination)
        self.assertFalse(self.destination.exists())

    def test_profiles_receipts_and_content_export_together_without_credentials(self):
        before = profile_state(collection=self.library.validate_startup().collection_id)
        settings = SharedSettingsStore(self.data / "shared-settings", before.context)
        settings.initialize(before, BOARDS, ZONES)
        operation = "55555555-5555-4555-8555-555555555555"
        after = next_state(before)
        settings.update(operation, "synthetic-admin", before, after, BOARDS, ZONES, Permit())
        # A neighboring protected facility is never a participant in this bundle.
        (self.data / "credentials.private").write_bytes(b"synthetic-secret-only")
        private = BoardProvisioningStore(self.data / "board-provisioning", before.context)
        private.initialize(Permit())
        private.bind(BOARD, "native-a", frozenset({"native-a"}), Permit())
        private.receive(
            operation,
            "synthetic-admin",
            BOARD,
            "local_api_key",
            "1",
            "synthetic-private-key",
            Permit(),
        )
        expected = self.seal()
        self.assertIsNotNone(expected.settings)
        self.assertFalse((self.destination / "credentials.private").exists())
        self.assertFalse((self.destination / "board-provisioning").exists())
        self.assertEqual(
            json.loads((self.destination / backup.COMPLETE).read_bytes())["version"], 16
        )
        archived = SharedSettingsStore(self.destination / "shared-settings", before.context)
        self.assertEqual(archived.snapshot(), settings.snapshot())
        self.assertEqual(archived.lookup(operation, "synthetic-admin"), after)
        self.assertFalse((self.destination / "board-provisioning").exists())
        self.assertEqual(
            private.read().resolve("native-a", "local_api_key"), "synthetic-private-key"
        )
        self.assertEqual(backup.validate_backup(self.destination), expected)
        # Corrupting even an original receipt invalidates the complete bundle.
        with closing(
            sqlite3.connect(self.destination / "shared-settings/shared-settings.sqlite3")
        ) as db:
            db.execute("UPDATE receipts SET actor='changed'")
            db.commit()
        with self.assertRaises(backup.BackupError):
            backup.validate_backup(self.destination)

    def test_foreign_collection_or_extra_settings_files_refuse_whole_backup(self):
        before = profile_state()
        settings = SharedSettingsStore(self.data / "shared-settings", before.context)
        settings.initialize(before, BOARDS, ZONES)
        with self.assertRaises(backup.BackupError):
            self.seal()
        self.assertFalse(self.destination.exists())
        (settings.directory / "unexpected").write_bytes(b"synthetic")
        with self.assertRaises(backup.BackupError):
            self.seal()
        self.assertFalse(self.destination.exists())

    def setUp(self):
        temporary = TemporaryDirectory(prefix="vestahome-content-backup-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data = self.root / "source"
        installation = current_installation(self.data)
        self.collection = installation.validate_startup().collection_id
        self.library = installation.repository
        self.actor = access(self.library)
        self.history = HistoryInstallation(self.data / "publication.sqlite3")
        self.templates = TemplateStore(self.library, self.actor, self.actor.check)
        self.schedules = ScheduleStore(self.data / "publication.sqlite3", history=self.history)
        self.destination = self.root / "backup"
        self.restored = self.root / "restored"

    def populate(self):
        self.history.initialize()
        self.record = capture(1, source="playground")
        self.current = publish_playground(
            self.history.repository, self.library, self.record, 0, 0, access=self.actor
        )
        args = dict(
            name="Synthetic saved item", category_id=SAVED_CATEGORY_ID, message=self.record.message
        )
        generation = int(self.library.query(self.actor, {"op": "policy"})["generation"])
        self.token, warning = self.library.prepare(
            self.actor.authority,
            self.actor.actor,
            "create",
            args,
            generation,
            self.collection,
            before_commit=self.actor.check,
        )
        self.result = self.library.execute(
            self.actor.authority,
            self.actor.actor,
            self.token,
            "create",
            args,
            generation,
            self.collection,
            confirmed=warning,
            before_commit=self.actor.check,
        )
        template = self.templates.initialize()
        self.template_request = "00000000-0000-0000-0000-000000000321"
        self.templates.mutate(
            "hide", self.template_request, template["store_id"], 0, ["warm-welcome"]
        )
        state = self.schedules.initialize()
        self.schedule_request = request(
            state, id="00000000-0000-0000-0000-000000000322", definition=definition(repeat="daily")
        )
        self.schedules.mutate(self.schedule_request, NOW, "UTC")

    def seal(self):
        return backup.backup(self.data, self.destination)

    def retain_rotation_claims(self):
        state = self.history.initialize()
        with closing(sqlite3.connect(self.data / "library.sqlite3", autocommit=True)) as connection:
            connection.execute(
                "INSERT INTO rotation_history_registration VALUES(1,?)", (state.store_id,)
            )
        self.history.repository._run(
            lambda connection, _: connection.execute(
                "INSERT INTO rotation_execution_registration VALUES(1,?)", (self.collection,)
            ),
            write=True,
            original_only=True,
        )
        store = rotation_execution(self.history)

        def candidate(frame):
            return RunRecord(
                uuid4(),
                uuid4(),
                "synthetic-publisher",
                uuid4(),
                "Backup retention check",
                BoardRotation(
                    tuple(RotationEntry(uuid4(), uuid4(), frame) for _ in range(3)),
                    RotationTiming(5, 25),
                ),
                NOW,
            )

        flagship, note = candidate(LogicalMessage.blank()), candidate(NoteMessage.blank())
        store.admit(flagship, savers={})
        claim = store.claim(flagship.id, 0)
        store.settle(flagship.id, 0, SlotOutcome.PUBLISHED, claim=claim)
        with patch(
            "custom_components.vestahome.rotation_run_records.RETAINED_TERMINAL_PAYLOADS", 0
        ):
            store.end(flagship.id, RunStatus.COMPLETED)
        store.admit(
            note,
            savers={str(note.definition.entries[0].id): ("synthetic-saver", NOW.isoformat())},
        )
        return flagship.id, store.claim(note.id, 0), store

    def test_history_export_preserves_pending_slot_and_archived_rotation_original(self):
        flagship, note, source = self.retain_rotation_claims()
        retired = str(note.definition.entries[0].board_id)
        with closing(sqlite3.connect(self.data / "library.sqlite3", autocommit=True)) as connection:
            connection.execute("UPDATE collection SET generation=1 WHERE singleton=1")
            connection.execute(
                "INSERT INTO rotation_source_retirements(board,generation) VALUES(?,1)",
                (retired,),
            )
        expected = self.seal()
        self.assertIsNotNone(expected.rotation_execution)
        copied = HistoryInstallation(self.destination / "publication.sqlite3")
        copied.validate_startup()
        reopened = rotation_execution(copied)
        self.assertEqual(reopened.original(note.id), note)
        self.assertEqual(reopened.original(note.id).last.outcome, SlotOutcome.CLAIMED)
        with closing(sqlite3.connect(self.destination / "library.sqlite3")) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT generation FROM rotation_source_retirements WHERE board=?", (retired,)
                ).fetchone(),
                (1,),
            )
        original = source.original_evidence(flagship)
        self.assertEqual(reopened.original_evidence(flagship), original)
        self.assertIsNotNone(original[1])
        self.assertEqual(
            copied.repository._run(
                lambda connection, _: connection.execute(
                    "SELECT actor FROM rotation_history_savers WHERE run=?", (str(note.id),)
                ).fetchone(),
                original_only=True,
            ),
            ("synthetic-saver",),
        )
        self.assertEqual(backup.validate_backup(self.destination), expected)

    def test_backup_refuses_rotation_admitted_after_the_library_generation(self):
        _, note, _ = self.retain_rotation_claims()
        with closing(
            sqlite3.connect(self.data / "publication.sqlite3", autocommit=True)
        ) as connection:
            connection.execute(
                "UPDATE rotation_runs SET admitted_generation=1 WHERE id=?", (str(note.id),)
            )
        with self.assertRaisesRegex(backup.BackupError, "content_store_changed"):
            self.seal()
        self.assertFalse(self.destination.exists())

    def test_backup_refuses_copy_that_changes_a_valid_rotation_admission_generation(self):
        _, note, _ = self.retain_rotation_claims()
        with closing(sqlite3.connect(self.data / "library.sqlite3", autocommit=True)) as connection:
            connection.execute("UPDATE collection SET generation=1 WHERE singleton=1")

        def alter(destination, name):
            if name == "publication.sqlite3":
                with closing(sqlite3.connect(destination / name, autocommit=True)) as connection:
                    connection.execute(
                        "UPDATE rotation_runs SET admitted_generation=1 WHERE id=?", (str(note.id),)
                    )

        with patch.object(backup, "_phase", side_effect=alter):
            with self.assertRaisesRegex(backup.BackupError, "content_backup_incomplete"):
                self.seal()
        self.assertFalse((self.destination / backup.COMPLETE).exists())

    def test_backup_refuses_copy_that_changes_an_archived_rotation_original(self):
        flagship, _, _ = self.retain_rotation_claims()

        def alter(destination, name):
            if name == "publication.sqlite3":
                with closing(sqlite3.connect(destination / name, autocommit=True)) as connection:
                    connection.execute(
                        "UPDATE rotation_run_originals SET request_key=zeroblob(32) WHERE id=?",
                        (str(flagship),),
                    )

        with patch.object(backup, "_phase", side_effect=alter):
            with self.assertRaisesRegex(backup.BackupError, "content_backup_incomplete"):
                self.seal()
        self.assertFalse((self.destination / backup.COMPLETE).exists())

    def test_history_rotation_registration_must_match_the_backed_up_library(self):
        self.retain_rotation_claims()
        with closing(
            sqlite3.connect(self.data / "publication.sqlite3", autocommit=True)
        ) as connection:
            connection.execute(
                "UPDATE rotation_execution_registration SET collection_id=?",
                (str(uuid4()),),
            )
        with self.assertRaisesRegex(backup.BackupError, "content_store_changed"):
            self.seal()
        self.assertFalse(self.destination.exists())

    def test_library_rotation_registration_cannot_point_to_a_different_history_store(self):
        self.retain_rotation_claims()
        with closing(sqlite3.connect(self.data / "library.sqlite3", autocommit=True)) as connection:
            connection.execute(
                "UPDATE rotation_history_registration SET store_id=?",
                (str(uuid4()),),
            )
        with self.assertRaisesRegex(backup.BackupError, "content_store_changed"):
            self.seal()
        self.assertFalse(self.destination.exists())

    def test_export_preserves_payloads_current_and_receipts_in_shared_history(self):
        self.populate()
        expected = self.seal()
        self.assertEqual(backup.validate_backup(self.destination), expected)
        archive = current_installation(self.destination)
        archive.validate_existing()
        archived = archive.repository
        actor = access(archived)
        original = archived.reconcile(actor, self.token)
        self.assertEqual(original, self.library.reconcile(self.actor, self.token))
        board = archived.query(actor, {"op": "get", "identity": self.result.references[0][0]})
        self.assertEqual(board["message"], json.loads(self.record.message.to_json()))
        history = HistoryInstallation(self.destination / "publication.sqlite3")
        history.validate_startup()
        self.assertEqual(history.get_playground(), self.current)
        self.assertEqual(history.get(self.record.summary.identity, 1), self.record)
        templates = TemplateStore(archived, actor, actor.check)
        self.assertFalse((self.destination / "templates.sqlite3").exists())
        with closing(archived.database._connect(readonly=True)) as db:
            original = db.execute(
                "SELECT generation FROM template_receipts WHERE request_id=?",
                (self.template_request,),
            ).fetchone()
        self.assertEqual(original, (1,))
        self.assertEqual(templates.snapshot(), self.templates.snapshot())
        schedules = ScheduleStore(self.destination / "publication.sqlite3", history=history)
        self.assertEqual(schedules.snapshot(), self.schedules.snapshot())
        self.assertFalse((self.destination / "schedules.sqlite3").exists())
        self.assertFalse((self.destination / "schedules.registered").exists())
        self.assertEqual(backup.validate_backup(self.destination), expected)

    def test_optional_uninitialized_stores_stay_absent_in_export(self):
        self.seal()
        self.assertEqual(
            archived_templates(self.destination).snapshot(),
            {"state": "uninitialized"},
        )
        self.assertEqual(
            ScheduleStore(self.destination / "publication.sqlite3").snapshot(),
            {"state": "uninitialized"},
        )
        self.assertFalse((self.destination / "publication.sqlite3").exists())

    def test_each_optional_store_combination_is_explicit_and_not_initialized_by_backup(self):
        for mask in range(1, 8):
            data = self.root / f"optional-{mask}"
            installation = current_installation(data)
            installation.validate_startup()
            library = installation.repository
            history = HistoryInstallation(data / "publication.sqlite3")
            owners = (
                history,
                TemplateStore(library, access(library), lambda: None),
                ScheduleStore(data / "publication.sqlite3", history=history),
            )
            for index, owner in enumerate(owners):
                if mask & (1 << index):
                    owner.initialize()
            destination = self.root / f"optional-backup-{mask}"
            snapshot = backup.backup(data, destination)
            self.assertEqual(backup.validate_backup(destination), snapshot)
            manifest = json.loads((destination / backup.COMPLETE).read_bytes())
            self.assertEqual(
                manifest["stores"]["publication.sqlite3"], "ready" if mask & 5 else "uninitialized"
            )
            self.assertNotIn("templates.sqlite3", manifest["stores"])
            self.assertEqual(
                archived_templates(destination).snapshot()["state"],
                "ready" if mask & 2 else "uninitialized",
            )
            self.assertEqual(
                ScheduleStore(destination / "publication.sqlite3").snapshot()["state"],
                "ready" if mask & 4 else "uninitialized",
            )
            self.assertNotIn("schedules.sqlite3", manifest["stores"])

    def test_retired_schedule_files_cause_backup_to_fail_closed(self):
        for name in ("schedules.sqlite3", "schedules.registered"):
            with self.subTest(name=name):
                old = self.data / name
                old.write_bytes(b"synthetic")
                with self.assertRaisesRegex(backup.BackupError, "content_store_missing"):
                    self.seal()
                self.assertFalse(self.destination.exists())
                self.assertEqual(old.read_bytes(), b"synthetic")
                old.unlink()

    def test_manual_claim_and_original_survive_backup_and_same_install_reopen(self):
        self.populate()
        before = self.schedules.snapshot()
        manual = request(
            before,
            "publish_now",
            id=self.schedule_request["id"],
            revision=1,
            override_quiet=False,
            confirm=True,
        )
        self.schedules.claim(self.schedule_request["id"], 1, manual=True, request=manual)
        self.seal()
        archived = ScheduleStore(self.destination / "publication.sqlite3").snapshot()
        store = ScheduleStore(self.data / "publication.sqlite3")
        state = store.snapshot()
        self.assertEqual(archived, state)
        self.assertEqual(state["entries"][0]["state"], "claimed")
        self.assertEqual(state["receipts"][-1]["outcome"], "pending")
        store.finish(state["entries"][0], "interrupted", NOW + timedelta(minutes=2))
        reviewed = store.snapshot()
        self.assertTrue(any(entry["state"] == "uncertain" for entry in reviewed["entries"]))
        self.assertEqual(reviewed["receipts"][-1]["outcome"], "interrupted")
        self.assertEqual(
            ScheduleStore(self.destination / "publication.sqlite3").snapshot(), archived
        )

    def test_registration_replacement_between_copies_invalidates_whole_backup(self):
        self.populate()

        def replace(_directory, name):
            if name == "library.sqlite3":
                self.history._marker.write_bytes(b"00000000-0000-0000-0000-000000000123\n")

        with patch.object(backup, "_phase", side_effect=replace):
            with self.assertRaises(backup.BackupError):
                self.seal()
        self.assertFalse((self.destination / backup.COMPLETE).exists())

    def test_mixed_recovery_and_publication_cannot_commit_between_copies(self):
        self.populate()
        attempts = []

        def attempt(_directory, name):
            if name != "library.sqlite3":
                return
            for path in (
                self.data / n for n in (backup.LIBRARY_DATABASE, backup.PUBLICATION_DATABASE)
            ):
                with closing(sqlite3.connect(path, autocommit=True, timeout=0.01)) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    with self.assertRaises(sqlite3.OperationalError):
                        # Even an empty write transaction cannot commit while
                        # all source read snapshots are simultaneously pinned.
                        connection.execute("CREATE TABLE interference(value)")
                        connection.execute("COMMIT")
                    connection.execute("ROLLBACK")
            attempts.append(name)

        with patch.object(backup, "_phase", side_effect=attempt):
            expected = self.seal()
        self.assertEqual(attempts, ["library.sqlite3"])
        self.assertEqual(backup.validate_backup(self.destination), expected)

    def test_existing_destinations_never_overwritten_and_failed_source_leaves_no_output(self):
        self.populate()
        self.destination.mkdir()
        sentinel = self.destination / "preserved"
        sentinel.write_bytes(b"synthetic")
        with self.assertRaisesRegex(backup.BackupError, "backup_exists"):
            self.seal()
        self.assertEqual(sentinel.read_bytes(), b"synthetic")
        self.destination = self.root / "new-backup"
        self.history._marker.unlink()
        with self.assertRaises(backup.BackupError):
            self.seal()
        self.assertFalse(self.destination.exists())

    def test_missing_marker_partial_store_and_unsafe_journal_refuse_whole_bundle(self):
        self.populate()
        for name in (backup.LIBRARY_DATABASE, backup.PUBLICATION_DATABASE):
            path = self.data / name
            with closing(sqlite3.connect(path, autocommit=True)) as connection:
                connection.execute("PRAGMA journal_mode=WAL")
                with self.assertRaises(backup.BackupError):
                    self.seal()
                self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone(), ("wal",))
                connection.execute("PRAGMA journal_mode=DELETE")
            self.assertFalse(self.destination.exists())
        with closing(self.library.database._connect(readonly=False)) as connection:
            connection.execute("DELETE FROM template_states WHERE id='warm-welcome'")
        with self.assertRaises(backup.BackupError):
            self.seal()
        self.assertFalse(self.destination.exists())

    def test_seal_tampering_extra_file_and_duplicate_json_fail_closed(self):
        self.populate()
        self.seal()
        seal = self.destination / backup.COMPLETE
        original = seal.read_bytes()
        for content in (b"", original[:-1] + b',"version":1}', b"x" * 4097):
            seal.write_bytes(content)
            with self.assertRaises(backup.BackupError):
                backup.validate_backup(self.destination)
        seal.write_bytes(original)
        extra = self.destination / "library.sqlite3-wal"
        extra.write_bytes(b"foreign")
        with self.assertRaises(backup.BackupError):
            backup.validate_backup(self.destination)
        extra.unlink()
        backup.validate_backup(self.destination)

    def test_expired_backup_budget_leaves_originals_untouched(self):
        self.populate()
        before = (self.data / "library.sqlite3").read_bytes()
        with patch.object(backup.time, "monotonic", side_effect=[0] + [61] * 100):
            with self.assertRaisesRegex(backup.BackupError, "content_backup_timeout"):
                self.seal()
        self.assertFalse(self.destination.exists())
        self.assertEqual((self.data / "library.sqlite3").read_bytes(), before)

    def test_originals_unchanged_after_hash_mutation_and_invalid_bounds(self):
        self.populate()
        expected = self.seal()
        for timeout in (True, 0, 61, 1.0):
            with self.assertRaises(backup.BackupError):
                backup.validate_backup(self.destination, timeout=timeout)
        with self.assertRaises(backup.BackupError):
            backup.backup(Path("relative"), self.restored)
        with patch.object(asyncio, "get_running_loop", return_value=object()):
            with self.assertRaisesRegex(Exception, "blocking_library_call"):
                self.seal()
        with closing(sqlite3.connect(self.destination / "library.sqlite3", autocommit=True)) as db:
            db.execute("DELETE FROM template_receipts")
        with self.assertRaises(backup.BackupError):
            backup.validate_backup(self.destination)
        self.assertEqual(backup.backup(self.data, self.root / "another"), expected)

    def test_backup_child_exits_never_accept_partial_bundle(self):
        self.populate()
        settings = BoardSettingsStore(self.data)
        initial = settings.load()
        settings.save(initial, initial.edit(board_settings_draft(), {"board-a"}))
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=str(self.root), TMP=str(self.root))
        for index, phase in enumerate(
            (backup.LIBRARY_DATABASE, backup.PUBLICATION_DATABASE, "complete")
        ):
            target = self.root / f"crash-{index}"
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    "-W",
                    "error",
                    str(ROOT / "tools/content_backup_child.py"),
                    str(self.data),
                    str(target),
                    phase,
                ],
                capture_output=True,
                timeout=20,
                env=environment,
                cwd=ROOT,
            )
            self.assertEqual((result.returncode, result.stdout, result.stderr), (73, b"", b""))
            if phase == "complete":
                backup.validate_backup(target)
            else:
                with self.assertRaises(backup.BackupError):
                    backup.validate_backup(target)
            self.assertEqual(self.history.get_playground(), self.current)
            self.assertEqual(self.schedules.snapshot()["entries"][0]["state"], "active")
