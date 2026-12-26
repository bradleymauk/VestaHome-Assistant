"""Disposable SQLite, controllable HA handoff, and no physical board sends."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from custom_components.vestahome.activity import DEFAULTS, NOTE_OPTION, deliver_publication
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.note_playground import TARGET_ID
from custom_components.vestahome.publication_activity import PublicationActivityDelivery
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
        entry = SimpleNamespace(entry_id="native_virtual", domain="vestahome", options={})
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(
                async_get_entry=lambda identity: entry if identity == entry.entry_id else None
            ),
            bus=Mock(),
        )
        delivery = PublicationActivityDelivery(hass, lambda: repository, self.worker)
        self.library.service.publication_activity = delivery
        return delivery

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
        with (
            patch(
                "custom_components.vestahome.activity.device_for",
                return_value=SimpleNamespace(id="device"),
            ),
            patch("custom_components.vestahome.activity.entity_for", return_value=None),
        ):
            resumed.wake()
            await resumed.task
        calls = resumed.hass.bus.async_fire.call_args_list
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
        with (
            patch(
                "custom_components.vestahome.activity.device_for",
                return_value=SimpleNamespace(id="native-device"),
            ),
            patch("custom_components.vestahome.activity.entity_for", return_value=None),
        ):
            delivery.wake()
            await delivery.task
            delivery.wake()
            await delivery.task
        first, second = delivery.hass.bus.async_fire.call_args_list
        self.assertEqual(first, second)
        kind, data = second.args
        self.assertEqual(kind, "vestahome_activity")
        self.assertEqual(
            data,
            dict(
                version=1,
                device_id="native-device",
                entry_id="native_virtual",
                kind="published",
                activity_id=expected.identity,
                occurred_utc=expected.occurred_utc,
            ),
        )
        self.assertFalse(await self.worker(lambda: delivery._read(0)))

    async def test_delivered_event_is_not_refired_if_sql_acknowledgement_is_interrupted(self):
        await self.virtual()
        delivery = self.install_delivery(self.records)
        prepared = await self.prepare_virtual()
        self.assertEqual((await self.execute(prepared))["state"], "published")
        with patch(
            "custom_components.vestahome.activity.deliver_publication", return_value=True
        ) as handoff:
            with patch.object(delivery, "_acknowledge", side_effect=OSError):
                delivery.wake()
                await delivery.task
            self.assertEqual(len(await self.worker(lambda: delivery._read(0))), 1)
            delivery.wake()
            await delivery.task
            handoff.assert_called_once()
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
