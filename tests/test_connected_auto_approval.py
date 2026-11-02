"""Real guarded pairing with disposable role authority and synthetic HA accounts."""

import json
import unittest
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from custom_components.vestahome.computer_host import KEY, Computers
from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from tests import test_computer_auto_approval as legacy
from tests import test_gateway_management as fixture


class ConnectedAutoApprovalTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.ManagementTests.loop_factory
    make_store = fixture.ManagementTests.make_store
    make_host = fixture.ManagementTests.make_host
    capture = fixture.guarded.GuardedLedgerTests.capture
    commit = fixture.guarded.GuardedLedgerTests.commit
    bind = fixture.ManagementTests.bind
    pause = fixture.ManagementTests.pause
    worker_wait = fixture.ManagementTests.worker_wait

    async def asyncSetUp(self):
        await fixture.ManagementTests.asyncSetUp(self)
        directory = self.root / "role-auto"
        directory.mkdir()
        catalog = fixture.Path("custom_components/vestahome/graphic-catalog-v1.json").read_text(
            encoding="utf-8"
        )
        repository = ConnectedLibraryRepository(directory / "library.sqlite3", catalog)
        await self.execute(repository.create_fresh)
        roles = ConnectedRoleStore(directory / "roles.json")
        await self.execute(partial(roles.change, 0, lambda _value: None, lambda: None))
        self.library = LibraryHost(InstallationRepository(repository.database._path), self.execute)
        await self.library.async_start()
        await self.library.async_attach_existing_connected(lambda: None)
        self.computers = self.hass.data[KEY] = Computers(self.hass, self.library)
        self.manager.computers = self.computers
        await self.computers.load()
        self.actor = ServerActor(None, self.user.id, self.browser_token.id, True)
        await self.send("computer_auto", revision="1", enabled=True, confirmed=True)

    async def asyncTearDown(self):
        await self.library.async_stop(None)
        await fixture.ManagementTests.asyncTearDown(self)

    async def send(self, op, **values):
        values.setdefault("operation", str(uuid4()))
        result = await self.library.connected_library.request(
            self.actor, json.dumps(dict(version=2, op=op, **values)), lambda: None
        )
        return json.loads(result)["result"]

    async def test_fresh_pairing_creates_approved_user_without_link_or_execution_flags(self):
        await self.computers.auto_approve(self.manager, self.stage)
        self.assertIsNone(self.manager.pending)
        self.assertEqual(len((await self.execute(self.host.ledger.load)).approvals.rows), 1)
        row = self.computers.snapshot["computers"][self.request.client]
        self.assertEqual(set(row), {"user", "token", "group", "approved"})
        self.assertTrue(row["approved"])
        self.assertEqual(self.computers.snapshot["groups"][row["group"]], "User")
        reopened = await self.execute(ConnectedRoleStore(self.computers.store.path).read)
        self.assertTrue(reopened["auto_approve"])

    test_revoked_granting_browser_cannot_approve = (
        legacy.ComputerAutoApprovalTests.test_revoked_granting_browser_cannot_approve_new_computer
    )

    async def test_existing_revoked_computer_is_not_approved(self):
        await self.computers.approved(self.request.client, self.principal)
        await self.computers.change(
            3, lambda value: value["computers"][self.request.client].update(approved=False)
        )
        await self.computers.auto_approve(self.manager, self.stage)
        self.assertEqual((await self.execute(self.host.ledger.load)).approvals.rows, ())
        self.assertFalse(self.computers.snapshot["computers"][self.request.client]["approved"])

    async def test_downgraded_or_inactive_granting_admin_cannot_approve(self):
        admin = SimpleNamespace(id=self.user.id, is_admin=False, is_active=True)
        self.browser_token.user = admin
        with patch.object(self.auth, "async_get_user", AsyncMock(return_value=admin)):
            with self.assertRaises(ApprovalError):
                await self.computers.auto_approve(self.manager, self.stage)
            admin.is_admin, admin.is_active = True, False
            with self.assertRaises(ApprovalError):
                await self.computers.auto_approve(self.manager, self.stage)
        self.assertEqual((await self.execute(self.host.ledger.load)).approvals.rows, ())

    async def test_disable_preserves_access_and_original_lookup_does_not_reenable(self):
        await self.computers.auto_approve(self.manager, self.stage)
        before = self.computers.snapshot
        operation = str(uuid4())
        receipt = await self.send(
            "computer_auto",
            operation=operation,
            revision=str(before["revision"]),
            enabled=False,
            confirmed=True,
        )
        self.assertEqual(receipt, await self.send("computer_auto_original", operation=operation))
        self.assertFalse(self.computers.snapshot["auto_approve"])
        self.assertEqual(before["computers"], self.computers.snapshot["computers"])
        self.assertIsNone(self.computers.snapshot["auto_approval"]["token"])

    async def test_confirmation_cas_and_actor_must_match_and_status_hides_consent_identity(self):
        operation = str(uuid4())
        for changes in (dict(confirmed=False), dict(revision="1"), dict(enabled="false")):
            fields = dict(revision="2", enabled=False, confirmed=True) | changes
            with self.assertRaises(LibraryError):
                await self.send("computer_auto", operation=operation, **fields)
        self.assertTrue(self.computers.snapshot["auto_approve"])
        status = json.loads(
            await self.library.connected_library.request(
                self.actor, '{"version":2,"op":"computer_status"}', lambda: None
            )
        )["result"]
        self.assertTrue(status["auto_approve"])
        self.assertNotIn("auto_approval", status)
        self.assertNotIn(self.browser_token.id, json.dumps(status))

    async def test_restore_hold_blocks_auto_enrollment_and_never_copies_legacy_consent(self):
        await self.computers.change(2, lambda value: value.update(restore_pending=True))
        await self.computers.auto_approve(self.manager, self.stage)
        self.assertEqual((await self.execute(self.host.ledger.load)).approvals.rows, ())
        self.assertEqual(self.computers.snapshot["computers"], {})

    async def test_original_is_actor_bound_and_does_not_accept_a_changed_proposal(self):
        operation = str(uuid4())
        fields = dict(operation=operation, revision="2", enabled=False, confirmed=True)
        receipt = await self.send("computer_auto", **fields)
        self.assertEqual(receipt, await self.send("computer_auto", **fields))
        with self.assertRaises(LibraryError):
            await self.send("computer_auto", **(fields | dict(enabled=True)))
        self.actor = ServerActor(None, self.user.id, "other-browser", True)
        with self.assertRaises(LibraryError):
            await self.send("computer_auto_original", operation=operation)
        self.assertFalse(self.computers.snapshot["auto_approve"])

    async def test_consent_disabled_while_pairing_snapshot_is_read_cannot_commit(self):
        snapshot = self.host.snapshot

        async def disable(principal):
            result = await snapshot(principal)
            await self.send("computer_auto", revision="2", enabled=False, confirmed=True)
            return result

        with patch.object(self.host, "snapshot", disable):
            with self.assertRaises(ApprovalError):
                await self.computers.auto_approve(self.manager, self.stage)
        self.assertEqual((await self.execute(self.host.ledger.load)).approvals.rows, ())
        self.assertEqual(self.computers.snapshot["computers"], {})

    async def test_revoke_after_ledger_commit_blocks_role_enrollment_and_holds_uncertain_pairing(
        self,
    ):
        approved = self.computers.approved

        async def revoke(client, principal, **values):
            self.auth.revoke_token(self.browser_token.id)
            return await approved(client, principal, **values)

        with patch.object(self.computers, "approved", revoke):
            with self.assertRaises(LibraryError):
                await self.computers.auto_approve(self.manager, self.stage)
        self.assertEqual(len((await self.execute(self.host.ledger.load)).approvals.rows), 1)
        self.assertEqual(self.manager.pending.state, "uncertain")
        await self.computers.load()
        self.assertEqual(self.computers.snapshot["computers"], {})
        with self.assertRaises(ApprovalError):
            await self.computers.auto_approve(self.manager, self.stage)

    async def test_computer_actor_cannot_enable_standing_consent(self):
        await self.computers.approved(self.request.client, self.principal)
        self.actor = ServerActor(
            self.request.client, self.principal.user_id, self.principal.token_id
        )
        with self.assertRaises(LibraryError):
            await self.send("computer_auto", revision="3", enabled=False, confirmed=True)
        self.assertTrue(self.computers.snapshot["auto_approve"])

    async def test_presentation_writer_cannot_replace_consent(self):
        def replace(value):
            value["auto_approval"]["token"] = "different-browser"

        before = self.computers.store.path.read_bytes()
        with self.assertRaises(ApprovalError):
            await self.execute(
                partial(self.computers.store.change_presentation, 2, replace, lambda: None)
            )
        self.assertEqual(before, self.computers.store.path.read_bytes())

    async def test_receipt_capacity_reserves_disabling_without_discarding_originals(self):
        def fill(value):
            originals = value["auto_approval"]["originals"]
            original = next(iter(originals.values()))
            for _ in range(254):
                originals[str(uuid4())] = dict(original)

        await self.computers.change(2, fill)
        await self.send("computer_auto", revision="3", enabled=False, confirmed=True)
        self.assertEqual(len(self.computers.snapshot["auto_approval"]["originals"]), 256)
        with self.assertRaises(LibraryError):
            await self.send("computer_auto", revision="4", enabled=True, confirmed=True)
        self.assertFalse(self.computers.snapshot["auto_approve"])

    async def test_restored_copy_disables_consent_and_retains_originals(self):
        from custom_components.vestahome.connected_role_backup import hold_restored

        original = dict(self.computers.snapshot["auto_approval"]["originals"])
        await self.execute(partial(hold_restored, self.computers.store.path.parent))
        await self.computers.load()
        self.assertTrue(self.computers.snapshot["restore_pending"])
        self.assertFalse(self.computers.snapshot["auto_approve"])
        self.assertEqual(original, self.computers.snapshot["auto_approval"]["originals"])

    async def test_null_consent_is_not_a_valid_absent_grant(self):
        before = self.computers.store.path.read_bytes()
        with self.assertRaises(LibraryError):
            await self.computers.change(
                2, lambda value: value.update(auto_approve=False, auto_approval=None)
            )
        self.assertEqual(before, self.computers.store.path.read_bytes())
