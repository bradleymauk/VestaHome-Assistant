"""Standing consent uses the actual guarded ledger and live synthetic HA admin."""

import unittest

from custom_components.vestahome.computer_host import KEY, Computers
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from tests import test_gateway_management as fixture


class ComputerAutoApprovalTests(unittest.IsolatedAsyncioTestCase):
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
        from types import SimpleNamespace

        self.hass.config = SimpleNamespace(path=lambda *parts: str(self.root.joinpath(*parts)))
        self.library = LibraryHost(
            InstallationRepository(self.root / "auto" / "library.sqlite3"), self.execute
        )
        await self.library.async_start()
        self.computers = self.hass.data[KEY] = Computers(self.hass, self.library)
        self.manager.computers = self.computers
        await self.computers.load()
        await self.computers.change(
            0,
            lambda value: value.update(
                auto_approve=True, approver_user=self.user.id, approver_token=self.browser_token.id
            ),
        )

    async def asyncTearDown(self):
        await self.library.async_stop(None)
        await fixture.ManagementTests.asyncTearDown(self)

    async def test_standing_admin_consent_commits_actual_pairing_and_default_choices(self):
        await self.computers.auto_approve(self.manager, self.stage)
        self.assertIsNone(self.manager.pending)
        ledger = await self.execute(self.host.ledger.load)
        self.assertEqual(len(ledger.approvals.rows), 1)
        row = self.computers.snapshot["computers"][self.request.client]
        self.assertTrue(row["approved"])
        self.assertTrue(row["publishing"])
        self.assertTrue(row["scheduling"])

    async def test_revoked_granting_browser_cannot_approve_new_computer(self):
        self.auth.revoke_token(self.browser_token.id)
        with self.assertRaises(ApprovalError):
            await self.computers.auto_approve(self.manager, self.stage)
        self.assertEqual((await self.execute(self.host.ledger.load)).approvals.rows, ())
        self.assertEqual(self.computers.snapshot["computers"], {})

    async def test_previously_revoked_computer_is_never_automatically_reapproved(self):
        await self.computers.approved(self.request.client, self.principal)
        await self.computers.change(
            2, lambda value: value["computers"][self.request.client].update(approved=False)
        )
        await self.computers.auto_approve(self.manager, self.stage)
        self.assertEqual((await self.execute(self.host.ledger.load)).approvals.rows, ())
        self.assertFalse(self.computers.snapshot["computers"][self.request.client]["approved"])
