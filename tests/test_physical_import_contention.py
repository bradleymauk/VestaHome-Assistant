"""Deterministic import interleavings over real isolated owners and receipts."""

import asyncio
import unittest
from dataclasses import replace
from unittest.mock import patch

from custom_components.vestahome import native_board_configuration, physical_import
from custom_components.vestahome.board_settings_host import DATA_KEY
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.shared_settings import SharedSettingsError
from custom_components.vestahome.physical_import import OPTION, PhysicalBoardImport
from tests.test_connected_library import live
from tests.test_physical_import import PhysicalImportFixture


class ImportContentionTests(PhysicalImportFixture, unittest.IsolatedAsyncioTestCase):
    async def association_review(self):
        await self.setup_import()
        return await self.review(profile=self.source | dict(board_id="hardware-board"))

    async def original(self, reviewed, actor="alice"):
        return await self.send(
            actor,
            "physical_board_import_original",
            collection=self.collection,
            operation=reviewed["operation"],
        )

    async def held_metadata(self, owner, entered, release):
        result = await owner.management.snapshot(live)
        entered.set()
        await release.wait()
        return result

    async def commit_behind_metadata(self, *, revoke):
        reviewed = await self.association_review()
        owner = self.hardware.hass.data[DATA_KEY]
        entered, release, health_entered = asyncio.Event(), asyncio.Event(), asyncio.Event()
        read = asyncio.create_task(
            owner.run_management(lambda: self.held_metadata(owner, entered, release), live)
        )
        commit = None
        real_health = physical_import.native_healthy

        async def checking_health(*args):
            health_entered.set()
            return await real_health(*args)

        try:
            await asyncio.wait_for(entered.wait(), 3)
            with patch.object(physical_import, "native_healthy", checking_health):
                commit = asyncio.create_task(self.commit(reviewed, credential=None))
                await asyncio.wait_for(health_entered.wait(), 3)
                self.assertTrue(owner.busy)
                self.assertFalse(commit.done())
                self.assertEqual(self.entries.entry.options.get(OPTION, []), [])
                self.assertEqual(self.entries.writes, [])
                if revoke:
                    await self.worker(
                        lambda: self.roles.change(
                            self.roles.read()["revision"],
                            lambda value: value["computers"]["alice"].update(approved=False),
                            live,
                        )
                    )
                release.set()
                await asyncio.wait_for(read, 3)
                if revoke:
                    with self.assertRaises(LibraryError) as failure:
                        await asyncio.wait_for(commit, 3)
                    self.assertEqual(failure.exception.code, "connected_policy_changed")
                    self.assertEqual(self.entries.entry.options.get(OPTION, []), [])
                else:
                    result = await asyncio.wait_for(commit, 3)
                    self.assertEqual(result["status"], "ready")
                    self.assertEqual(await self.original(reviewed), result)
        finally:
            release.set()
            await asyncio.gather(read, *([commit] if commit else []), return_exceptions=True)
        self.assertFalse(owner.busy)
        self.assertEqual(self.creations, [])
        self.assertEqual(self.entries.reloads, [])

    async def test_import_waits_for_the_actual_native_metadata_read_before_retention(self):
        await self.commit_behind_metadata(revoke=False)

    async def test_revocation_while_waiting_for_native_metadata_still_denies_import(self):
        await self.commit_behind_metadata(revoke=True)

    async def test_busy_configuration_owner_rejects_before_retention_and_leaves_original_unknown(
        self,
    ):
        reviewed = await self.association_review()
        application = self.library.board_configuration
        entered, release = asyncio.Event(), asyncio.Event()

        async def configuration():
            entered.set()
            await release.wait()

        retained = asyncio.create_task(application.run_owned(configuration))
        try:
            await asyncio.wait_for(entered.wait(), 3)
            with self.assertRaises(SharedSettingsError) as failure:
                await self.commit(reviewed, credential=None)
            self.assertEqual(failure.exception.code, "shared_board_application_unavailable")
            self.assertFalse(retained.done())
            self.assertEqual(self.entries.entry.options.get(OPTION, []), [])
            self.assertEqual(self.entries.writes, [])
        finally:
            release.set()
            await asyncio.wait_for(retained, 3)
        self.assertEqual((await self.original(reviewed))["status"], "unknown")

    async def test_native_read_starting_after_ready_proof_is_drained_before_ready_delivery(
        self,
    ):
        reviewed = await self.association_review()
        owner = self.hardware.hass.data[DATA_KEY]
        entered, release, closing_entered = asyncio.Event(), asyncio.Event(), asyncio.Event()
        real_health = native_board_configuration.native_healthy
        real_commit = self.importer.commit
        read = commit = None
        closing = asyncio.create_task(closing_entered.wait())

        async def after_health(*args):
            if read is not None:
                closing_entered.set()
            return await real_health(*args)

        async def after_commit(*args):
            nonlocal read
            result = await real_commit(*args)
            self.assertEqual(result["status"], "ready")
            read = asyncio.create_task(
                owner.run_management(lambda: self.held_metadata(owner, entered, release), live)
            )
            await asyncio.wait_for(entered.wait(), 3)
            return result

        try:
            with (
                patch.object(native_board_configuration, "native_healthy", after_health),
                patch.object(self.importer, "commit", after_commit),
            ):
                commit = asyncio.create_task(self.commit(reviewed, credential=None))
                await asyncio.wait_for(entered.wait(), 3)
                self.assertFalse(read.done())
                self.assertEqual(self.entries.entry.options[OPTION][0]["status"], "ready")
                await asyncio.wait_for(
                    asyncio.wait((closing, commit), return_when=asyncio.FIRST_COMPLETED), 3
                )
                self.assertFalse(
                    commit.done(), "Delivery must reverify after the retained task handoff."
                )
                release.set()
                result = await asyncio.wait_for(commit, 3)
                self.assertEqual(result["status"], "ready")
        finally:
            release.set()
            closing.cancel()
            await asyncio.gather(
                *[task for task in (read, commit, closing) if task], return_exceptions=True
            )
        writes = list(self.entries.writes)
        recovered = await self.original(reviewed)
        self.assertEqual(recovered["status"], "ready")
        self.assertEqual(recovered["operation"], reviewed["operation"])
        self.assertEqual(recovered["target"], self.entries.entry.options[OPTION][0]["target"])
        self.assertEqual(self.entries.writes, writes)
        self.assertEqual(len(self.entries.entry.options[OPTION]), 1)
        self.assertEqual(self.creations, [])
        self.assertEqual(self.entries.reloads, [])

    async def test_native_health_rechecks_a_management_operation_that_overtook_its_snapshot(self):
        await self.association_review()
        owner = self.hardware.hass.data[DATA_KEY]
        entered, release = asyncio.Event(), asyncio.Event()
        real_snapshot = owner.management.snapshot
        read = checking = None

        def overtake():
            nonlocal read
            read = asyncio.create_task(
                owner.run_management(lambda: self.held_metadata(owner, entered, release), live)
            )

        async def snapshot(admission):
            result = await real_snapshot(admission)
            if read is None:
                asyncio.get_running_loop().call_soon(overtake)
            return result

        try:
            with patch.object(owner.management, "snapshot", snapshot):
                checking = asyncio.create_task(physical_import.native_healthy(self.hardware, live))
                await asyncio.wait_for(entered.wait(), 3)
                release.set()
                self.assertTrue(await asyncio.wait_for(checking, 3))
                self.assertFalse(
                    owner.busy, "Ready proof must describe the latest management operation."
                )
        finally:
            release.set()
            await asyncio.gather(
                *[task for task in (read, checking) if task], return_exceptions=True
            )

    async def test_revocation_after_commit_still_denies_delivery_and_keeps_ready_receipt(self):
        reviewed = await self.association_review()
        real_commit = self.importer.commit

        async def revoke_after_commit(*args):
            result = await real_commit(*args)
            self.assertEqual(result["status"], "ready")
            await self.worker(
                lambda: self.roles.change(
                    self.roles.read()["revision"],
                    lambda value: value["computers"]["alice"].update(approved=False),
                    live,
                )
            )
            return result

        with (
            patch.object(self.importer, "commit", revoke_after_commit),
            self.assertRaises(LibraryError) as failure,
        ):
            await self.commit(reviewed, credential=None)
        self.assertEqual(failure.exception.code, "connected_policy_changed")
        self.assertEqual(len(self.entries.entry.options[OPTION]), 1)
        self.assertEqual(self.entries.entry.options[OPTION][0]["status"], "ready")
        self.assertEqual(self.creations, [])
        self.assertEqual(self.entries.reloads, [])

    async def test_native_change_after_commit_still_denies_delivery_without_repair(self):
        reviewed = await self.association_review()
        real_commit = self.importer.commit

        async def changed_after_commit(*args):
            result = await real_commit(*args)
            self.assertEqual(result["status"], "ready")
            before = self.hardware.capture()[0]
            self.hardware.apply(before, replace(before, name="External native change"))
            return result

        with (
            patch.object(self.importer, "commit", changed_after_commit),
            self.assertRaises(LibraryError) as failure,
        ):
            await self.commit(reviewed, credential=None)
        self.assertEqual(failure.exception.code, "shared_board_registry_changed")
        self.assertEqual(self.entries.entry.title, "External native change")
        self.assertEqual(len(self.entries.entry.options[OPTION]), 1)
        self.assertEqual(self.entries.entry.options[OPTION][0]["status"], "ready")
        self.assertEqual(self.creations, [])
        self.assertEqual(self.entries.reloads, [])

    async def test_lost_ready_association_reply_recovers_from_fresh_owner_without_more_writes(self):
        reviewed = await self.association_review()
        entered, release = asyncio.Event(), asyncio.Event()
        real_commit = self.importer.commit

        async def committed(*args):
            result = await real_commit(*args)
            self.assertEqual(result["status"], "ready")
            entered.set()
            await release.wait()
            return result

        self.importer.commit = committed
        task = asyncio.create_task(self.commit(reviewed, credential=None))
        retained = None
        try:
            await asyncio.wait_for(entered.wait(), 3)
            retained = self.library.board_configuration.pending
            self.assertIsNotNone(retained)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertFalse(retained.done())
            self.assertEqual(self.entries.entry.options[OPTION][0]["status"], "ready")
        finally:
            release.set()
            await asyncio.gather(task, *([retained] if retained else []), return_exceptions=True)
        self.assertEqual(retained.result()["status"], "ready")
        self.library.physical_board_import = PhysicalBoardImport(self.library, self.hardware)
        writes, native_data = list(self.entries.writes), dict(self.entries.entry.data)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.original(reviewed, actor="owner")
        first = await self.original(reviewed)
        self.assertEqual(first["status"], "ready")
        self.assertEqual(first["collection"], self.collection)
        self.assertEqual(first["operation"], reviewed["operation"])
        self.assertEqual(first["profile"], reviewed["profile"])
        self.assertEqual(first["target"], self.entries.entry.options[OPTION][0]["target"])
        self.assertEqual(await self.original(reviewed), first)
        self.assertEqual(self.entries.writes, writes)
        self.assertEqual(self.entries.entry.data, native_data)
        self.assertEqual(len(self.entries.entry.options[OPTION]), 1)
        self.assertEqual(self.creations, [])
        self.assertEqual(self.entries.reloads, [])
