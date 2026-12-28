"""Disposable SQLite, controllable HA handoff, and no physical board sends."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from custom_components.vestahome import activity, native_board_events
from custom_components.vestahome.activity import DEFAULTS, NOTE_OPTION, deliver_publication
from custom_components.vestahome.const import CONF_PLAYGROUND, PLAYGROUND_UNIQUE_ID
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.note_playground import TARGET_ID
from custom_components.vestahome.publication_activity import (
    CONTEXT_LIMIT,
    PublicationActivityDelivery,
    append,
)
from tests import test_connected_playground_publication as fixture


class PublicationActivityTests(fixture.ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.PollingWorkerLoop
    asyncSetUp = fixture.ConnectedPlaygroundPublicationTests.asyncSetUp
    worker = fixture.ConnectedPlaygroundPublicationTests.worker
    virtual = fixture.ConnectedPlaygroundPublicationTests.virtual
    prepare_virtual = fixture.ConnectedPlaygroundPublicationTests.prepare_virtual
    execute = fixture.ConnectedPlaygroundPublicationTests.execute
    original = fixture.ConnectedPlaygroundPublicationTests.original
    send = fixture.ConnectedPlaygroundPublicationTests.send

    def install_delivery(self, repository):
        entry = SimpleNamespace(
            entry_id="native_virtual",
            domain="vestahome",
            unique_id=PLAYGROUND_UNIQUE_ID,
            data={CONF_PLAYGROUND: True},
            options={},
        )
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(
                async_get_entry=lambda identity: entry if identity == entry.entry_id else None,
                async_entries=lambda _: [entry],
            ),
            bus=Mock(),
        )
        delivery = PublicationActivityDelivery(hass, lambda: repository, self.worker)
        self.library.service.publication_activity = delivery
        self.addCleanup(delivery.begin_close)
        return delivery

    async def enqueue_pair_stream(self, delivery, count=2):
        events, origins = [], {}
        for index in range(count):
            note = bool(index % 2)
            origin = object()
            with activity.CONTEXT.set(origin):
                event = delivery.capture(
                    TARGET_ID if note else "native_virtual", note=note, source="manual"
                )
            self.assertIsNotNone(event)
            events.append(event)
            origins[event.identity] = origin

        def seed(connection, _state):
            for event in events:
                append(connection, event)

        await self.worker(lambda: self.records._run(seed, write=True, refresh_scope=()))
        return events, origins

    async def drain(self, delivery):
        with (
            patch.object(
                activity,
                "device_for",
                side_effect=lambda _, target, owner: SimpleNamespace(id=f"device-{target}"),
            ),
            patch.object(activity, "entity_for", return_value=None),
            patch.object(native_board_events, "emit") as native,
            activity.CONTEXT.set(object()),
        ):
            delivery.wake()
            await delivery.task
            native.assert_not_called()
        calls = delivery.hass.bus.async_fire.call_args_list
        for call in calls:
            self.assertEqual(call.args[0], activity.EVENT)
            self.assertEqual(call.args[1]["device_id"], f"device-{call.args[1]['entry_id']}")
        return calls

    async def test_burst_eviction_and_retry_keep_only_the_exact_origin(self):
        await self.virtual()
        delivery = self.install_delivery(self.records)
        events, origins = await self.enqueue_pair_stream(delivery, CONTEXT_LIMIT + 2)
        self.assertEqual(CONTEXT_LIMIT, 256)
        # Refuse the last two native handoffs until the next drain.
        fire = delivery.hass.bus.async_fire
        fire.side_effect = [None] * CONTEXT_LIMIT + [RuntimeError, RuntimeError]
        calls = await self.drain(delivery)
        self.assertEqual([call.args[1]["activity_id"] for call in calls], list(origins))
        for index, call in enumerate(calls):
            event = events[index]
            expected = None if index < 2 else origins[event.identity]
            self.assertIs(call.kwargs["context"], expected)
        failures = calls[-2:]
        fire.reset_mock(side_effect=True)
        self.assertEqual(await self.drain(delivery), failures)
        self.assertFalse(await self.worker(lambda: delivery._read(0)))

    async def test_same_id_different_sibling_cannot_borrow_context_and_opt_out_is_rechecked(self):
        await self.virtual()
        delivery = self.install_delivery(self.records)
        events, _ = await self.enqueue_pair_stream(delivery)
        entry = delivery.hass.config_entries.async_get_entry("native_virtual")
        entry.options[NOTE_OPTION] = {**DEFAULTS, "publication": False}

        def swap(connection, _state):
            connection.execute("UPDATE publication_activity SET note=1-note")

        await self.worker(lambda: self.records._run(swap, write=True, refresh_scope=()))
        (call,) = await self.drain(delivery)
        self.assertEqual(call.args[1]["activity_id"], events[1].identity)
        self.assertIsNone(call.kwargs["context"])
        self.assertFalse(await self.worker(lambda: delivery._read(0)))

    async def test_only_restart_can_repeat_accepted_metadata_after_lost_ack(self):
        await self.virtual()
        for recovery in ("restart_before_handoff", "restart_after_handoff", "retry_in_process"):
            with self.subTest(recovery=recovery):
                delivery = self.install_delivery(self.records)
                events, origins = await self.enqueue_pair_stream(delivery)
                if recovery != "restart_before_handoff":
                    with (
                        patch.object(delivery, "_acknowledge", side_effect=OSError),
                        self.assertLogs(
                            "custom_components.vestahome.publication_activity", level="WARNING"
                        ),
                    ):
                        calls = await self.drain(delivery)
                    self.assertEqual(
                        [call.kwargs["context"] for call in calls], list(origins.values())
                    )
                    pending = await self.worker(lambda owner=delivery: owner._read(0))
                    self.assertEqual([event for _, event in pending], events)
                    if recovery == "retry_in_process":
                        delivery.hass.bus.async_fire.reset_mock()
                        self.assertFalse(await self.drain(delivery))
                        self.assertFalse(await self.worker(lambda owner=delivery: owner._read(0)))
                        delivery.begin_close()
                        continue
                delivery.begin_close()
                reopened = HistoryRepository(self.records._path)
                await self.worker(reopened.validate_startup)
                resumed = self.install_delivery(reopened)
                calls = await self.drain(resumed)
                self.assertEqual([c.args[1]["activity_id"] for c in calls], list(origins))
                self.assertEqual(
                    [c.args[1]["occurred_utc"] for c in calls], [e.occurred_utc for e in events]
                )
                self.assertTrue(all(c.kwargs["context"] is None for c in calls))
                self.assertFalse(await self.worker(lambda owner=resumed: owner._read(0)))

    async def test_invalid_pending_event_retries_after_repair_without_dropping_later_rows(self):
        await self.virtual()
        delivery = self.install_delivery(self.records)
        ids = [str(uuid4()) for _ in range(3)]

        def seed(connection, _state):
            connection.executemany(
                "INSERT INTO publication_activity VALUES(?,?,'native_virtual',0,'manual',?)",
                [(i, uid, "2026-12-22T13:00:00+00:00") for i, uid in enumerate(ids, 1)],
            )
            connection.execute("UPDATE publication_activity SET id=? WHERE sequence=2", ("x" * 36,))

        await self.worker(lambda: self.records._run(seed, write=True, refresh_scope=()))
        with self.assertLogs("custom_components.vestahome.publication_activity", level="ERROR"):
            delivery.wake()
            await delivery.task
        self.assertIsNotNone(delivery.timer)
        delivery.hass.bus.async_fire.assert_not_called()
        delivery.begin_close()
        self.assertIsNone(delivery.timer)

        def repair(connection, _state):
            connection.execute("UPDATE publication_activity SET id=? WHERE sequence=2", (ids[1],))

        await self.worker(lambda: self.records._run(repair, write=True, refresh_scope=()))
        reopened = HistoryRepository(self.records._path)
        await self.worker(reopened.validate_startup)
        resumed = self.install_delivery(reopened)
        calls = await self.drain(resumed)
        self.assertEqual([call.args[1]["activity_id"] for call in calls], ids)
        self.assertFalse(await self.worker(lambda: resumed._read(0)))

    async def test_rollback_does_not_enqueue_success(self):
        await self.virtual()
        delivery = self.install_delivery(self.records)
        prepared = await self.prepare_virtual()
        with patch.object(self.records, "_before_commit", side_effect=OSError):
            self.assertEqual((await self.execute(prepared))["state"], "uncertain")
        self.assertFalse(await self.worker(lambda: delivery._read(0)))

    async def test_lost_commit_reply_recovers_one_event_with_stable_identity(self):
        target = await self.virtual()
        delivery = self.install_delivery(self.records)
        target.publication_events.hass = delivery.hass
        prepared = await self.prepare_virtual()
        with patch.object(self.records, "_after_commit", side_effect=OSError):
            self.assertEqual((await self.execute(prepared))["state"], "uncertain")
        self.assertEqual((await self.original(prepared))["state"], "published")
        await self.host.close()
        self.library.connected_library.publications = type(self.host)(
            self.library.connected_library, self.host.resolve
        )
        self.assertEqual((await self.execute(prepared))["state"], "published")
        reopened = HistoryRepository(self.records._path)
        await self.worker(reopened.validate_startup)
        delivery = self.install_delivery(reopened)
        ((_, expected),) = await self.worker(lambda: delivery._read(0))
        delivery.hass.bus.async_fire.side_effect = [RuntimeError, None]
        await self.drain(delivery)
        first, second = await self.drain(delivery)
        self.assertEqual(first, second)
        kind, data = second.args
        self.assertEqual(kind, "vestahome_activity")
        self.assertEqual(
            data,
            dict(
                version=1,
                device_id="device-native_virtual",
                entry_id="native_virtual",
                kind="published",
                activity_id=expected.identity,
                occurred_utc=expected.occurred_utc,
            ),
        )
        self.assertFalse(await self.worker(lambda: delivery._read(0)))

    async def test_note_handoff_cannot_follow_a_replacement_playground_entry(self):
        await self.virtual()
        delivery = self.install_delivery(self.records)
        original = SimpleNamespace(
            entry_id="original", domain="vestahome", options={NOTE_OPTION: dict(DEFAULTS)}
        )
        with patch(
            "custom_components.vestahome.activity.note_activity_entry", return_value=original
        ):
            event = delivery.capture(TARGET_ID, note=True, source="schedule")
            original.options[NOTE_OPTION]["publication"] = False
            self.assertIsNone(delivery.capture(TARGET_ID, note=True, source="schedule"))
        self.assertEqual(event.entry_id, "original")
        replacement = SimpleNamespace(entry_id="replacement")
        with patch(
            "custom_components.vestahome.activity.note_activity_entry", return_value=replacement
        ):
            self.assertTrue(deliver_publication(delivery.hass, event))
        delivery.hass.bus.async_fire.assert_not_called()
