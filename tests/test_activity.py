"""Activity uses synthetic HA metadata only; no host, credentials or network."""

import asyncio
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch

from custom_components.vestahome import activity
from custom_components.vestahome.const import CONF_PLAYGROUND, PLAYGROUND_UNIQUE_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import DeliveryUncertain
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.note_playground import TARGET_ID
from custom_components.vestahome.publication_events import PublicationEvents, operation
from custom_components.vestahome.publish_action_dispatch import ROTATION_ACTION_METADATA
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_connected_playground_publication import playground_type
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_schedule_authority import production_body


def fixture():
    entries = {key: NS(entry_id=key, domain="vestahome", options={}) for key in ("one", "two")}
    events = []
    hass = NS(
        config_entries=NS(
            async_get_entry=entries.get, async_entries=lambda _: list(entries.values())
        ),
        bus=NS(async_fire=lambda kind, data, **kwargs: events.append((kind, data, kwargs))),
    )

    def update(entry, *, options):
        entry.options = options

    hass.config_entries.async_update_entry = update
    return hass, entries, events


class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.hass, self.entries, self.events = fixture()
        self.patch = patch.object(
            activity, "device_for", lambda hass, target, entry: NS(id="device-" + target)
        )
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_preferences_gate_only_activity_and_keep_legacy_event_schema(self):
        self.entries["one"].options[activity.OPTION] = {**activity.DEFAULTS, "publication": False}
        emitter = PublicationEvents(self.hass, "one")
        emitter.emit("publication-id", "published")
        self.assertEqual(len(self.events), 1)
        self.assertEqual(
            set(self.events[0][1]), {"version", "entry_id", "publication_id", "virtual"}
        )
        self.entries["one"].options.clear()
        emitter.emit("publication-id", "published")
        data = self.events[-1][1]
        self.assertEqual(
            data, dict(version=1, device_id="device-one", entry_id="one", kind="published")
        )
        self.assertNotIn("publication-id", str(data))

    def test_rotation_member_default_and_unknown_delivery_remain_distinct(self):
        emitter = PublicationEvents(self.hass, "one")
        token = ROTATION_ACTION_METADATA.set(("PRIVATE", "PRIVATE", 1))
        try:
            emitter.emit("id", "published")
            self.assertEqual(len(self.events), 1)
            self.entries["one"].options[activity.OPTION] = {
                **activity.DEFAULTS,
                "rotation_member": True,
            }
            emitter.emit("id", "published")
            self.assertEqual(self.events[-1][1]["kind"], "rotation_member")
            self.assertNotIn("PRIVATE", str(self.events))
        finally:
            ROTATION_ACTION_METADATA.reset(token)
        target = NS(publication_events=emitter)
        with self.assertRaises(DeliveryUncertain), operation(target) as attempt:
            attempt.dispatched = True
            raise DeliveryUncertain()
        self.assertEqual(self.events[-1][1]["kind"], "uncertain")
        self.assertEqual([event[0] for event in self.events].count("vestahome_publish_failed"), 0)

    def test_observation_baseline_ack_readback_transient_and_changed_frame_deduplicate(self):
        owner = activity.BoardActivity(self.hass, "one")
        owner.observed("frame-a")
        owner.observed("frame-a")
        self.assertEqual(self.events, [])
        owner.acknowledged("frame-b")
        owner.observed("intermediate", suppress=True)
        owner.observed("frame-b")
        self.assertEqual(self.events, [])
        owner.observed("frame-c")
        owner.observed("frame-c")
        self.assertEqual([item[1]["kind"] for item in self.events], ["observed"])
        owner.connection(True)
        owner.connection(False)
        owner.connection(True)
        self.assertEqual(len(self.events), 1)
        owner.connection(False)
        owner.connection(False)
        owner.connection(False)
        owner.connection(True)
        owner.connection(True)
        self.assertEqual(
            [item[1]["kind"] for item in self.events],
            ["observed", "connection_lost", "connection_restored"],
        )

    def test_missing_device_denied_preference_and_bus_failure_do_not_change_operation(self):
        activity.emit(self.hass, "one", "observed", reason="PRIVATE", source="PRIVATE")
        self.assertNotIn("PRIVATE", str(self.events))
        activity.emit(self.hass, "missing", "observed")
        activity.emit(self.hass, "one", "PRIVATE")
        self.assertEqual(len(self.events), 1)
        self.entries["one"].options[activity.OPTION] = {"publication": True}
        activity.emit(self.hass, "one", "published")
        self.assertEqual(len(self.events), 1)
        self.hass.bus.async_fire = lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("PRIVATE")
        )
        activity.emit(self.hass, "two", "published")


class ActivitySettingsTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.hass, self.entries, _ = fixture()
        path = (
            Path(__file__).resolve().parents[1]
            / "custom_components/vestahome/activity_websocket.py"
        )
        namespace = dict(
            DEFAULTS=activity.DEFAULTS,
            OPTION=activity.OPTION,
            NOTE_OPTION=activity.NOTE_OPTION,
            TARGET_ID=TARGET_ID,
            baseline=activity.baseline,
            note_activity_entry=activity.note_activity_entry,
            preferences=activity.preferences,
        )
        namespace["activity_board"] = production_body(path, "activity_board", namespace)
        self.snapshot = production_body(path, "snapshot", namespace)
        namespace["snapshot"] = self.snapshot
        self.command = production_body(path, "websocket_activity_settings", namespace)
        self.results, self.errors = [], []
        self.connection = NS(
            user=NS(is_admin=True),
            send_result=lambda *args: self.results.append(args),
            send_error=lambda *args: self.errors.append(args),
        )

    def request(self, rows):
        return dict(id=1, type="vestahome/activity_settings", action="save", boards=rows)

    def row(self, key, values=None):
        return dict(
            entry_id=key,
            baseline=activity.baseline(self.entries[key]),
            preferences=values or {**activity.DEFAULTS, "publication": False},
        )

    async def test_all_boards_preserve_individual_preferences_and_other_options(self):
        self.entries["one"].options["unrelated"] = "preserved"
        await self.command(
            self.hass,
            self.connection,
            self.request(
                [self.row("one"), self.row("two", {**activity.DEFAULTS, "observation": False})]
            ),
        )
        self.assertFalse(self.errors)
        self.assertFalse(activity.preferences(self.entries["one"])["publication"])
        self.assertTrue(activity.preferences(self.entries["two"])["publication"])
        self.assertEqual(self.entries["one"].options["unrelated"], "preserved")

    async def test_stale_denied_duplicate_and_invalid_requests_never_write(self):
        for mode in ("stale", "denied", "duplicate", "invalid"):
            self.errors.clear()
            row = self.row("one")
            if mode == "stale":
                row["baseline"] = "stale"
            if mode == "invalid":
                row["preferences"]["publication"] = 1
            self.connection.user.is_admin = mode != "denied"
            await self.command(
                self.hass,
                self.connection,
                self.request([row, row] if mode == "duplicate" else [row]),
            )
            self.assertTrue(self.errors)
            self.assertNotIn(activity.OPTION, self.entries["one"].options)

    async def test_note_has_independent_activity_preferences_on_the_playground_entry(self):
        entry = self.entries["one"]
        entry.unique_id = PLAYGROUND_UNIQUE_ID
        entry.data = {CONF_PLAYGROUND: True}
        note = next(
            row for row in self.snapshot(self.hass)["boards"] if row["entry_id"] == TARGET_ID
        )
        note["preferences"]["publication"] = False
        await self.command(self.hass, self.connection, self.request([note]))
        self.assertFalse(self.errors)
        self.assertFalse(activity.preferences(entry, activity.NOTE_OPTION)["publication"])
        self.assertTrue(activity.preferences(entry)["publication"])

    async def test_lost_reply_fresh_read_verifies_actual_state_without_replay(self):
        def lost(*_args):
            raise RuntimeError("Synthetic lost reply")

        self.connection.send_result = lost
        await self.command(self.hass, self.connection, self.request([self.row("one")]))
        self.assertTrue(self.errors)
        self.assertFalse(self.snapshot(self.hass)["boards"][0]["preferences"]["publication"])
        self.assertNotEqual(
            activity.baseline(self.entries["one"]), activity.baseline(self.entries["two"])
        )


class PublicationMessageBoundaryTests(unittest.TestCase):
    def test_activity_does_not_serialize_logical_messages(self):
        hass, _, events = fixture()
        with patch.object(activity, "device_for", lambda *_: NS(id="device")):
            owner = activity.BoardActivity(hass, "one")
            owner.observed(LogicalMessage.blank())
            owner.observed("different private frame")
        self.assertNotIn("frame", str(events))


