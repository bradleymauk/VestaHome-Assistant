"""Coherent adoption bundles on temporary SQLite, with synthetic authority only."""

import asyncio
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import attribution_retention
from custom_components.vestahome import content_backup as bundles
from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.content_admin import main
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_adoption_receipts import AdoptionReceiptStore
from custom_components.vestahome.library_adoption_snapshot import snapshot as adoption_snapshot
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_service import LibraryService
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.template_store import TemplateStore
from custom_components.vestahome.user_profiles import UserProfiles
from tests import test_gateway_library_adoption as fixture
from tests.test_user_profiles import seed_profile


class AdoptionBackupTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.AdoptionTests.loop_factory
    execute = fixture.AdoptionTests.execute
    mutate = fixture.AdoptionTests.mutate
    writer_session = fixture.AdoptionTests.writer_session
    envelope = fixture.AdoptionTests.envelope
    phase = fixture.AdoptionTests.phase

    async def asyncSetUp(self):
        await fixture.AdoptionTests.asyncSetUp(self)
        self.data = self.path.parent
        self.destination = self.data.parent / "backup"
        self.restored = self.data.parent / "restored"

    async def seal(self, destination=None):
        return await self.execute(
            lambda: bundles.backup(
                self.data, destination or self.destination, require_adoption=True
            )
        )

    def configure_backup_service(self):
        self.service._history = HistoryInstallation(self.data / "history.sqlite3")
        self.service._templates = TemplateStore(self.data / "templates.sqlite3")
        self.service._schedules = ScheduleStore(self.data / "schedules.sqlite3")

    async def open_restored(self):
        identity = await self.execute(
            lambda: bundles.restore_backup(self.destination, self.restored)
        )
        repository = InstallationRepository(self.restored / "library.sqlite3")
        store = AdoptionReceiptStore(self.restored / bundles.ADOPTION_DATABASE)
        service = LibraryService(repository, self.execute, adoption_receipts=store)
        self.addAsyncCleanup(service.async_close)
        with self.assertRaisesRegex(LibraryStorageError, "content_restore_pending"):
            await service.async_start()
        await self.execute(lambda: bundles.activate_restore(self.restored, identity, confirm=True))
        await service.async_start()
        return repository, store, service

    async def lookup_restored(self, service, store, token):
        writer = self.writer_session()

        async def close_writer():
            writer.close()

        self.addAsyncCleanup(close_writer)
        return await writer.perform_adoption(service, store, self.envelope("reconcile", token))

    async def test_version_three_preserves_pending_and_committed_originals_without_execution(self):
        pending = await self.phase("prepare")
        committed = await self.phase("prepare")
        outcome = await self.phase("execute", committed)
        await self.mutate("rename", self.board, 1, "Later source edit")
        expected = await self.seal()
        manifest = json.loads((self.destination / bundles.COMPLETE).read_bytes())
        self.assertEqual(manifest["version"], 3)
        self.assertEqual(manifest["stores"][bundles.ADOPTION_DATABASE], "ready")
        self.assertIsNotNone(expected.adoption)
        repository, store, service = await self.open_restored()
        before = (self.restored / bundles.ADOPTION_DATABASE).read_bytes()
        self.assertIsNone(await self.lookup_restored(service, store, pending))
        restored = await self.lookup_restored(service, store, committed)
        self.assertEqual(restored.payload, outcome.payload)
        self.assertEqual((await service.async_get(self.board)).name, "Later source edit")
        self.assertEqual((await service.async_get(self.board)).revision, 2)
        self.assertEqual((self.restored / bundles.ADOPTION_DATABASE).read_bytes(), before)
        state = await self.execute(lambda: adoption_snapshot(repository, store))
        self.assertEqual(state, expected.adoption)

    async def test_pending_only_restore_keeps_original_pending_and_creates_no_copy(self):
        token = await self.phase("prepare")
        await self.seal()
        _, store, service = await self.open_restored()
        self.assertIsNone(await self.lookup_restored(service, store, token))
        with self.assertRaisesRegex(LibraryError, "item_missing"):
            await service.async_get(self.board)

    async def test_empty_participant_is_retained_and_missing_first_use_is_not_initialized(self):
        expected = await self.seal()
        self.assertEqual(expected.adoption[0][2:], (0, 0))
        self.assertEqual(expected.adoption[1], ())
        _, store, _ = await self.open_restored()
        self.assertTrue(store.path.exists())
        self.assertTrue(store.marker.exists())
        with self.assertRaises(LibraryStorageError):
            AdoptionReceiptStore(self.data / "adoption.sqlite3")

    async def test_missing_database_marker_or_both_never_downgrade_a_required_backup(self):
        database, marker = self.store.path.read_bytes(), self.store.marker.read_bytes()
        for missing in ("database", "marker", "both"):
            with self.subTest(missing=missing):
                if missing in ("database", "both"):
                    self.store.path.unlink()
                if missing in ("marker", "both"):
                    self.store.marker.unlink()
                with self.assertRaises(bundles.BackupError):
                    await self.seal()
                self.assertFalse(self.destination.exists())
                self.store.path.write_bytes(database)
                self.store.marker.write_bytes(marker)

    async def test_configured_service_refuses_backup_if_both_receipt_files_disappear(self):
        await self.phase("prepare")
        self.configure_backup_service()
        self.store.path.unlink()
        self.store.marker.unlink()
        with self.assertRaisesRegex(LibraryError, "content_store_missing"):
            await self.service.async_backup_content(str(self.destination))
        self.assertFalse(self.destination.exists())

    async def test_offline_operator_can_require_adoption_without_discovering_configuration(self):
        self.store.path.unlink()
        self.store.marker.unlink()

        def command():
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(
                    [
                        "backup",
                        "--directory",
                        str(self.data),
                        "--destination",
                        str(self.destination),
                        "--require-adoption",
                        "--host-stopped",
                        "--clients-closed",
                    ]
                )
            return code, output.getvalue()

        code, output = await self.execute(command)
        self.assertEqual(code, 2)
        self.assertIn("content_store_missing", output)
        self.assertNotIn(str(self.data), output)
        self.assertFalse(self.destination.exists())

    async def test_mixed_or_missing_sealed_participants_cannot_restore_or_activate(self):
        token = await self.phase("prepare")
        earlier = self.data.parent / "earlier"
        await self.seal(earlier)
        await self.phase("execute", token)
        await self.seal()
        for name in (
            bundles.ADOPTION_DATABASE,
            bundles.MARKERS[bundles.ADOPTION_DATABASE],
            "library.sqlite3",
        ):
            original = (self.destination / name).read_bytes()
            for change in ("missing", "older"):
                with self.subTest(name=name, change=change):
                    if change == "missing":
                        (self.destination / name).unlink()
                    else:
                        shutil.copyfile(earlier / name, self.destination / name)
                        if (self.destination / name).read_bytes() == original:
                            (self.destination / name).write_bytes(b"invalid-marker")
                    with self.assertRaises(bundles.BackupError):
                        await self.execute(
                            lambda: bundles.restore_backup(self.destination, self.restored)
                        )
                    self.assertFalse(self.restored.exists())
                    (self.destination / name).write_bytes(original)

    async def test_wrong_scope_corrupt_receipts_and_exhausted_budgets_fail_before_destination(self):
        token = await self.phase("prepare")
        await self.phase("execute", token)
        original = self.store.path.read_bytes()
        mutations = (
            ("UPDATE state SET collection=?", (str(uuid4()),)),
            ("UPDATE state SET generation=generation+1", ()),
            ("UPDATE state SET sequence=257", ()),
            ("UPDATE originals SET nonce='invalid'", ()),
            ("UPDATE originals SET result=?", (b"{}",)),
            ("UPDATE originals SET result=?", (b'{"generation":"2","generation":"2"}',)),
            ("PRAGMA user_version=99", ()),
        )
        for sql, args in mutations:
            with self.subTest(sql=sql):

                def corrupt(sql=sql, args=args):
                    with closing(sqlite3.connect(self.store.path)) as connection:
                        connection.execute(sql, args)
                        connection.commit()

                await self.execute(corrupt)
                with self.assertRaises(bundles.BackupError):
                    await self.seal()
                self.assertFalse(self.destination.exists())
                self.store.path.write_bytes(original)

    async def test_resealed_wrong_library_pair_fails_semantic_cross_admission(self):
        token = await self.phase("prepare")
        earlier = self.data.parent / "earlier"
        await self.seal(earlier)
        await self.phase("execute", token)
        await self.seal()
        shutil.copyfile(earlier / "library.sqlite3", self.destination / "library.sqlite3")
        manifest = json.loads((self.destination / bundles.COMPLETE).read_bytes())
        files = bundles._presence(self.destination)
        (self.destination / bundles.COMPLETE).write_bytes(
            bundles._seal(self.destination, files, manifest["id"], lambda: None)
        )
        with self.assertRaises(bundles.BackupError):
            await self.execute(lambda: bundles.restore_backup(self.destination, self.restored))
        self.assertFalse(self.restored.exists())

    async def test_failure_after_receipt_copy_never_seals_a_partial_bundle(self):
        token = await self.phase("prepare")
        outcome = await self.phase("execute", token)

        def fail(_directory, phase):
            if phase == bundles.ADOPTION_DATABASE:
                raise OSError()

        with patch.object(bundles, "_phase", side_effect=fail):
            with self.assertRaises(bundles.BackupError):
                await self.seal()
        self.assertFalse((self.destination / bundles.COMPLETE).exists())
        with self.assertRaises(bundles.BackupError):
            await self.execute(lambda: bundles.validate_backup(self.destination))
        self.assertEqual((await self.phase("reconcile", token)).payload, outcome.payload)

    async def test_receipt_writer_cannot_commit_between_participant_copies(self):
        token = await self.phase("prepare")
        blocked = []

        def race(_directory, phase):
            if phase == "library.sqlite3":
                with closing(sqlite3.connect(self.store.path, timeout=0)) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute("UPDATE state SET sequence=sequence+1")
                    try:
                        connection.commit()
                    except sqlite3.OperationalError:
                        blocked.append(True)
                        connection.rollback()
                    else:
                        self.fail("The receipt writer bypassed the coherent backup read lock.")

        with patch.object(bundles, "_phase", side_effect=race):
            expected = await self.seal()
        self.assertEqual(blocked, [True])
        self.assertEqual(
            await self.execute(lambda: bundles.validate_backup(self.destination)), expected
        )
        self.assertIsNone(await self.phase("reconcile", token))

    async def test_retained_service_cancellation_drains_backup_without_losing_receipts(self):
        await self.phase("prepare")
        self.configure_backup_service()
        entered, release = threading.Event(), threading.Event()

        def block(_directory, phase):
            if phase == bundles.ADOPTION_DATABASE:
                entered.set()
                if not release.wait(5):
                    raise OSError()

        with patch.object(bundles, "_phase", side_effect=block):
            running = asyncio.create_task(self.service.async_backup_content(str(self.destination)))
            try:
                async with asyncio.timeout(5):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                running.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await running
                with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
                    await self.service.async_get(self.item_id)
                with self.assertRaisesRegex(LibraryStorageError, "library_shutdown_incomplete"):
                    await self.service.async_close(timeout=0.01)
            finally:
                release.set()
                await self.service.async_close(timeout=5)
        restored = await self.execute(lambda: bundles.validate_backup(self.destination))
        self.assertEqual(restored.adoption[0][2], 1)
        self.assertIsNone(restored.adoption[1][0][3])

    async def test_version_three_retains_attribution_profiles_and_registered_receipts(self):
        token = await self.phase("prepare")
        await self.phase("execute", token)
        audit = AttributionStore(self.data / bundles.ATTRIBUTION_DATABASE)
        profiles = UserProfiles(self.data / bundles.PROFILES)

        def attribute():
            audit.record(
                self.request.stamp.collection,
                (("create", "record:" + self.board + ":1", "actor-a"),),
            )
            seed_profile(profiles, "actor-a", "Synthetic person")

        await self.execute(attribute)
        self.configure_backup_service()
        self.service.attribution_store = audit
        self.service.legacy_profiles = profiles
        expected = await self.service.async_backup_content(str(self.destination))
        await self.open_restored()
        restored = AttributionStore(self.restored / bundles.ATTRIBUTION_DATABASE)
        self.assertEqual(await self.execute(restored.snapshot), expected.attribution)
        restored_profiles = UserProfiles(self.restored / bundles.PROFILES)
        self.assertEqual(
            await self.execute(lambda: restored_profiles.resolve_actor("actor-a")),
            "VestaHome Assistant",
        )

    async def test_new_pending_receipt_invalidates_an_attribution_retention_archive(self):
        await self.phase("prepare")
        audit = AttributionStore(self.data / bundles.ATTRIBUTION_DATABASE)
        await self.execute(
            lambda: audit.record("retired-scope", (("create", "old-record", "actor-a"),))
        )
        original = await self.execute(audit.snapshot)
        plan = await self.execute(lambda: attribution_retention.plan_retention(self.data))
        self.assertEqual(plan.removable, 1)
        await self.seal()
        await self.phase("prepare")
        with self.assertRaisesRegex(bundles.BackupError, "attribution_retention_changed"):
            await self.execute(
                lambda: attribution_retention.apply_retention(
                    self.data, self.destination, plan, confirm=True
                )
            )
        self.assertEqual(await self.execute(audit.snapshot), original)

    async def test_actual_process_exits_preserve_incomplete_or_complete_whole_bundles(self):
        token = await self.phase("prepare")
        await self.phase("execute", token)
        await self.seal()
        with TemporaryDirectory(prefix="vestahome-content-backup-") as temporary:
            root = Path(temporary)
            live, sealed = root / "live", root / "sealed"
            shutil.copytree(self.data, live)
            shutil.copytree(self.destination, sealed)
            environment = {
                name: os.environ[name] for name in ("SystemRoot", "WINDIR") if name in os.environ
            }
            environment.update(TEMP=str(root), TMP=str(root))
            for mode in ("backup", "restore"):
                for phase in (bundles.ADOPTION_DATABASE, "complete", "activated"):
                    if mode == "backup" and phase == "activated":
                        continue
                    target = root / ("crash-" + mode + "-" + phase.replace(".", "-"))
                    source = live if mode == "backup" else sealed
                    arguments = [
                        sys.executable,
                        "-I",
                        "-S",
                        "-B",
                        "-W",
                        "error",
                        str(Path(__file__).resolve().parents[1] / "tools/content_restore_child.py"),
                        str(source),
                        str(target),
                        phase,
                    ]
                    if mode == "backup":
                        arguments.append("backup")
                    result = await self.execute(
                        lambda arguments=arguments: subprocess.run(
                            arguments, capture_output=True, timeout=25, env=environment, check=False
                        )
                    )
                    self.assertEqual(
                        (result.returncode, result.stdout, result.stderr), (73, b"", b"")
                    )
                    if mode == "backup":
                        if phase == "complete":
                            await self.execute(
                                lambda target=target: bundles.validate_backup(target)
                            )
                        else:
                            with self.assertRaises(bundles.BackupError):
                                await self.execute(
                                    lambda target=target: bundles.validate_backup(target)
                                )
                    elif phase == bundles.ADOPTION_DATABASE:
                        identity = json.loads((sealed / bundles.COMPLETE).read_bytes())["id"]
                        with self.assertRaises(bundles.BackupError):
                            await self.execute(
                                lambda target=target, identity=identity: bundles.activate_restore(
                                    target, identity, confirm=True
                                )
                            )
                    else:
                        self.assertTrue(
                            (
                                target
                                / (bundles.ACTIVATED if phase == "activated" else bundles.PENDING)
                            ).exists()
                        )
