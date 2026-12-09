"""Four production stores, coherent snapshots and offline restore in private temp roots."""

import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from test_history_repository import capture
from test_scheduling import NOW, definition, request

from custom_components.vestahome import content_backup as backup
from custom_components.vestahome.board_provisioning_store import BoardProvisioningStore
from custom_components.vestahome.content_admin import _schedule_review
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_publication import publish_playground
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.note_history_store import (
    NoteHistoryStore,
    open_installed_note,
)
from custom_components.vestahome.note_playground import TARGET_ID, NotePlayground
from custom_components.vestahome.schedule_store import RESTORE_HOLD, ScheduleStore
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from custom_components.vestahome.template_store import TemplateStore
from tests.note_history_fixture import prepare_offline_candidate
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_note_playground import ACTOR, frame_with
from tests.test_shared_settings import BOARD, BOARDS, ZONES, Permit, next_state, profile_state

ROOT = Path(__file__).resolve().parents[1]


class ContentCases:
    def test_content_bundle_refuses_partial_shared_settings_participant(self):
        (self.data / "shared-settings").mkdir()
        with self.assertRaises(backup.BackupError):
            backup.backup(self.data, self.destination)
        self.assertFalse(self.destination.exists())

    def test_profiles_receipts_and_content_restore_together_without_credentials(self):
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
            json.loads((self.destination / backup.COMPLETE).read_bytes())["version"], 4
        )
        identity = backup.restore_backup(self.destination, self.restored)
        self.assertTrue((self.restored / backup.PENDING).exists())
        backup.activate_restore(self.restored, identity, confirm=True)
        restored = SharedSettingsStore(self.restored / "shared-settings", before.context)
        self.assertEqual(restored.snapshot(), settings.snapshot())
        self.assertEqual(restored.lookup(operation, "synthetic-admin"), after)
        self.assertFalse((self.restored / "board-provisioning").exists())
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
        self.data.mkdir()
        path = self.data / "library.sqlite3"
        if self.catalog:
            selector = InstallationRepository(path)
            selector._create_catalog()
            selector.validate_startup()
            self.library = selector.repository
        else:
            self.library = SqliteLibrary(path)
            self.library.database.create()
        self.history = HistoryInstallation(self.data / "history.sqlite3")
        self.templates = TemplateStore(self.data / "templates.sqlite3")
        self.schedules = ScheduleStore(self.data / "schedules.sqlite3")
        self.destination = self.root / "backup"
        self.restored = self.root / "restored"

    def populate(self):
        self.history.initialize()
        self.record = capture(1, source="playground")
        self.current = publish_playground(self.history.repository, self.library, self.record, 0, 0)
        args = ("create", "Synthetic saved item", SAVED_CATEGORY_ID, self.record.message)
        self.token = self.library.prepare(*args)
        self.result = self.library.execute(self.token, *args)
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

    def test_mixed_note_and_flagship_backup_restores_receipt_and_paused_schedule(self):
        self.populate()
        prepare_offline_candidate(self.history.repository)
        pool = self.enterContext(ThreadPoolExecutor(max_workers=1))

        async def execute(call):
            future = pool.submit(call)
            async with asyncio.timeout(15):
                while not future.done():
                    await asyncio.sleep(0.001)
            return future.result()

        adapter = NoteHistoryStore(self.history.repository, self.schedules, execute=execute)
        adapter.migrate_shared_schedules()
        collection = self.library.validate_startup().collection_id
        operation = str(uuid4())
        schedule_operation = ACTOR, str(uuid4())
        frame = frame_with("Heart")
        publish = dict(
            op="publish_execute",
            collection=collection,
            operation=operation,
            revision=0,
            frame=frame,
        )

        async def admitted():
            pass

        async def configure():
            note = NotePlayground(adapter)
            result = await note.publication(publish, ACTOR, admitted, publisher="synthetic_author")
            schedule = await note.change_schedule(
                (await note.schedules())["revision"],
                "create",
                NOW,
                local="2026-10-19T12:01",
                repeat="once",
                timezone="UTC",
                proposed=frame_with("Red"),
                operation=schedule_operation,
            )
            hidden = await note.set_preferences((await note.snapshot())["revision"], visible=False)
            self.assertTrue(hidden["committed"])
            self.assertEqual((await note.schedules())["entries"][0]["state"], "paused")
            return result, schedule["receipt"]

        with asyncio.Runner(loop_factory=PollingWorkerLoop) as runner:
            published, schedule_receipt = runner.run(configure())
            repository = self.history.repository

            def break_binding(connection, state):
                payload = connection.execute(
                    "SELECT payload FROM note_state WHERE singleton=1"
                ).fetchone()[0]
                foreign = json.loads(payload) | {"schedule_ledger": str(uuid4())}
                adapter._write_state(connection, json.dumps(foreign))
                repository._advance(connection, state, state.revision)
                return payload

            original_payload = repository._run(break_binding, write=True)
            with self.assertRaisesRegex(backup.BackupError, "invalid_note_schedule_ledger"):
                self.seal()
            self.assertFalse(self.destination.exists())

            def repair_binding(connection, state):
                adapter._write_state(connection, original_payload)
                repository._advance(connection, state, state.revision)

            repository._run(repair_binding, write=True)
            sealed = self.seal()
            self.assertEqual(backup.validate_backup(self.destination), sealed)
            identity = backup.restore_backup(self.destination, self.restored)
            with (
                patch.object(backup.os, "replace", side_effect=OSError),
                self.assertRaises(backup.BackupError),
            ):
                backup.activate_restore(self.restored, identity, confirm=True)
            self.assertTrue((self.restored / backup.PENDING).is_file())
            backup.activate_restore(self.restored, identity, confirm=True)
            summary = _schedule_review(self.restored)
            self.assertTrue(summary["execution_held"])
            self.assertEqual(summary["note_counts"], {"active": 0, "paused": 1, "missed": 0})
            library = InstallationRepository(self.restored / "library.sqlite3")
            library.validate_startup()
            self.assertEqual(library.get_playground(), self.current)
            history = HistoryInstallation(self.restored / "history.sqlite3")
            history.validate_startup()
            restored_ledger = ScheduleStore(self.restored / "schedules.sqlite3")
            self.assertEqual(
                restored_ledger.snapshot()["entries"], self.schedules.snapshot()["entries"]
            )
            qualified = NOW + timedelta(minutes=2)
            due = NOW + timedelta(minutes=4)
            future = due.strftime("%Y-%m-%dT%H:%M")
            foreign = ScheduleStore(self.restored / "foreign-schedules.sqlite3")
            foreign.initialize()

            async def start(ledger):
                host = LibraryHost(
                    InstallationRepository(self.restored / "library.sqlite3"),
                    execute,
                    history=HistoryInstallation(self.restored / "history.sqlite3"),
                    schedules=ledger,
                )
                await host.async_start()
                self.assertIsNone(host.error)
                self.assertIsNone(host.history_error)
                return host

            async def reject_foreign():
                host = await start(foreign)
                try:
                    with self.assertRaisesRegex(HistoryError, "invalid_note_schedule_ledger"):
                        await open_installed_note(host.service)
                finally:
                    await host.async_stop(None)

            async def verify_hold():
                host = await start(restored_ledger)
                try:
                    restored = await open_installed_note(host.service)
                    snapshot = await restored.snapshot()
                    shown = await restored.set_preferences(snapshot["revision"], visible=True)
                    paused = await restored.schedules()
                    self.assertEqual(paused["entries"][0]["state"], "paused")
                    original = await restored.publication(
                        publish | {"op": "publish_original"}, ACTOR, admitted
                    )
                    self.assertEqual(original["receipt"], published["receipt"])
                    self.assertEqual(original["frame"], shown["frame"])
                    resumed = await restored.change_schedule(
                        paused["revision"],
                        "resume",
                        qualified,
                        row_id=paused["entries"][0]["id"],
                        local=future,
                    )
                    await restored.dispatch_schedules(due, started=qualified)
                    self.assertEqual(await restored.schedules(), resumed)
                finally:
                    await host.async_stop(None)

            async def verify_reopened(held):
                host = await start(ScheduleStore(self.restored / "schedules.sqlite3"))
                try:
                    owner = await open_installed_note(host.service)
                    await owner.dispatch_schedules(due, started=qualified)
                    await owner.dispatch_schedules(due, started=qualified)
                    self.assertEqual((await owner.read())[0], frame if held else frame_with("Red"))
                    original = await owner.schedule_original(*schedule_operation)
                    self.assertEqual(original["receipt"], schedule_receipt)
                finally:
                    await host.async_stop(None)

            runner.run(reject_foreign())
            runner.run(verify_hold())
            self.assertTrue((self.restored / RESTORE_HOLD).is_file())
            runner.run(verify_reopened(True))
            review = restored_ledger.snapshot()
            backup.resume_restored_schedules(
                self.restored, review["store_id"], review["generation"], confirm=True
            )
            runner.run(verify_reopened(False))
            _, entries = history.list_metadata()
            self.assertEqual(len(entries), 3)
            self.assertEqual(sum(entry.target_id == TARGET_ID for entry in entries), 2)

    def test_all_four_stores_roundtrip_preserves_payloads_current_receipts_and_hold(self):
        self.populate()
        expected = self.seal()
        self.assertEqual(backup.validate_backup(self.destination), expected)
        identity = backup.restore_backup(self.destination, self.restored)
        self.assertTrue((self.restored / backup.PENDING).is_file())
        with self.assertRaisesRegex(backup.BackupError, "confirmation_required"):
            backup.activate_restore(self.restored, identity)
        with self.assertRaisesRegex(backup.BackupError, "restore_changed"):
            backup.activate_restore(self.restored, "wrong", confirm=True)
        backup.activate_restore(self.restored, identity, confirm=True)
        backup.activate_restore(self.restored, identity, confirm=True)
        restored = InstallationRepository(self.restored / "library.sqlite3")
        restored.validate_startup()
        self.assertEqual(restored.catalog_supported, self.catalog)
        self.assertEqual(restored.get_playground(), self.current)
        self.assertEqual(restored.reconcile(self.token), self.library.reconcile(self.token))
        self.assertEqual(restored.get(self.result.references[0][0]).message, self.record.message)
        history = HistoryInstallation(self.restored / "history.sqlite3")
        history.validate_startup()
        self.assertEqual(history.get(self.record.summary.identity, 1), self.record)
        templates = TemplateStore(self.restored / "templates.sqlite3")
        self.assertEqual(templates.snapshot(), self.templates.snapshot())
        schedules = ScheduleStore(self.restored / "schedules.sqlite3")
        self.assertEqual(schedules.snapshot(), self.schedules.snapshot())
        for manual in (False, True):
            with self.assertRaisesRegex(ScheduleError, "restore_review_required"):
                schedules.claim(self.schedule_request["id"], 1, manual=manual)
        state = schedules.snapshot()
        with self.assertRaisesRegex(backup.BackupError, "restore_changed"):
            backup.resume_restored_schedules(
                self.restored, state["store_id"], state["generation"] - 1, confirm=True
            )
        resumed = backup.resume_restored_schedules(
            self.restored, state["store_id"], state["generation"], confirm=True
        )
        self.assertEqual(resumed["generation"], state["generation"] + 1)
        self.assertEqual(resumed["entries"], state["entries"])
        self.assertEqual(resumed["receipts"], state["receipts"])
        self.assertFalse((self.restored / RESTORE_HOLD).exists())
        self.assertEqual(backup.validate_backup(self.destination), expected)

    def test_optional_uninitialized_stores_stay_absent_through_restore(self):
        self.seal()
        identity = backup.restore_backup(self.destination, self.restored)
        backup.activate_restore(self.restored, identity, confirm=True)
        self.assertEqual(
            TemplateStore(self.restored / "templates.sqlite3").snapshot(),
            {"state": "uninitialized"},
        )
        self.assertEqual(
            ScheduleStore(self.restored / "schedules.sqlite3").snapshot(),
            {"state": "uninitialized"},
        )
        self.assertFalse((self.restored / "history.sqlite3").exists())
        self.assertFalse((self.restored / RESTORE_HOLD).exists())

    def test_each_optional_store_combination_is_explicit_and_not_initialized_by_backup(self):
        for mask in range(1, 8):
            data = self.root / f"optional-{mask}"
            data.mkdir()
            library = SqliteLibrary(data / "library.sqlite3")
            library.database.create()
            owners = (
                HistoryInstallation(data / "history.sqlite3"),
                TemplateStore(data / "templates.sqlite3"),
                ScheduleStore(data / "schedules.sqlite3"),
            )
            for index, owner in enumerate(owners):
                if mask & (1 << index):
                    owner.initialize()
            destination = self.root / f"optional-backup-{mask}"
            snapshot = backup.backup(data, destination)
            self.assertEqual(backup.validate_backup(destination), snapshot)
            manifest = json.loads((destination / backup.COMPLETE).read_bytes())
            for index, name in enumerate(backup.DATABASES[1:]):
                self.assertEqual(
                    manifest["stores"][name], "ready" if mask & (1 << index) else "uninitialized"
                )

    def test_claims_and_original_manual_outcome_survive_restore_without_resume(self):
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
        identity = backup.restore_backup(self.destination, self.restored)
        backup.activate_restore(self.restored, identity, confirm=True)
        store = ScheduleStore(self.restored / "schedules.sqlite3")
        state = store.snapshot()
        self.assertEqual(state["entries"][0]["state"], "claimed")
        self.assertEqual(state["receipts"][-1]["outcome"], "pending")
        with self.assertRaisesRegex(backup.BackupError, "restore_changed"):
            backup.resume_restored_schedules(
                self.restored, state["store_id"], state["generation"], confirm=True
            )
        store.finish(state["entries"][0], "interrupted", NOW + timedelta(minutes=2))
        reviewed = store.snapshot()
        self.assertTrue(any(entry["state"] == "uncertain" for entry in reviewed["entries"]))
        self.assertEqual(reviewed["receipts"][-1]["outcome"], "interrupted")
        self.assertTrue((self.restored / RESTORE_HOLD).exists())

    def test_registration_replacement_between_copies_invalidates_whole_backup(self):
        self.populate()

        def replace(_directory, name):
            if name == "library.sqlite3":
                self.schedules.marker.write_bytes(b"00000000-0000-0000-0000-000000000123\n")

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
            for path in (self.data / n for n in backup.DATABASES):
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
        self.schedules.marker.unlink()
        with self.assertRaises(backup.BackupError):
            self.seal()
        self.assertFalse(self.destination.exists())

    def test_missing_marker_partial_store_and_unsafe_journal_refuse_whole_bundle(self):
        self.populate()
        for name in backup.DATABASES:
            path = self.data / name
            with closing(sqlite3.connect(path, autocommit=True)) as connection:
                connection.execute("PRAGMA journal_mode=WAL")
                with self.assertRaises(backup.BackupError):
                    self.seal()
                self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone(), ("wal",))
                connection.execute("PRAGMA journal_mode=DELETE")
            self.assertFalse(self.destination.exists())
        (self.data / "templates.sqlite3").write_bytes(b"interrupted first use")
        with self.assertRaises(backup.BackupError):
            self.seal()
        self.assertFalse(self.destination.exists())

    def test_seal_tampering_extra_file_duplicate_json_and_incomplete_restore_fail_closed(self):
        self.populate()
        self.seal()
        seal = self.destination / backup.COMPLETE
        original = seal.read_bytes()
        for content in (b"", original[:-1] + b',"version":1}', b"x" * 4097):
            seal.write_bytes(content)
            with self.assertRaises(backup.BackupError):
                backup.restore_backup(self.destination, self.restored)
            self.assertFalse(self.restored.exists())
        seal.write_bytes(original)
        extra = self.destination / "library.sqlite3-wal"
        extra.write_bytes(b"foreign")
        with self.assertRaises(backup.BackupError):
            backup.validate_backup(self.destination)
        extra.unlink()
        with patch.object(backup, "_phase", side_effect=OSError("private path")):
            with self.assertRaises(backup.BackupError) as caught:
                backup.restore_backup(self.destination, self.restored)
        self.assertNotIn("private path", str(caught.exception))
        self.assertTrue((self.restored / backup.PENDING).is_file())
        with self.assertRaises(backup.BackupError):
            backup.activate_restore(self.restored, json.loads(original)["id"], confirm=True)
        with self.assertRaisesRegex(backup.BackupError, "restore_exists"):
            backup.restore_backup(self.destination, self.restored)

    def test_post_commit_resume_failure_keeps_hold_and_requires_new_review(self):
        self.populate()
        self.seal()
        identity = backup.restore_backup(self.destination, self.restored)
        backup.activate_restore(self.restored, identity, confirm=True)
        state = ScheduleStore(self.restored / "schedules.sqlite3").snapshot()
        with patch.object(backup, "_phase", side_effect=OSError("private")):
            with self.assertRaises(backup.BackupError):
                backup.resume_restored_schedules(
                    self.restored, state["store_id"], state["generation"], confirm=True
                )
        self.assertTrue((self.restored / RESTORE_HOLD).exists())
        with self.assertRaisesRegex(backup.BackupError, "restore_changed"):
            backup.resume_restored_schedules(
                self.restored, state["store_id"], state["generation"], confirm=True
            )

    def test_staged_target_tampering_refuses_activation_and_keeps_pending(self):
        self.populate()
        self.seal()
        identity = backup.restore_backup(self.destination, self.restored)
        (self.restored / "templates.sqlite3").write_bytes(b"changed staged target")
        with self.assertRaises(backup.BackupError):
            backup.activate_restore(self.restored, identity, confirm=True)
        self.assertTrue((self.restored / backup.PENDING).exists())
        self.assertFalse((self.restored / backup.ACTIVATED).exists())
        backup.validate_backup(self.destination)

    def test_expired_budget_and_existing_restore_leave_originals_untouched(self):
        self.populate()
        with patch.object(backup.time, "monotonic", side_effect=[0] + [61] * 100):
            with self.assertRaisesRegex(backup.BackupError, "content_backup_timeout"):
                self.seal()
        self.assertFalse(self.destination.exists())
        self.seal()
        self.restored.mkdir()
        sentinel = self.restored / "preserved"
        sentinel.write_bytes(b"synthetic")
        with self.assertRaisesRegex(backup.BackupError, "content_restore_exists"):
            backup.restore_backup(self.destination, self.restored)
        self.assertEqual(sentinel.read_bytes(), b"synthetic")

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
        (self.destination / "templates.sqlite3").write_bytes(b"damaged")
        with self.assertRaises(backup.BackupError):
            backup.restore_backup(self.destination, self.restored)
        self.assertEqual(backup.backup(self.data, self.root / "another"), expected)

    def test_abrupt_process_exits_preserve_originals_and_block_partial_restore(self):
        self.populate()
        expected = self.seal()
        phases = (*backup.DATABASES, "complete", "activated")
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=str(self.root), TMP=str(self.root))
        for index, phase in enumerate(phases):
            target = self.root / f"crash-{index}"
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    "-W",
                    "error",
                    str(ROOT / "tools/content_restore_child.py"),
                    str(self.destination),
                    str(target),
                    phase,
                ],
                capture_output=True,
                timeout=20,
                env=environment,
                cwd=ROOT,
            )
            self.assertEqual((result.returncode, result.stdout, result.stderr), (73, b"", b""))
            self.assertEqual(backup.validate_backup(self.destination), expected)
            self.assertTrue(
                (target / RESTORE_HOLD).exists()
                if phase in ("complete", "activated")
                else (target / backup.PENDING).exists()
            )
            if phase == "activated":
                self.assertTrue((target / backup.ACTIVATED).exists())
            elif phase != "complete":
                with self.assertRaises(backup.BackupError):
                    backup.activate_restore(
                        target,
                        json.loads((self.destination / backup.COMPLETE).read_bytes())["id"],
                        confirm=True,
                    )

    def test_backup_child_exits_never_accept_partial_four_store_bundle(self):
        self.populate()
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=str(self.root), TMP=str(self.root))
        for index, phase in enumerate((*backup.DATABASES, "complete")):
            target = self.root / f"crash-{index}"
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    "-W",
                    "error",
                    str(ROOT / "tools/content_restore_child.py"),
                    str(self.data),
                    str(target),
                    phase,
                    "backup",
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
            self.assertEqual(self.library.get_playground(), self.current)
            self.assertEqual(self.schedules.snapshot()["entries"][0]["state"], "active")


class UserContentBackupTests(ContentCases, unittest.TestCase):
    catalog = False


class CatalogContentBackupTests(ContentCases, unittest.TestCase):
    catalog = True
