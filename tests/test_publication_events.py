"""Metadata-only event hooks through actual publishers; no HA/socket/data access."""

import asyncio
import json
import sys
import unittest
from datetime import timedelta
from types import SimpleNamespace as NS
from unittest.mock import patch
from uuid import UUID, uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import (
    LogicalMessage,
    MessageFormatError,
    NoteMessage,
)
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.errors import (
    DeliveryUncertain,
    InvalidAuth,
    LocalApiError,
    OperationBusy,
)
from custom_components.vestahome.publication_events import PublicationEvents, operation, published
from tests import test_connected_playground_publication as virtual_tests
from tests import test_connected_publication as connected_tests
from tests import test_publish_action_adapters as adapter_tests
from tests import test_scheduling as schedule_tests
from tests.test_animation_player import SocketFreeTestLoop


def assert_payload(test, event, *, virtual=False, entry="physical"):
    kind, data = event
    test.assertIn(
        kind, {"vestahome_published", "vestahome_publish_failed", "vestahome_publish_blocked"}
    )
    test.assertEqual(set(data), {"version", "entry_id", "publication_id", "virtual"})
    test.assertEqual((data["version"], data["entry_id"], data["virtual"]), (1, entry, virtual))
    test.assertEqual(UUID(data["publication_id"]).version, 4)
    test.assertNotIn("PRIVATE", json.dumps(data))
    test.assertNotIn("hardware-id", json.dumps(data))


class PhysicalPublicationEventTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop
    drain = adapter_tests.PublishActionAdapterTests.drain

    async def asyncSetUp(self):
        await adapter_tests.PublishActionAdapterTests.asyncSetUp(self)
        self.events = []
        self.hass.bus = NS(
            async_fire=lambda kind, data, **_options: self.events.append((kind, data))
        )

    def coordinator(self, send=None):
        target = adapter_tests.PublishActionAdapterTests.coordinator(self, send)
        target._library_owner = None
        target.publication_events = PublicationEvents(self.hass, "physical")
        return target

    async def test_nested_real_publisher_emits_once_at_ack_and_readback_adds_nothing(self):
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            with self.subTest(product=product):
                self.events.clear()
                self.sends = 0
                target = self.coordinator()
                target.product = product
                await target.async_publish(frame)
                await self.drain(target)
                self.assertEqual(target.publish_status, PublishStatus.ACKNOWLEDGED)
                self.assertEqual(self.sends, 1)
                self.assertEqual([kind for kind, _ in self.events], ["vestahome_published"])
                assert_payload(self, self.events[0])

    async def test_websocket_auth_and_validation_precede_event_attempts(self):
        for mode in (
            "denied",
            "invalid_message",
            "invalid_options",
            "unknown_field",
            "quiet",
            "shared_unavailable",
            "send",
        ):
            with self.subTest(mode=mode):
                self.events.clear()
                self.hass.data.clear()
                target = self.coordinator()
                loaded = object()
                entry = NS(runtime_data=target, state=loaded)
                self.hass.config_entries = NS(async_get_entry=lambda _, entry=entry: entry)
                errors, results = [], []
                connection = NS(
                    user=NS(is_admin=True, id="PRIVATE-USER"),
                    send_error=lambda *args, errors=errors: errors.append(args),
                    send_result=lambda *args, results=results: results.append(args),
                )

                def execution_guard(*_args, mode=mode):
                    if mode == "denied":
                        raise LibraryError("unauthorized")
                    return lambda: None

                async def policy(*_args, mode=mode, **_options):
                    if mode == "quiet":
                        raise LibraryError("quiet_hours")
                    return lambda: None

                self.hass.data["event_test_owner"] = NS(
                    service=await adapter_tests.native_store(self, target)
                    if mode == "send"
                    else None,
                    scheduler=NS(publication_guard=policy),
                    connected_rotations=None,
                    connected_required=mode == "shared_unavailable",
                )
                options = {"strategy", "step_interval_ms", "step_size"}
                adapter = adapter_tests.production_body(
                    adapter_tests.ROOT / "websocket.py",
                    "websocket_send",
                    dict(
                        __package__="custom_components.vestahome",
                        asyncio=asyncio,
                        LibraryError=LibraryError,
                        LocalApiError=LocalApiError,
                        LogicalMessage=LogicalMessage,
                        MessageFormatError=MessageFormatError,
                        ConfigEntryState=NS(LOADED=loaded),
                        _OPTIONS=options,
                        _FIELDS={"id", "type", "entry_id", "message", "quiet_override", *options},
                        _request_board=lambda *_args, entry=entry, target=target: (entry, target),
                        _loaded_board=lambda *_args, entry=entry, target=target: (entry, target),
                    ),
                )
                message = dict(
                    id=1,
                    type="vestahome/send",
                    operation=str(uuid4()),
                    entry_id="physical",
                    message=LogicalMessage.blank().to_json(),
                )
                if mode == "invalid_message":
                    message["message"] = "PRIVATE NOT JSON"
                elif mode == "invalid_options":
                    message["strategy"] = "PRIVATE INVALID"
                elif mode == "unknown_field":
                    message["secret"] = "PRIVATE"
                with patch.dict(
                    sys.modules,
                    {
                        "custom_components.vestahome.computer_host": NS(
                            execution_guard=execution_guard
                        ),
                        "custom_components.vestahome.library_host": NS(DATA_KEY="event_test_owner"),
                    },
                ):
                    await adapter(self.hass, connection, message)
                await self.drain(target)
                expected = {
                    "quiet": "vestahome_publish_blocked",
                    "send": "vestahome_published",
                }.get(mode)
                self.assertEqual([kind for kind, _ in self.events], [expected] if expected else [])
                self.assertEqual(bool(results), mode == "send")
                self.assertEqual(bool(errors), mode != "send")
                if mode == "shared_unavailable":
                    self.assertEqual(errors[0][1], "connected_policy_required")

    async def test_definite_provider_rejection_has_one_failed_event(self):
        for error in (LocalApiError(), InvalidAuth()):
            self.events.clear()

            async def rejected(*_args, _error=error, **_options):
                raise _error

            target = self.coordinator(rejected)
            with self.assertRaises(type(error)):
                await target.async_publish(LogicalMessage.blank())
            self.assertEqual([kind for kind, _ in self.events], ["vestahome_publish_failed"])
            assert_payload(self, self.events[0])

    async def test_unknown_provider_outcomes_emit_no_false_failure(self):
        for error in (
            DeliveryUncertain(),
            TimeoutError(),
            asyncio.CancelledError(),
            OSError("PRIVATE"),
        ):

            async def unknown(*_args, _error=error, **_options):
                raise _error

            with self.assertRaises(type(error)):
                await self.coordinator(unknown).async_publish(LogicalMessage.blank())
        self.assertEqual(self.events, [])

    async def test_authorized_policy_block_and_busy_emit_before_dispatch(self):
        def blocked():
            raise LibraryError("quiet_hours")

        target = self.coordinator()
        with self.assertRaises(LibraryError):
            await target.async_publish(LogicalMessage.blank(), admission=blocked)
        target._publishing = True
        with self.assertRaises(OperationBusy):
            await target.async_publish(LogicalMessage.blank())
        self.assertEqual(self.sends, 0)
        self.assertEqual([kind for kind, _ in self.events], ["vestahome_publish_blocked"] * 2)
        self.assertNotEqual(
            self.events[0][1]["publication_id"], self.events[1][1]["publication_id"]
        )

    async def test_unauthorized_and_malformed_attempts_emit_nothing(self):
        def denied():
            raise LibraryError("connected_unauthorized")

        target = self.coordinator()
        with self.assertRaises(LibraryError):
            await target.async_publish(LogicalMessage.blank(), admission=denied)
        with self.assertRaises(LocalApiError):
            await target.async_publish(LogicalMessage.blank(), strategy="PRIVATE INVALID STRATEGY")
        self.assertEqual(self.events, [])
        self.assertEqual(self.sends, 0)

    async def test_post_ack_script_failure_cannot_emit_failed_publication(self):
        async def failed_action():
            raise RuntimeError("PRIVATE ACTION")

        self.hass.services.callback = failed_action
        target = self.coordinator()
        await target.async_publish(LogicalMessage.blank())
        await self.drain(target)
        self.assertEqual(self.host.snapshot()["boards"][0]["outcome"], "failed")
        self.assertEqual([kind for kind, _ in self.events], ["vestahome_published"])

    async def test_bus_failure_preserves_ack_and_is_payload_free(self):
        def failed_bus(*_args):
            raise RuntimeError("PRIVATE EVENT EXCEPTION")

        self.hass.bus.async_fire = failed_bus
        target = self.coordinator()
        with self.assertLogs("custom_components.vestahome.publication_events", "ERROR") as logs:
            await target.async_publish(LogicalMessage.blank())
        await self.drain(target)
        self.assertEqual(target.publish_status, PublishStatus.ACKNOWLEDGED)
        self.assertEqual(self.sends, 1)
        self.assertNotIn("PRIVATE", "".join(logs.output))

    async def test_rotation_slot_uses_real_ack_without_private_rotation_ids(self):
        await adapter_tests.PublishActionAdapterTests.test_rotation_member_metadata_reaches_the_normal_ack_hook(
            self, before_confirm=lambda: self.assertEqual(self.events, [])
        )
        self.assertEqual([kind for kind, _ in self.events], ["vestahome_published"])
        assert_payload(self, self.events[0])

    async def test_trusted_action_service_emits_for_sends_not_denied_context(self):
        await adapter_tests.PublishActionAdapterTests.test_action_origin_service_uses_real_publisher_without_recursive_action(
            self
        )
        self.assertEqual([kind for kind, _ in self.events], ["vestahome_published"] * 2)
        for event in self.events:
            assert_payload(self, event)

    async def test_terminal_attempt_is_not_inherited_by_a_later_explicit_send(self):
        target = self.coordinator()
        with operation(target):
            published(target)
            published(target)
            await target.async_publish(LogicalMessage.blank())
        await self.drain(target)
        self.assertEqual(len(self.events), 2)
        self.assertNotEqual(
            self.events[0][1]["publication_id"], self.events[1][1]["publication_id"]
        )


class ScheduledPublicationEventTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = schedule_tests.ScheduleRuntimeTests.loop_factory
    worker = schedule_tests.ScheduleRuntimeTests.worker
    create = schedule_tests.ScheduleRuntimeTests.create

    async def asyncSetUp(self):
        await schedule_tests.ScheduleRuntimeTests.asyncSetUp(self)
        self.events = []
        self.hass = NS(
            data={}, bus=NS(async_fire=lambda kind, data: self.events.append((kind, data)))
        )

        async def send(_hass, _draft, message, **options):
            if self.failure is not None:
                raise self.failure
            self.sends.append((message, options))

        self.target = adapter_tests.PublishActionAdapterTests.coordinator(self, send)
        self.target._library_owner = None
        self.target.publication_events = PublicationEvents(self.hass, "physical")
        self.addAsyncCleanup(self.drain)

    async def drain(self):
        tasks = tuple(self.target._verification_tasks)
        if tasks:
            await asyncio.wait_for(asyncio.gather(*tasks), 1)

    async def test_due_schedule_ack_and_completed_restart_emit_once(self):
        await schedule_tests.ScheduleRuntimeTests.test_due_once_publishes_exactly_once_and_remains_complete_after_restart(
            self
        )
        await self.drain()
        replacement = schedule_tests.ScheduleRuntime(
            self.service, lambda _: self.target, lambda: "UTC", clock=lambda: self.now
        )
        try:
            await replacement.tick()
        finally:
            await replacement.close()
        self.assertEqual([kind for kind, _ in self.events], ["vestahome_published"])
        assert_payload(self, self.events[0])

    async def test_startup_and_recovered_claim_do_not_replay_events(self):
        await schedule_tests.ScheduleRuntimeTests.test_startup_overdue_and_interrupted_claim_never_send(
            self
        )
        self.assertEqual(self.events, [])

    async def test_unknown_scheduled_delivery_and_manual_original_never_replay(self):
        await schedule_tests.ScheduleRuntimeTests.test_uncertain_delivery_is_not_automatically_retried_and_manual_original_never_replays(
            self
        )
        await self.drain()
        self.assertEqual([kind for kind, _ in self.events], ["vestahome_published"])

    async def test_definitive_scheduled_rejection_emits_one_failed(self):
        await self.create()
        await self.runtime.tick()
        self.failure = InvalidAuth()
        self.now += timedelta(minutes=1)
        await self.runtime.tick()
        await self.runtime.tick()
        self.assertEqual([kind for kind, _ in self.events], ["vestahome_publish_failed"])

    async def test_scheduled_quiet_hours_refusal_emits_blocked_without_dispatch(self):
        await self.create(local="2026-10-19T20:30")
        state = await self.worker(self.store.snapshot)
        policy = schedule_tests.default_quiet()
        policy["enabled"] = True
        await self.worker(
            lambda: self.store.mutate(
                schedule_tests.request(state, "quiet", quiet=policy), schedule_tests.NOW, "UTC"
            )
        )
        await self.runtime.tick()
        self.now = schedule_tests.datetime(2026, 10, 19, 20, 30, tzinfo=schedule_tests.UTC)
        await self.runtime.tick()
        self.assertEqual(self.sends, [])
        self.assertEqual([kind for kind, _ in self.events], ["vestahome_publish_blocked"])


