"""Computer choices, denial and restored snapshots use isolated synthetic files."""

import asyncio
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch

from custom_components.vestahome import backup
from custom_components.vestahome.computer_host import KEY, Computers, execution_guard
from custom_components.vestahome.computer_policy import ComputerPolicyStore, allows
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_approvals import ApprovalError
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


def approve(value):
    value["computers"]["desktop"] = dict(
        user="user", token="token", approved=True, publishing=True, scheduling=True
    )


class ComputerPolicyTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "computers.json"
        self.store = ComputerPolicyStore(self.path)

    def test_role_read_checks_both_files_and_every_parent_without_skipping_ancestor_denial(self):
        from custom_components.vestahome import computer_policy

        with patch.object(computer_policy, "_plain", wraps=computer_policy._plain) as checked:
            self.store.read()
        expected = [call(self.path, directory=False), call(self.store.marker, directory=False)]
        expected.extend(call(parent, directory=True) for parent in self.path.parents)
        self.assertEqual(checked.call_args_list, expected)
        ancestor = self.path.parents[-1]

        def reject_ancestor(path, *, directory):
            if path == ancestor:
                raise ApprovalError()

        with (
            patch.object(computer_policy, "_plain", side_effect=reject_ancestor),
            self.assertRaises(ApprovalError),
        ):
            self.store.read()

    def test_default_auto_approval_is_false_and_no_client_access_is_invented(self):
        value = self.store.read()
        self.assertFalse(value["auto_approve"])
        self.assertFalse(allows(value, "token", "user"))
        self.assertFalse(self.path.exists())

    def test_permissions_are_independent_and_shared_access_has_no_toggle(self):
        value = self.store.change(0, approve)
        self.assertTrue(allows(value, "token", "user", "publishing"))
        value = self.store.change(
            1, lambda document: document["computers"]["desktop"].update(publishing=False)
        )
        self.assertFalse(allows(value, "token", "user", "publishing"))
        self.assertTrue(allows(value, "token", "user", "scheduling"))
        self.assertTrue(allows(value, "token", "user"))
        with self.assertRaises(ApprovalError):
            self.store.change(
                2, lambda document: document["computers"]["desktop"].update(shared_library=False)
            )
        self.assertEqual(self.store.read(), value)

    def test_restored_or_revoked_policy_blocks_every_computer_capability(self):
        value = self.store.change(0, approve)
        restored = self.store.change(1, lambda document: document.update(restore_pending=True))
        for capability in (None, "publishing", "scheduling"):
            self.assertFalse(allows(restored, "token", "user", capability))
        self.assertFalse(allows(value, "token", "forged-user"))
        self.assertFalse(allows(value, "other-token", "user"))

    def test_cas_and_registered_missing_or_corrupt_file_fail_closed(self):
        self.store.change(0, approve)
        with self.assertRaises(ApprovalError):
            self.store.change(0, approve)
        original = self.path.read_bytes()
        self.path.unlink()
        with self.assertRaises(ApprovalError):
            ComputerPolicyStore(self.path).read()
        self.path.write_bytes(original)
        self.path.write_text(json.dumps({"version": 2}), encoding="utf-8")
        with self.assertRaises(ApprovalError):
            self.store.read()

    def test_denied_precommit_never_publishes_a_policy_or_registration(self):
        def denied():
            raise ApprovalError()

        with self.assertRaises(ApprovalError):
            self.store.change(0, approve, denied)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.store.marker.exists())
        self.assertEqual(list(self.path.parent.iterdir()), [])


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

        hass = SimpleNamespace(
            data={},
            is_stopping=False,
            config=SimpleNamespace(path=lambda *parts: str(Path(root.name).joinpath(*parts))),
        )
        owner = Computers(
            hass,
            SimpleNamespace(
                service=SimpleNamespace(_call=call, _backup_call=call, async_pause_for_backup=pause)
            ),
        )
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
        await owner.change(0, approve)
        await backup.async_pre_backup(hass)
        participant.host.pause_for_backup.assert_awaited_once()
        private.host.pause_for_backup.assert_awaited_once()
        application.begin_backup.assert_called_once()
        captured = owner.store.path.read_bytes()
        self.assertTrue(json.loads(captured)["restore_pending"])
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
