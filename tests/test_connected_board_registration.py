"""Additional boards use real private/settings stores, synthetic HA metadata and no devices."""

import asyncio
import json
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.shared_settings import SharedSettingsError
from tests import test_connected_board_settings as board_settings_tests
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class ConnectedBoardRegistrationTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = board_settings_tests.ConnectedBoardSettingsTests.asyncSetUp
    worker = board_settings_tests.ConnectedBoardSettingsTests.worker
    send = board_settings_tests.ConnectedBoardSettingsTests.send
    call = board_settings_tests.ConnectedBoardSettingsTests.call
    initialize = board_settings_tests.ConnectedBoardSettingsTests.initialize
    setup_settings = board_settings_tests.ConnectedBoardSettingsTests.setup_settings

    async def setup_registration(self):
        self.setup_settings()
        initial = await self.initialize()
        self.native.append(
            self.native[0]
            | dict(
                native="new-native",
                board_id="new-hardware",
                name="Second board",
                endpoint="http://192.0.2.2",
            )
        )
        return initial

    async def candidate(self, actor="controller"):
        return await self.call(actor, "board_settings_candidates")

    async def register(self, page, actor="controller", operation=None):
        selected = page["candidates"][0]
        return await self.call(
            actor,
            "board_settings_register",
            revision=page["revision"],
            operation=operation or str(uuid4()),
            board=selected["profile"]["board"],
            review=selected["review"],
            confirmed=True,
        )

    async def test_admin_adds_only_reviewed_profile_binding_and_preserves_other_state(self):
        initial = await self.setup_registration()
        page = await self.candidate("admin")
        self.assertEqual(len(page["candidates"]), 1)
        self.assertNotIn("native", json.dumps(page))
        self.assertEqual(page, await self.candidate("admin"))
        operation = str(uuid4())
        result = await self.register(page, "admin", operation)
        after = result["snapshot"]
        self.assertEqual(after["revision"], "2")
        self.assertEqual(after["quiet_hours"], initial["snapshot"]["quiet_hours"])
        self.assertEqual(after["preferred"], initial["snapshot"]["preferred"])
        self.assertIn(initial["snapshot"]["boards"][0], after["boards"])
        self.assertEqual(len(after["boards"]), 2)
        self.assertIn(page["candidates"][0]["profile"]["board"], result["available"])
        self.assertEqual(
            await self.candidate("admin"),
            dict(collection=page["collection"], revision="2", candidates=[]),
        )
        private = await self.library.board_provisioning.host.read(live)
        self.assertEqual(private.bindings[page["candidates"][0]["profile"]["board"]], "new-native")
        self.assertEqual(
            result, await self.call("admin", "board_settings_original", operation=operation)
        )
        with self.assertRaises((LibraryError, SharedSettingsError)):
            await self.register(page, "admin", operation)
        self.assertEqual(len((await self.call())["snapshot"]["boards"]), 2)

    async def test_user_and_owner_cannot_register_and_original_is_actor_bound(self):
        await self.setup_registration()
        page = await self.candidate()
        for actor in ("alice", "bob", "owner"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.candidate(actor)
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.register(page, actor)
        operation = str(uuid4())
        await self.register(page, operation=operation)
        with self.assertRaises((LibraryError, SharedSettingsError)):
            await self.call("admin", "board_settings_original", operation=operation)

    async def test_duplicates_and_already_bound_native_targets_are_not_candidates(self):
        await self.setup_registration()
        for changed in (dict(board_id="HARDWARE-BOARD"), dict(name="SHARED BOARD")):
            previous = self.native[1]
            self.native[1] = previous | changed
            self.assertEqual((await self.candidate())["candidates"], [])
            self.native[1] = previous
        self.assertEqual(len((await self.candidate())["candidates"]), 1)
        self.assertEqual(len((await self.call())["snapshot"]["boards"]), 1)

    async def test_changed_native_metadata_or_revision_withdraws_review(self):
        initial = await self.setup_registration()
        page = await self.candidate()
        self.native[1] = self.native[1] | dict(name="Changed locally")
        with self.assertRaises((LibraryError, SharedSettingsError)):
            await self.register(page)
        page = await self.candidate()
        current = initial["snapshot"]["boards"][0] | dict(name="Changed shared name")
        await self.call(
            "admin",
            op="board_settings_update",
            operation=str(uuid4()),
            revision="1",
            profile=current,
            confirmed=True,
        )
        with self.assertRaises((LibraryError, SharedSettingsError)):
            await self.register(page)
        self.assertEqual(len((await self.call())["snapshot"]["boards"]), 1)

    async def test_registration_refuses_cross_volume_private_binding_before_writes(self):
        initial = await self.setup_registration()
        page = await self.candidate()
        private = self.library.board_provisioning.host
        before = (await private.read(live)).private_bytes()
        operation = str(uuid4())
        original = Path.stat

        def other_volume(path, **options):
            info = original(path, **options)
            if path == private.store.path and options.get("follow_symlinks", True):
                return SimpleNamespace(st_dev=-1)
            return info

        with patch.object(Path, "stat", other_volume):
            with self.assertRaises((LibraryError, SharedSettingsError)):
                await self.register(page, operation=operation)
        self.assertEqual((await self.call())["snapshot"], initial["snapshot"])
        self.assertEqual((await private.read(live)).private_bytes(), before)
        self.assertIsNone(await self.call(op="board_settings_original", operation=operation))

    async def test_commit_failure_rolls_back_both_databases_and_original(self):
        initial = await self.setup_registration()
        page = await self.candidate()
        private = self.library.board_provisioning.host
        before = (await private.read(live)).private_bytes()
        operation = str(uuid4())
        with patch(
            "custom_components.vestahome.connected_settings_policy.SettingsFence.claim",
            side_effect=LibraryError("synthetic_commit_failure"),
        ):
            with self.assertRaises((LibraryError, SharedSettingsError)):
                await self.register(page, operation=operation)
        self.assertEqual((await self.call())["snapshot"], initial["snapshot"])
        self.assertEqual((await private.read(live)).private_bytes(), before)
        self.assertIsNone(await self.call(op="board_settings_original", operation=operation))

    async def test_backup_hold_and_native_removal_prevent_registration(self):
        await self.setup_registration()
        page = await self.candidate()
        self.native.pop()
        with self.assertRaises((LibraryError, SharedSettingsError)):
            await self.register(page)
        self.library.board_configuration.backup_held = True
        try:
            with self.assertRaises((LibraryError, SharedSettingsError)):
                await self.candidate()
        finally:
            self.library.board_configuration.backup_held = False

    async def test_restart_reopens_both_members_and_original_without_registering_again(self):
        await self.setup_registration()
        page = await self.candidate()
        operation = str(uuid4())
        result = await self.register(page, operation=operation)
        await self.library.shared_settings.host.stop()
        await self.library.board_provisioning.host.stop()
        self.library.shared_settings = self.library.board_provisioning = None
        self.assertEqual(result, await self.call(op="board_settings_original", operation=operation))
        self.assertEqual((await self.candidate())["candidates"], [])

    async def test_strict_wire_rejects_native_ids_credentials_and_unconfirmed_execute(self):
        await self.setup_registration()
        page = await self.candidate()
        candidate = page["candidates"][0]
        fields = dict(
            operation=str(uuid4()),
            revision=page["revision"],
            board=candidate["profile"]["board"],
            review=candidate["review"],
            confirmed=True,
        )
        for extra in (
            dict(native="new-native"),
            dict(api_key="synthetic-key"),
            dict(actor="admin"),
        ):
            with self.assertRaises(LibraryError):
                await self.library.connected_library.request(
                    self.actors["controller"],
                    json.dumps(
                        dict(
                            version=2,
                            op="board_settings_register",
                            collection=page["collection"],
                            **fields,
                            **extra,
                        )
                    ),
                    live,
                )
        fields["confirmed"] = False
        with self.assertRaises(LibraryError):
            await self.call(op="board_settings_register", **fields)

    async def test_existing_private_credentials_and_receipts_are_preserved(self):
        initial = await self.setup_registration()
        host = self.library.board_provisioning.host
        board = initial["snapshot"]["boards"][0]["board"]
        await host.receive(
            str(uuid4()),
            "synthetic-owner",
            board,
            "local_api_key",
            "1",
            "synthetic-disposable-key",
            SimpleNamespace(claim=live, retire=live),
            live,
        )
        before = (await host.read(live)).document()
        await self.register(await self.candidate())
        after = (await host.read(live)).document()
        self.assertEqual(after["entries"], before["entries"])
        self.assertEqual(after["receipts"], before["receipts"])

    async def test_lost_reply_after_real_commit_is_recovered_without_another_write(self):
        from custom_components.vestahome import connected_board_registration as module

        await self.setup_registration()
        page = await self.candidate()
        operation = str(uuid4())
        committed = False
        original = module.register

        def commit(*args):
            nonlocal committed
            # The attached registry is the only private database opened for the commit.
            with patch.object(args[1], "_connect", side_effect=AssertionError("second open")):
                result = original(*args)
            committed = True
            return result

        def admission():
            if committed:
                raise LibraryError("synthetic_lost_reply")

        selected = page["candidates"][0]
        payload = json.dumps(
            dict(
                version=2,
                op="board_settings_register",
                collection=page["collection"],
                operation=operation,
                revision=page["revision"],
                board=selected["profile"]["board"],
                review=selected["review"],
                confirmed=True,
            )
        )
        with patch.object(module, "register", commit):
            with self.assertRaises((LibraryError, SharedSettingsError)):
                await self.library.connected_library.request(
                    self.actors["controller"], payload, admission
                )
        original_result = await self.call(op="board_settings_original", operation=operation)
        self.assertEqual(original_result["snapshot"]["revision"], "2")
        self.assertEqual(len(original_result["snapshot"]["boards"]), 2)
        self.assertEqual((await self.candidate())["candidates"], [])

    async def test_private_backup_retires_joint_commit_and_both_owners_admit_no_overlap(self):
        from custom_components.vestahome import connected_board_registration as module

        initial = await self.setup_registration()
        page = await self.candidate()
        started, release = threading.Event(), threading.Event()
        original = module.register

        def waiting(*args):
            started.set()
            if not release.wait(5):
                raise AssertionError("Synthetic worker release timed out")
            return original(*args)

        with patch.object(module, "register", waiting):
            action = asyncio.create_task(self.register(page))
            while not started.is_set():
                await asyncio.sleep(0.001)
            private = self.library.board_provisioning.host
            with self.assertRaisesRegex(SharedSettingsError, "shared_settings_busy"):
                await private.read(live)
            pause = asyncio.create_task(private.pause_for_backup())
            await asyncio.sleep(0)
            release.set()
            with self.assertRaises((LibraryError, SharedSettingsError)):
                await action
            await pause
            private.resume_after_backup()
        self.assertEqual((await self.call())["snapshot"], initial["snapshot"])
