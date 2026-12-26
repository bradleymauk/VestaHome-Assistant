"""Computer choices, denial and restored snapshots use isolated synthetic files."""

import asyncio
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch

from custom_components.vestahome import backup
from custom_components.vestahome.computer_host import KEY, Computers, execution_guard
from custom_components.vestahome.computer_policy import allows
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_approvals import ApprovalError
from tests.test_gateway_guarded_ledger import PollingWorkerLoop

GROUP = "11111111-1111-4111-8111-111111111111"


def approve(value):
    value["groups"][GROUP] = "User"
    value["computers"]["desktop"] = dict(user="user", token="token", approved=True, group=GROUP)


class ComputerPolicyTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "roles.sqlite3"
        self.store = ConnectedRoleStore(self.path)

    def change(self, expected, mutate):
        return self.store.change(expected, mutate, lambda: None)

    def test_role_read_checks_both_files_and_every_parent_without_skipping_ancestor_denial(self):
        from custom_components.vestahome import connected_role_rows

        plain = connected_role_rows._plain
        with patch.object(connected_role_rows, "_plain", wraps=plain) as checked:
            self.store.read()
        expected = [call(self.path, directory=False), call(self.store.marker, directory=False)]
        expected.extend(call(parent, directory=True) for parent in self.path.parents)
        for path_check in expected:
            self.assertIn(path_check, checked.call_args_list)
        ancestor = self.path.parents[-1]

        def reject_ancestor(path, *, directory):
            if path == ancestor:
                raise ApprovalError()
            return plain(path, directory=directory)

        with (
            patch.object(connected_role_rows, "_plain", side_effect=reject_ancestor),
            self.assertRaises(ApprovalError),
        ):
            self.store.read()

    def test_default_auto_approval_is_false_and_no_client_access_is_invented(self):
        value = self.store.read()
        self.assertFalse(value["auto_approve"])
        self.assertFalse(allows(value, "token", "user"))
        self.assertFalse(self.path.exists())

    def test_role_access_rejects_the_retired_per_computer_execution_flags(self):
        value = self.change(0, approve)
        self.assertTrue(allows(value, "token", "user", "publishing"))
        self.assertTrue(allows(value, "token", "user", "scheduling"))
        self.assertTrue(allows(value, "token", "user"))
        for field in ("publishing", "scheduling", "shared_library"):
            with self.assertRaises(ApprovalError):
                self.change(
                    1,
                    lambda document, field=field: document["computers"]["desktop"].update(
                        {field: False}
                    ),
                )
        self.assertFalse(allows(value | {"version": 1}, "token", "user"))
        self.assertEqual(self.store.read(), value)

    def test_restored_or_revoked_policy_blocks_every_computer_capability(self):
        value = self.change(0, approve)
        restored = self.change(1, lambda document: document.update(restore_pending=True))
        for capability in (None, "publishing", "scheduling"):
            self.assertFalse(allows(restored, "token", "user", capability))
        self.assertFalse(allows(value, "token", "forged-user"))
        self.assertFalse(allows(value, "other-token", "user"))

    def test_cas_and_registered_missing_or_corrupt_file_fail_closed(self):
        self.change(0, approve)
        with self.assertRaises(ApprovalError):
            self.change(0, approve)
        original = self.path.read_bytes()
        self.path.unlink()
        with self.assertRaises(ApprovalError):
            ConnectedRoleStore(self.path).read()
        self.path.write_bytes(original)
        self.path.write_bytes(b"not sqlite")
        with self.assertRaises(ApprovalError):
            self.store.read()

    def test_denied_precommit_never_publishes_a_policy_or_registration(self):
        def denied():
            raise ApprovalError()

        with self.assertRaises(ApprovalError):
            self.store.change(0, approve, denied)
        self.assertFalse(self.store.marker.exists())
        self.assertEqual(self.path.read_bytes(), b"")
        with self.assertRaises(ApprovalError):
            ConnectedRoleStore(self.path).read()

    def test_descriptor_closes_when_role_reservation_stream_cannot_open(self):
        captured = []

        def denied(descriptor, _mode):
            captured.append(descriptor)
            raise OSError("synthetic stream failure")

        with (
            patch("custom_components.vestahome.connected_role_rows.os.fdopen", side_effect=denied),
            self.assertRaises(OSError),
        ):
            self.change(0, approve)
        self.assertEqual(len(captured), 1)
        with self.assertRaises(OSError):
            os.fstat(captured[0])
        self.assertFalse(self.store.marker.exists())


class ComputerBackupTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_backup_copy_is_armed_but_live_copy_is_disarmed(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        worker = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(worker.shutdown)

        async def call(method, *args):
            future = worker.submit(method, *args)
            while not future.done():
                await asyncio.sleep(0.001)
            return future.result()

        async def pause():
            return None

        from contextlib import nullcontext

        hass = SimpleNamespace(
            data={},
            is_stopping=False,
            config=SimpleNamespace(path=lambda *parts: str(Path(root.name).joinpath(*parts))),
        )
        store = ConnectedRoleStore(Path(root.name) / "roles.sqlite3")
        await call(store.change, 0, lambda _: None, lambda: None)
        owner = Computers(
            hass,
            SimpleNamespace(
                connected_library=SimpleNamespace(
                    _call=call, authority=SimpleNamespace(store=store)
                ),
                service=SimpleNamespace(
                    _call=call,
                    _backup_call=call,
                    publication_backup_barrier=nullcontext,
                    async_pause_for_backup=pause,
                ),
            ),
        )
        # Exercise the actual role store using the backup owner branch without
        # an additional Library participant in this synthetic fixture.
        owner.library.connected_library = None
        from unittest.mock import AsyncMock, Mock

        participant = SimpleNamespace(
            host=SimpleNamespace(pause_for_backup=AsyncMock(), resume_after_backup=Mock())
        )
        owner.library.shared_settings = participant
        private = SimpleNamespace(
            host=SimpleNamespace(pause_for_backup=AsyncMock(), resume_after_backup=Mock())
        )
        owner.library.board_provisioning = private
        application = SimpleNamespace(begin_backup=Mock(), end_backup=Mock())
        owner.library.board_configuration = application
        hass.data[KEY] = owner
        await owner.load()
        await owner.approved("desktop", SimpleNamespace(user_id="user", token_id="token"))
        await backup.async_pre_backup(hass)
        participant.host.pause_for_backup.assert_awaited_once()
        private.host.pause_for_backup.assert_awaited_once()
        application.begin_backup.assert_called_once()
        captured = owner.store.path.read_bytes()
        self.assertTrue((await call(store.read))["restore_pending"])
        await backup.async_post_backup(hass)
        participant.host.resume_after_backup.assert_called_once()
        private.host.resume_after_backup.assert_called_once()
        application.end_backup.assert_called_once()
        self.assertFalse(owner.snapshot["restore_pending"])
        self.assertTrue(allows(owner.snapshot, "token", "user", "publishing"))
        # Restore the actual captured bytes, not a synthetic flag injected into cache.
        owner.store.path.write_bytes(captured)
        await owner.load()
        self.assertFalse(allows(owner.snapshot, "token", "user"))
        user = SimpleNamespace(id="user", is_admin=True, is_active=True)
        token = SimpleNamespace(token_type="long_lived_access_token", user=user)
        hass.auth = SimpleNamespace(async_get_refresh_token=lambda _: token)
        connection = SimpleNamespace(user=user, refresh_token_id="token")
        with self.assertRaises(LibraryError):
            execution_guard(hass, connection, "publishing")