class ActivityRegistryTests(unittest.TestCase):
    def test_note_event_uses_distinct_device_and_filter_and_obeys_note_preferences(self):
        hass, entries, events = fixture()
        entry = entries["one"]
        entry.unique_id = PLAYGROUND_UNIQUE_ID
        entry.data = {CONF_PLAYGROUND: True}
        entry.options[activity.OPTION] = {**activity.DEFAULTS, "publication": False}
        calls = []

        def lookup(identifier, entry_id):
            calls.append((identifier, entry_id))
            return NS(id="note-device")

        filter_id = "sensor.note_activity"
        entities = NS(
            async_get_entity_id=lambda *_: filter_id,
            async_get=lambda _: NS(config_entry_id=entry.entry_id, disabled_by=None),
        )
        helpers = NS(
            device_registry=NS(async_get=lambda _: NS(async_get_device_by_identifier=lookup)),
            entity_registry=NS(async_get=lambda _: entities),
        )
        with patch.dict(sys.modules, {"homeassistant.helpers": helpers}):
            activity.emit(hass, TARGET_ID, "published", note=True, source="manual")
            entry.options[activity.NOTE_OPTION] = {**activity.DEFAULTS, "publication": False}
            activity.emit(hass, TARGET_ID, "published", note=True)
        self.assertEqual(calls, [(("vestahome", TARGET_ID), entry.entry_id)])
        self.assertEqual(len(events), 1)
        self.assertEqual(
            events[0][1],
            dict(
                version=1,
                entry_id=TARGET_ID,
                device_id="note-device",
                entity_id=filter_id,
                kind="published",
                source="manual",
            ),
        )

    def test_device_lookup_is_scoped_to_the_native_config_entry(self):
        calls, device = [], NS(id="virtual-device")

        def lookup(identifier, entry_id):
            calls.append((identifier, entry_id))
            return device

        registry = NS(async_get_device_by_identifier=lookup)
        helpers = NS(device_registry=NS(async_get=lambda hass: registry))
        with patch.dict(sys.modules, {"homeassistant.helpers": helpers}):
            self.assertIs(activity.device_for(NS(), "one", "one"), device)
        self.assertEqual(calls, [(("vestahome", "one"), "one")])


class VirtualObservationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_external_virtual_revisions_follow_preferences_without_replaying_muted_changes(
        self,
    ):
        hass, entries, events = fixture()
        pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(pool.shutdown, wait=True)

        async def worker(call, *args):
            future = pool.submit(call, *args)
            async with asyncio.timeout(30):
                while not future.done():
                    await asyncio.sleep(0.001)
            return future.result()

        with TemporaryDirectory() as directory:
            content = Path(directory) / "content"
            history = HistoryInstallation(content / "publication.sqlite3")
            owner = LibraryHost(
                InstallationRepository(content / "library.sqlite3"), worker, history=history
            )
            self.addAsyncCleanup(owner.async_stop, None)
            read = owner.service.async_get_playground
            publish = owner.service.async_publish_playground
            with patch.object(activity, "device_for", lambda *_: NS(id="virtual-device")):
                target = playground_type()(owner, target_id="one", hass=hass)
                await target.async_start()
                blank = LogicalMessage.blank()
                changed = LogicalMessage([["Heart"] * 22 for _ in range(6)])
                await target.async_publish(changed)
                self.assertEqual((await read()).message, changed)
                self.assertEqual(len((await owner.service.async_history_metadata())[1]), 1)
                await target.async_request_refresh()
                self.assertNotIn("observed", [item[1].get("kind") for item in events])
                events.clear()
                # A separate storage writer simulates an external virtual update;
                # the production coordinator must discover it through its next read.
                await publish(blank, (await read()).revision)
                await target.async_request_refresh()
                await target.async_request_refresh()
                self.assertEqual([item[1]["kind"] for item in events], ["observed"])
                entries["one"].options[activity.OPTION] = {
                    **activity.DEFAULTS,
                    "observation": False,
                }
                await publish(changed, (await read()).revision)
                await target.async_request_refresh()
                self.assertEqual(len(events), 1)
                entries["one"].options[activity.OPTION]["observation"] = True
                await target.async_request_refresh()
                self.assertEqual(len(events), 1)
                await publish(blank, (await read()).revision)
                await target.async_request_refresh()
                self.assertEqual([item[1]["kind"] for item in events], ["observed", "observed"])
                await target.async_shutdown()
                await owner.async_stop(None)

    async def test_every_closed_activity_kind_obeys_its_own_checkbox(self):
        hass, entries, events = fixture()
        with patch.object(activity, "device_for", lambda *_: NS(id="virtual-device")):
            for kind, (preference, _) in activity.KINDS.items():
                with self.subTest(kind=kind):
                    events.clear()
                    entries["one"].options[activity.OPTION] = dict.fromkeys(
                        activity.DEFAULTS, False
                    )
                    activity.emit(hass, "one", kind)
                    self.assertEqual(events, [])
                    entries["one"].options[activity.OPTION][preference] = True
                    activity.emit(hass, "one", kind)
                    self.assertEqual([item[1]["kind"] for item in events], [kind])