class BlockedReceiptEventTests(
    connected_tests.ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase
):
    loop_factory = virtual_tests.PollingWorkerLoop
    asyncSetUp = connected_tests.ConnectedPublicationTests.asyncSetUp
    worker = connected_tests.ConnectedPublicationTests.worker
    send = connected_tests.ConnectedPublicationTests.send
    prepare = connected_tests.ConnectedPublicationTests.prepare
    execute = connected_tests.ConnectedPublicationTests.execute
    original = connected_tests.ConnectedPublicationTests.original

    async def test_authorized_blocked_original_and_replay_never_emit_twice(self):
        events = []
        self.target.publication_events = PublicationEvents(
            NS(bus=NS(async_fire=lambda kind, data: events.append((kind, data)))), "physical"
        )
        value = json.loads(json.dumps(self.value))
        value["quiet_hours"]["enabled"] = True
        for day in value["quiet_hours"]["days"]:
            day.update(enabled=True, start_minute=480, end_minute=1080)
        policy = connected_tests.SharedSettings(json.dumps(value).encode())
        self.library.shared_settings.host.read = lambda _: asyncio.sleep(0, result=policy)
        with self.assertRaises(LibraryError):
            await self.prepare()
        self.assertEqual(events, [], "Policy queries/preparation do not emit publication events.")
        receipt = await self.prepare("admin")
        with self.assertRaises(LibraryError):
            await self.execute(receipt, "bob")
        self.assertEqual(events, [], "A wrong actor cannot create a refusal event.")
        blocked = await self.execute(receipt, "admin")
        self.assertEqual(blocked["state"], "blocked")
        self.assertEqual(await self.original(receipt, "admin"), blocked)
        self.assertEqual(await self.execute(receipt, "admin"), blocked)
        self.assertEqual([kind for kind, _ in events], ["vestahome_publish_blocked"])
        self.assertEqual(self.sends, [])
        assert_payload(self, events[0])


