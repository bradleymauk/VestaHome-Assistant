"""Publish Now must not borrow a future occurrence's automatic approval."""

import asyncio
import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.rotation_execution import RunStatus
from custom_components.vestahome.domain.rotations import TICKS_PER_MINUTE, BoardRotation
from custom_components.vestahome.schedule_store import ScheduleStore
from tests import role_fixture
from tests import test_connected_playground_execution as playground
from tests import test_connected_scheduling as schedules
from tests import test_rotation_publication as rotations
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_scheduling import definition, request
from tests.test_shared_settings import BOARD


class ScheduleConsentTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = rotations.RotationPublicationTests.asyncSetUp
    worker = schedules.ConnectedScheduleTests.worker
    send = schedules.ConnectedScheduleTests.send
    enable_quiet = schedules.ConnectedScheduleTests.enable_quiet
    physical_note = rotations.RotationPublicationTests.physical_note
    rotation = rotations.RotationPublicationTests.rotation
    api = rotations.RotationPublicationTests.api
    prepare_rotation = rotations.RotationPublicationTests.prepare_rotation
    execute_rotation = rotations.RotationPublicationTests.execute_rotation
    virtual = playground.ConnectedPlaygroundExecutionTests.virtual

    async def schedule(self, content, *, approved, actor="admin", target=BOARD):
        self.library.connected_rotations.clock = lambda: self.now
        if approved:
            await self.enable_quiet()
        rotation = isinstance(content, BoardRotation)
        change = request(
            self.snapshot,
            id=str(uuid4()),
            definition=definition(target=target) | {"message": encode(content)},
        )
        page = await self.send(
            actor,
            "schedule_rotation_change" if rotation else "schedule_change",
            change=change,
            private=rotation,
            confirmed=approved,
        )
        self.assertEqual(page["entries"][0]["quiet_approved"], approved)
        if not approved:
            await self.enable_quiet()

    async def publish(self, *, override=False, confirmed=False, actor="admin"):
        state = await self.worker(self.store.snapshot)
        row = state["entries"][0]
        change = request(
            state,
            "publish_now",
            id=row["id"],
            revision=row["revision"],
            override_quiet=override,
            confirm=True,
        )
        await self.send(actor, "schedule_change", change=change, private=False, confirmed=confirmed)
        return dict(store_id=state["store_id"], operation=change["request_id"])

    async def assert_original(self, operation, outcome, actor="admin"):
        receipt = await self.send(actor, "schedule_original", **operation)
        self.assertEqual(receipt["outcome"], outcome)
        self.assertEqual(receipt["operation_id"], operation["operation"])

    async def check_manual(self, content, *, approved):
        await self.schedule(content, approved=approved)
        host = self.library.connected_rotations
        ticks = [0]
        host.runtime.clock = lambda: ticks[0]
        with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
            await self.publish(override=True)
        blocked = await self.publish()
        second = await self.publish(confirmed=True)
        self.assertEqual(self.sends, [])
        for operation in (blocked, second):
            await self.assert_original(operation, "blocked")
        state = await self.worker(self.store.snapshot)
        self.assertEqual(state["entries"][0]["state"], "active")
        confirmed = await self.publish(override=True, confirmed=True)
        self.assertEqual(len(self.sends), 1)
        if isinstance(content, BoardRotation):
            ticks[0] = 5 * TICKS_PER_MINUTE
            await host.tick()
            run = await host.call(host.store.original, UUID(confirmed["operation"]))
            self.assertEqual(run.status, RunStatus.BLOCKED)
        self.library.service._schedules = ScheduleStore(self.store.path)
        await self.assert_original(blocked, "blocked")
        await self.assert_original(confirmed, "published")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.assert_original(confirmed, "published", actor="alice")
        self.assertEqual(len(self.sends), 1)

    async def test_flagship_manual_does_not_inherit_automatic_approval(self):
        await self.check_manual(LogicalMessage.blank(), approved=True)

    async def test_note_manual_does_not_inherit_automatic_approval(self):
        await self.physical_note()
        await self.check_manual(NoteMessage.blank(), approved=True)

    async def test_flagship_rotation_first_slot_requires_its_own_consent(self):
        rotation, _, _ = await self.rotation("admin")
        await self.check_manual(rotation, approved=True)

    async def test_note_rotation_accepts_fresh_consent_without_automatic_approval(self):
        await self.check_manual(await self.physical_note(), approved=False)

    async def test_blocked_manual_preserves_exact_automatic_rotation_approval(self):
        await self.schedule(await self.physical_note(), approved=True)
        blocked = await self.publish()
        self.assertEqual(self.sends, [])
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        await self.library.scheduler.tick()
        await self.assert_original(blocked, "blocked")
        self.assertEqual(self.sends, [NoteMessage.blank()])

    async def test_manual_user_cannot_override_even_with_confirmation(self):
        await self.schedule(LogicalMessage.blank(), approved=False, actor="alice")
        with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
            await self.publish(override=True, confirmed=True, actor="alice")
        await self.assert_original(await self.publish(actor="alice"), "blocked", actor="alice")
        self.assertEqual(self.sends, [])

    async def test_prepared_rotation_requires_live_confirmation_and_permit(self):
        await self.enable_quiet()
        context = self.library.connected_rotations.publications.context
        ticks = [0]
        context.timer = lambda: ticks[0]
        first = await self.prepare_rotation("admin")
        self.assertTrue(first["quiet_blocked"])
        with self.assertRaisesRegex(LibraryError, "publication_confirmation_required"):
            await self.execute_rotation(first, "admin")
        ticks[0] = 31
        expired = await self.execute_rotation(first, "admin", True)
        self.assertEqual(expired["state"], "expired")
        self.assertEqual(self.sends, [])
        second = await self.prepare_rotation("admin")
        published = await self.execute_rotation(second, "admin", True)
        self.assertEqual(published["state"], "running")
        self.assertEqual(await self.execute_rotation(second, "admin", True), published)
        self.assertEqual(len(self.sends), 1)

    async def test_connected_virtual_target_keeps_shared_manual_policy(self):
        await self.virtual()
        await self.schedule(LogicalMessage.blank(), approved=True, target=self.descriptor.identity)
        await self.assert_original(await self.publish(), "blocked")
        self.assertEqual((await self.library.service.async_get_playground()).revision, 0)
        await self.assert_original(await self.publish(override=True, confirmed=True), "published")
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        self.assertEqual(self.sends, [])

    async def hold_publication(self, change, *, override=True):
        entered, release = asyncio.Event(), asyncio.Event()

        async def hold():
            entered.set()
            await release.wait()

        self.before_send = hold
        pending = asyncio.create_task(self.publish(override=override, confirmed=override))
        try:
            async with asyncio.timeout(10):
                await entered.wait()
            change()
        finally:
            release.set()
            self.before_send = None
        await self.assert_original(await pending, "blocked")
        self.assertEqual(self.sends, [])
        self.assertEqual((await self.worker(self.store.snapshot))["entries"][0]["state"], "active")

    async def test_held_manual_crossing_into_quiet_cannot_borrow_automatic_approval(self):
        await self.schedule(LogicalMessage.blank(), approved=True)
        quiet = self.now
        self.now = quiet.replace(hour=23, minute=59) - timedelta(days=1)
        await self.hold_publication(lambda: setattr(self, "now", quiet), override=False)

    async def test_role_revocation_after_confirmation_blocks_manual_rotation(self):
        await self.schedule(await self.physical_note(), approved=True)

        def demote():
            roles = self.roles.read()
            role_fixture.set_role(
                self.roles,
                roles["revision"],
                roles["computers"]["admin"]["group"],
                "User",
                before_commit=live,
            )

        async def revoke():
            await self.worker(demote)

        self.before_send = revoke
        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
            await self.publish(override=True, confirmed=True)
        state = await self.worker(self.store.snapshot)
        operation = dict(store_id=state["store_id"], operation=state["receipts"][-1]["id"])
        await self.assert_original(operation, "blocked")
        self.assertEqual(state["entries"][0]["state"], "active")
        self.assertEqual(self.sends, [])

    async def test_edit_after_review_retires_consent_and_automatic_definition(self):
        await self.schedule(LogicalMessage.blank(), approved=True)
        scheduler = self.library.scheduler
        publish_now = scheduler.publish_now

        async def edit(command, *, admission, review):
            # The connected host hands the typed review to the claim owner.
            # ScheduleRuntime.manual is the native wire adapter only.
            reviewed = review.entry
            self.assertEqual(
                (command["id"], command["revision"]), (reviewed["id"], reviewed["revision"])
            )
            state = await self.worker(self.store.snapshot)
            change = request(
                state,
                "edit",
                id=state["entries"][0]["id"],
                definition=definition(target=BOARD, local="2026-10-19T23:59"),
            )
            page = await self.send(
                "admin", "schedule_change", change=change, private=False, confirmed=False
            )
            self.assertFalse(page["entries"][0]["quiet_approved"])
            self.assertGreater(page["entries"][0]["revision"], command["revision"])
            return await publish_now(command, admission=admission, review=review)

        with (
            patch.object(scheduler, "publish_now", edit),
            self.assertRaisesRegex(LibraryError, "stale_schedules"),
        ):
            await self.publish(override=True, confirmed=True)
        await self.assert_original(await self.publish(), "blocked")
        self.assertEqual(self.sends, [])

    async def test_policy_change_after_confirmation_blocks_manual_board(self):
        await self.schedule(LogicalMessage.blank(), approved=True)
        settings = self.library.shared_settings.host
        await self.hold_publication(
            lambda: setattr(settings, "execution_epoch", settings.execution_epoch + 1)
        )

    async def test_policy_change_before_claim_cannot_refresh_manual_confirmation(self):
        await self.schedule(LogicalMessage.blank(), approved=True)
        host = self.library.connected_schedules
        manual = host.manual

        async def change_before_claim(*args, **kwargs):
            self.library.shared_settings.host.execution_epoch += 1
            return await manual(*args, **kwargs)

        with (
            patch.object(host, "manual", change_before_claim),
            self.assertRaisesRegex(LibraryError, "target_unavailable|connected_policy_changed"),
        ):
            await self.publish(override=True, confirmed=True)
        self.assertEqual(self.sends, [])
        self.assertEqual((await self.worker(self.store.snapshot))["entries"][0]["revision"], 1)