class VirtualPublicationEventTests(
    virtual_tests.ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase
):
    loop_factory = virtual_tests.PollingWorkerLoop
    asyncSetUp = virtual_tests.ConnectedPlaygroundPublicationTests.asyncSetUp
    worker = virtual_tests.ConnectedPlaygroundPublicationTests.worker
    virtual = virtual_tests.ConnectedPlaygroundPublicationTests.virtual
    prepare_virtual = virtual_tests.ConnectedPlaygroundPublicationTests.prepare_virtual
    execute = virtual_tests.ConnectedPlaygroundPublicationTests.execute
    original = virtual_tests.ConnectedPlaygroundPublicationTests.original
    send = virtual_tests.ConnectedPlaygroundPublicationTests.send

    async def event_target(self, *, initialized=True):
        self.events = []
        target = await self.virtual(initialized=initialized)
        target.publication_events = PublicationEvents(
            NS(bus=NS(async_fire=lambda kind, data: self.events.append((kind, data)))),
            "native_virtual",
            virtual=True,
        )
        return target

    async def test_virtual_commit_original_and_repeat_execute_emit_once(self):
        target = await self.event_target()
        prepared = await self.prepare_virtual()
        self.assertEqual(self.events, [], "Preparation/preview is not a publication.")
        result = await self.execute(prepared)
        self.assertEqual(result["state"], "published")
        self.assertEqual(await self.original(prepared), result)
        self.assertEqual(await self.execute(prepared), result)
        await target.async_request_refresh()
        await target.async_start()
        self.assertEqual(len(self.events), 1)
        assert_payload(self, self.events[0], virtual=True, entry="native_virtual")

    async def test_virtual_flagship_rotation_ack_waits_for_slot_settlement(self):
        from uuid import uuid4

        from custom_components.vestahome.publication_scope import rotation_delivery_scope

        target = await self.event_target()
        run = NS(id=uuid4(), publisher=None)
        slot = NS(entry=uuid4(), slot=0)
        with rotation_delivery_scope(run, slot) as delivery:
            await target.async_publish(LogicalMessage.blank())
        self.assertEqual(self.events, [])
        delivery.confirmed()
        delivery.confirmed()
        self.assertEqual(len(self.events), 1)
        assert_payload(self, self.events[0], virtual=True, entry="native_virtual")

    async def test_unknown_virtual_write_emits_nothing(self):
        target = await self.event_target(initialized=False)

        async def failed(*_args):
            raise OSError("PRIVATE STORAGE")

        with (
            patch.object(self.library.service, "async_publish_with_history", failed),
            self.assertRaises(LocalApiError),
        ):
            await target.async_publish(LogicalMessage.blank())
        self.assertEqual(self.events, [])

    async def test_virtual_bus_failure_preserves_committed_receipt_and_original(self):
        target = await self.event_target()

        def failed(*_args):
            raise RuntimeError("PRIVATE")

        target.publication_events.hass.bus.async_fire = failed
        prepared = await self.prepare_virtual()
        with self.assertLogs("custom_components.vestahome.publication_events", "ERROR"):
            result = await self.execute(prepared)
        self.assertEqual(result["state"], "published")
        self.assertEqual(await self.original(prepared), result)
        self.assertEqual(await self.execute(prepared), result)

    async def test_cancelled_waiter_does_not_suppress_retained_virtual_commit(self):
        target = await self.event_target(initialized=False)
        entered, release = asyncio.Event(), asyncio.Event()
        original = self.library.service.async_publish_with_history

        async def held(*args):
            entered.set()
            await release.wait()
            return await original(*args)

        with patch.object(self.library.service, "async_publish_with_history", held):
            pending = asyncio.create_task(target.async_publish(LogicalMessage.blank()))
            try:
                await asyncio.wait_for(entered.wait(), 3)
                pending.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await pending
                self.assertEqual(self.events, [])
            finally:
                release.set()
                await asyncio.wait_for(target._write_task, 3)
        self.assertEqual([kind for kind, _ in self.events], ["vestahome_published"])
