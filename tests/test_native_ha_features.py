"""Native HA adapters with synthetic auth/state only; never a live HA or board."""

import asyncio
import importlib.util
import io
import json
import sqlite3
import struct
import sys
import threading
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from functools import partial
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from custom_components.vestahome import activity, native_actions, native_board_events
from custom_components.vestahome.board_settings_host import (
    DATA_KEY as BOARD_SETTINGS_KEY,
)
from custom_components.vestahome.board_settings_host import (
    BoardSettingsHost,
    board_visibility_stamp,
    board_visible,
    listen_board_visibility,
)
from custom_components.vestahome.domain.assistant_playground import assistant_playground_identity
from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.native_action_result import CAPTURE
from custom_components.vestahome.native_projection import (
    schedule_occurrences,
    schedule_statuses,
)
from custom_components.vestahome.native_read import (
    NativeRead,
    calendar_events,
    visibility_stamp,
    visible_now,
)
from custom_components.vestahome.note_playground import STORAGE_KEY
from custom_components.vestahome.playground_presentation import (
    AssistantPlaygroundTarget,
    board_display_name,
)
from custom_components.vestahome.publication_events import PublicationEvents
from tests import test_connected_playground_publication as virtual_fixture
from tests import test_rotation_runtime as runtime_fixture
from tests import test_scheduling as schedule_fixture
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_connected_library import ConnectedLibraryFixture
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_schedule_authority import production_body

ROOT = Path(__file__).parents[1] / "custom_components/vestahome"


def job(**changes):
    return (
        dict(
            id="schedule",
            target_id="target",
            local="2026-11-25T12:00",
            zone="UTC",
            repeat="once",
            state="active",
        )
        | changes
    )


class NativeProjectionTests(unittest.TestCase):
    def test_recurrence_uses_scheduler_gap_and_first_fold_rules(self):
        spring = int(datetime(2026, 3, 29, 1, tzinfo=UTC).timestamp())
        autumn = int(datetime(2026, 10, 25, 1, tzinfo=UTC).timestamp())
        raw = b"TZif\0" + b"\0" * 15 + struct.pack(">6l", 0, 0, 0, 2, 2, 8)
        raw += struct.pack(">2l", spring, autumn) + bytes((1, 0))
        raw += struct.pack(">lbb", 0, 0, 0) + struct.pack(">lbb", 3600, 1, 4) + b"STD\0DST\0"
        clock = ZoneInfo.from_file(io.BytesIO(raw), key="Synthetic/Clock")
        with patch("custom_components.vestahome.domain.scheduling.zone", return_value=clock):
            events = schedule_occurrences(
                [job(local="2026-03-28T01:30", zone="Synthetic/Clock", repeat="daily")],
                {"target": "native"},
                datetime(2026, 3, 28, tzinfo=UTC),
                datetime(2026, 3, 31, tzinfo=UTC),
            )
            self.assertEqual([row["start"].day for row in events], [28, 30])
            events = schedule_occurrences(
                [job(local="2026-10-24T01:30", zone="Synthetic/Clock", repeat="daily")],
                {"target": "native"},
                datetime(2026, 10, 24, tzinfo=UTC),
                datetime(2026, 10, 27, tzinfo=UTC),
            )
            self.assertEqual(len(events), 3)
            self.assertEqual(events[1]["start"], datetime(2026, 10, 25, 0, 30, tzinfo=UTC))

    def test_calendar_keeps_private_slots_and_filters_other_boards_and_terminal_work(self):
        rows = [
            job(),
            {**job(), "id": "foreign", "target_id": "other"},
            {**job(), "id": "private", "ownership": {"private": True}, "author": "Scheduler"},
            {**job(), "id": "missed", "state": "missed"},
        ]
        result = schedule_occurrences(
            rows,
            {"target": "native"},
            datetime(2026, 11, 25, tzinfo=UTC),
            datetime(2026, 11, 26, tzinfo=UTC),
        )
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["target"], "native")
        self.assertEqual(result[0]["end"] - result[0]["start"], timedelta(minutes=1))
        private = next(row for row in result if row["private"])
        self.assertTrue(private["uid"].startswith("private:"))
        self.assertIsNone(private["author"])

    def test_daily_weekly_recurrence_jumps_to_window_without_replaying_history(self):
        row = {**job(), "local": "2020-01-01T12:00", "repeat": "daily"}
        result = schedule_occurrences(
            [row],
            {"target": "native"},
            datetime(2026, 11, 25, tzinfo=UTC),
            datetime(2026, 11, 28, tzinfo=UTC),
        )
        self.assertEqual([value["start"].day for value in result], [25, 26, 27])
        row["repeat"] = "weekly"
        result = schedule_occurrences(
            [row],
            {"target": "native"},
            datetime(2026, 11, 25, tzinfo=UTC),
            datetime(2026, 12, 10, tzinfo=UTC),
        )
        self.assertEqual(len(result), 3)
        self.assertEqual(result[1]["start"] - result[0]["start"], timedelta(days=7))

    def test_calendar_window_is_half_open_and_bounded(self):
        start = datetime(2026, 11, 25, 12, tzinfo=UTC)
        self.assertEqual(
            len(
                schedule_occurrences(
                    [job()], {"target": "native"}, start, start + timedelta(hours=1)
                )
            ),
            1,
        )
        self.assertEqual(
            schedule_occurrences([job()], {"target": "native"}, start - timedelta(hours=1), start),
            [],
        )
        self.assertEqual(
            schedule_occurrences(
                [job()],
                {"target": "native"},
                start + timedelta(minutes=1),
                start + timedelta(hours=1),
            ),
            [],
        )
        for left, right in [
            (start, start),
            (start, start + timedelta(days=367)),
            (start.replace(tzinfo=None), start),
        ]:
            with self.assertRaises(ValueError):
                schedule_occurrences([], {}, left, right)

    def test_result_never_calls_accepted_animation_complete_or_unknown_failure(self):
        for state, expected in [
            ("published", "published"),
            ("running", "started"),
            ("blocked", "blocked"),
            ("publishing", "uncertain"),
            ("nonsense", "uncertain"),
        ]:
            result = native_actions.outcome({"state": state}, "operation")
            self.assertEqual(result["outcome"], expected)
            self.assertFalse(result["retry_safe"])
            self.assertFalse(result["physical_animation_complete"])
        self.assertEqual(
            native_actions.outcome({"state": "uncertain"}, "op", verified="publish_failed")[
                "outcome"
            ],
            "failed",
        )

    def test_only_actual_terminal_notification_supplies_failure_proof(self):
        proof = {"entry_id": "board"}
        token = CAPTURE.set(proof)
        try:
            PublicationEvents(None, "other").emit("attempt", "published")
            self.assertNotIn("outcome", proof)
            # Notification is best effort, but the accepted terminal boundary is
            # still authoritative even when the fake event bus rejects delivery.
            PublicationEvents(NS(bus=NS(async_fire=lambda *_args, **_kwargs: None)), "board").emit(
                "attempt", "publish_failed"
            )
            self.assertEqual(proof["outcome"], "publish_failed")
        finally:
            CAPTURE.reset(token)

    def test_automation_observation_survives_disabled_activity_recording(self):
        events = []
        entry = NS(
            entry_id="board",
            domain="vestahome",
            options={activity.OPTION: dict.fromkeys(activity.DEFAULTS, False)},
        )
        hass = NS(
            data={native_board_events.KEY: True},
            config_entries=NS(async_get_entry=lambda _: entry),
            bus=NS(async_fire=lambda *args, **kwargs: events.append((args, kwargs))),
        )
        context = object()
        activity.emit(hass, "board", "observed", context=context)
        self.assertEqual(len(events), 1)
        self.assertEqual(
            events[0][0],
            (native_board_events.EVENT, {"version": 1, "entry_id": "board", "kind": "observed"}),
        )
        self.assertIs(events[0][1]["context"], context)


class NativeActionTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_native_script_ancestry_suppresses_followups_even_without_contextvar_inheritance(
        self,
    ):
        from custom_components.vestahome.publish_action_dispatch import ACTION_ORIGIN

        self.hass.data["vestahome_publish_actions"] = NS(dispatcher=NS(originated=lambda _: True))

        async def script_call(actor, payload, admission):
            if json.loads(payload)["op"] == "publish_execute":
                self.assertTrue(ACTION_ORIGIN.get())
            return await self.dispatch(actor, payload, admission)

        self.connected.request = script_call
        self.assertFalse(ACTION_ORIGIN.get())
        result = await self.run_call(self.call())
        self.assertEqual(result["outcome"], "published")
        self.assertFalse(ACTION_ORIGIN.get())

    async def test_selected_script_cannot_start_a_run_that_loses_its_causal_suppression(self):
        self.hass.data["vestahome_publish_actions"] = NS(dispatcher=NS(originated=lambda _: True))
        with self.assertRaisesRegex(LibraryError, "publish_action_rotation_unsupported"):
            await self.run_call(self.call("start_rotation"))
        self.assertNotIn("rotation_publish_prepare", [row["op"] for row in self.operations])

    async def test_lost_execute_reply_reads_original_once_without_republishing(self):
        async def lost(actor, payload, admission):
            result = await self.dispatch(actor, payload, admission)
            if json.loads(payload)["op"] == "publish_execute":
                raise OSError("Synthetic lost reply")
            return result

        self.connected.request = lost
        result = await self.run_call(self.call())
        self.assertEqual(result["outcome"], "published")
        self.assertEqual([row["op"] for row in self.operations].count("publish_execute"), 1)
        self.assertEqual(self.operations[-1]["op"], "publish_original")

    async def test_missing_original_stays_uncertain_without_retry(self):
        async def lost(actor, payload, admission):
            result = await self.dispatch(actor, payload, admission)
            if json.loads(payload)["op"] in {"publish_execute", "publish_original"}:
                raise OSError("Synthetic lost reply")
            return result

        self.connected.request = lost
        result = await self.run_call(self.call())
        self.assertEqual(result["outcome"], "uncertain")
        self.assertFalse(result["retry_safe"])
        self.assertEqual([row["op"] for row in self.operations].count("publish_execute"), 1)

    def setUp(self):
        self.entry = NS(entry_id="native")
        self.board = NS(
            closed=False, virtual=True, last_update_success=True, async_request_refresh=AsyncMock()
        )
        self.user = NS(is_admin=True, is_active=True)
        self.source_id, self.collection, self.permit = (str(uuid4()) for _ in range(3))
        self.target_id = assistant_playground_identity("installation_a")
        self.library = NS(
            _stop_task=None, service=NS(backup_paused=False), connected_schedules=None
        )
        from custom_components.vestahome.connected_publication import ConnectedPublication

        self.profiles = []
        self.binding = NS(native={}, available=set())
        self.library.board_provisioning = NS(host=NS(current_bindings=lambda: self.binding))
        self.library.board_configuration = NS(pending=None, backup_held=False)
        value = NS(
            context=("installation_a", None, self.collection),
            document=lambda: dict(coordinator="installation_a", boards=self.profiles),
        )
        self.library.shared_settings = NS(
            host=NS(
                store=value,
                read=AsyncMock(return_value=value),
                execution_epoch=0,
                closed=False,
                paused=False,
            )
        )
        self.library.assistant_playground = lambda: AssistantPlaygroundTarget(
            self.target_id, "native", "Heart"
        )
        self.connected = self.library.connected_library = NS(
            library=self.library,
            request=self.dispatch,
            _call=AsyncMock(side_effect=lambda call, **_: call()),
            authority=NS(capture=lambda _: Mock(), store=NS(execution_epoch=0)),
            repository=NS(require_collection=Mock()),
        )
        self.connected.publications = ConnectedPublication(self.connected, lambda _: self.board)
        self.hass = NS(
            data={"vestahome_library": self.library},
            auth=NS(async_get_user=AsyncMock(return_value=self.user)),
        )
        self.operations = []
        self.quiet = False
        self.private = False
        self.fail_at = None
        self.module = NS(
            _loaded_board=lambda _hass, identity: (
                (self.entry, self.board) if identity == "native" else None
            )
        )

    async def dispatch(self, actor, payload, admission):
        admission()
        self.assertTrue(actor.controller)
        data = json.loads(payload)
        self.operations.append(data)
        self.assertNotIn("actor", data)
        self.assertNotIn("quiet_override", data)
        op = data["op"]
        if self.fail_at == op:
            self.user.is_admin = False
            admission()
        if op == "binding":
            result = {"collection": self.collection}
        elif op in {"get", "rotation_get"}:
            result = dict(
                name="Public",
                message={"logical": "synthetic"},
                definition={"definition": "synthetic"},
                revision="7",
                available=True,
                private=self.private,
                ownership={},
                trashed=False,
            )
        elif op.endswith("publish_prepare"):
            result = dict(permit=self.permit, quiet_blocked=self.quiet)
        else:
            self.assertIs(activity.CONTEXT.get(), self.context)
            self.assertIsNotNone(CAPTURE.get())
            result = {"state": "running" if op.startswith("rotation_") else "published"}
        return json.dumps({"version": 2, "result": result})

    def call(self, service="publish_saved_board", **fields):
        self.context = NS(user_id="admin", id="ha-service-context")
        data = {"config_entry_id": "native", **fields}
        if service == "publish_saved_board":
            data.setdefault("saved_board_id", self.source_id)
        if service == "start_rotation":
            data.setdefault("rotation_id", self.source_id)
        return NS(service=service, context=self.context, data=data)

    async def run_call(self, call):
        with patch.dict(sys.modules, {"custom_components.vestahome.websocket": self.module}):
            return await native_actions.execute(self.hass, call)

    async def test_publish_uses_fresh_record_and_one_use_permit_with_native_trace_context(self):
        result = await self.run_call(self.call())
        self.assertEqual(result["outcome"], "published")
        self.assertEqual(
            [row["op"] for row in self.operations],
            ["binding", "get", "publish_prepare", "publish_execute"],
        )
        self.assertEqual(self.operations[-2]["source_id"], self.source_id)
        self.assertFalse(self.operations[-1]["confirmed"])
        self.assertIsNone(activity.CONTEXT.get())
        self.assertIsNone(CAPTURE.get())

    async def test_start_rotation_borrows_typed_execution_instead_of_sending_members(self):
        result = await self.run_call(self.call("start_rotation"))
        self.assertEqual(result["outcome"], "started")
        self.assertEqual(
            [row["op"] for row in self.operations][-3:],
            ["rotation_get", "rotation_publish_prepare", "rotation_publish_execute"],
        )
        self.assertEqual(self.operations[-2]["source_id"], self.source_id)
        self.assertEqual(self.operations[-2]["revision"], "7")

    async def test_native_note_requests_are_bound_to_the_target_product(self):
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.publication_content import encode

        self.board.product = "Note"
        self.board.virtual = False
        self.library.assistant_playground = None
        physical = str(uuid4())
        self.binding = NS(native={physical: "native"}, available={physical})
        self.profiles.append(dict(board=physical, device_type="Note"))

        async def send(actor, payload, admission):
            body = json.loads(payload)
            result = json.loads(await self.dispatch(actor, payload, admission))
            if body["op"] == "get":
                result["result"]["message"] = NoteMessage.blank().to_data()
            return json.dumps(result)

        self.connected.request = send
        self.assertEqual((await self.run_call(self.call()))["outcome"], "published")
        item, prepare, execute = self.operations[-3:]
        self.assertEqual(item["product"], "Note")
        self.assertNotIn("presentation", item)
        self.assertEqual(prepare["message"], encode(NoteMessage.blank()))
        self.assertEqual(prepare["source_id"], self.source_id)
        self.assertFalse(execute["confirmed"])
        self.assertEqual((await self.run_call(self.call("start_rotation")))["outcome"], "started")
        item, prepare, execute = self.operations[-3:]
        self.assertEqual(item["product"], "Note")
        self.assertEqual(prepare["product"], "Note")
        self.assertEqual(prepare["source_id"], self.source_id)
        self.assertEqual(prepare["revision"], "7")
        self.assertNotIn("product", execute)

    async def test_lost_rotation_reply_uses_acknowledged_original_state(self):
        async def lost(actor, payload, admission):
            result = await self.dispatch(actor, payload, admission)
            op = json.loads(payload)["op"]
            if op == "rotation_publish_execute":
                raise OSError("Synthetic lost reply")
            if op == "rotation_publish_original":
                return json.dumps({"result": {"state": "active", "acknowledged_slots": 1}})
            return result

        self.connected.request = lost
        self.assertEqual((await self.run_call(self.call("start_rotation")))["outcome"], "started")
        self.assertEqual(
            [row["op"] for row in self.operations][-2:],
            ["rotation_publish_execute", "rotation_publish_original"],
        )

    async def test_quiet_hours_returns_blocked_without_execute_or_confirmation(self):
        self.quiet = True
        result = await self.run_call(self.call())
        self.assertEqual(result["outcome"], "blocked")
        self.assertNotIn("publish_execute", [row["op"] for row in self.operations])

    async def test_private_content_never_reaches_prepare(self):
        self.private = True
        with self.assertRaises(LibraryError):
            await self.run_call(self.call())
        self.assertNotIn("publish_prepare", [row["op"] for row in self.operations])

    async def test_nonadmin_inactive_and_mid_read_revocation_deny_dispatch(self):
        for admin, active in [(False, True), (True, False)]:
            self.user.is_admin, self.user.is_active = admin, active
            with self.assertRaises(LibraryError):
                await self.run_call(self.call())
        self.user.is_admin = self.user.is_active = True
        self.fail_at = "get"
        with self.assertRaises(LibraryError):
            await self.run_call(self.call())
        self.assertNotIn("publish_prepare", [row["op"] for row in self.operations])

    async def test_hidden_or_reloaded_target_never_admits_a_saved_action(self):
        self.library.scheduler = NS(
            target_visible=lambda _: False, target_visibility_stamp=lambda _: 0
        )
        with self.assertRaises(LibraryError):
            await self.run_call(self.call())
        self.assertNotIn("get", [row["op"] for row in self.operations])
        self.library.scheduler.target_visible = lambda _: True

        async def reload(actor, payload, check):
            result = await self.dispatch(actor, payload, check)
            if json.loads(payload)["op"] == "get":
                self.library.assistant_playground = lambda: None
            return result

        self.connected.request = reload
        with self.assertRaises(LibraryError):
            await self.run_call(self.call())
        self.assertNotIn("publish_prepare", [row["op"] for row in self.operations])

    async def test_unknown_actor_fields_and_missing_exact_target_are_rejected(self):
        with self.assertRaises(LibraryError):
            await self.run_call(self.call(actor="administrator"))
        self.library.assistant_playground = lambda: None
        with self.assertRaises(LibraryError):
            await self.run_call(self.call())
        self.assertNotIn("get", [row["op"] for row in self.operations])

    async def test_refresh_is_read_only_and_rechecks_retired_owner(self):
        self.assertEqual((await self.run_call(self.call("refresh_board")))["outcome"], "refreshed")
        self.assertEqual(self.operations, [])
        self.board.async_request_refresh.side_effect = lambda: setattr(
            self.library, "_stop_task", object()
        )
        with self.assertRaises(LibraryError):
            await self.run_call(self.call("refresh_board"))

    async def test_refresh_requires_one_visible_binding_through_readback(self):
        for product, virtual in (("Flagship", True), ("Flagship", False), ("Note", False)):
            with self.subTest(product=product, virtual=virtual):
                self.board.product, self.board.virtual = product, virtual
                transaction = NS(hiding={"native"}, visibility_generation={})
                self.hass.data["vestahome_board_settings"] = NS(
                    state=NS(is_visible=lambda _: True), management=NS(transaction=transaction)
                )
                refresh = self.board.async_request_refresh = AsyncMock()
                with self.assertRaises(LibraryError):
                    await self.run_call(self.call("refresh_board"))
                refresh.assert_not_awaited()
                transaction.hiding.clear()
                generations = transaction.visibility_generation
                refresh.side_effect = lambda stamps=generations: stamps.update(native=2)
                with self.assertRaises(LibraryError):
                    await self.run_call(self.call("refresh_board"))
                refresh.assert_awaited_once()
                refresh.side_effect = None
                result = await self.run_call(self.call("refresh_board"))
                self.assertEqual(result["outcome"], "refreshed")
                refresh.side_effect = lambda: setattr(self, "entry", NS(entry_id="native"))
                with self.assertRaises(LibraryError):
                    await self.run_call(self.call("refresh_board"))

    async def test_schedule_read_projects_metadata_and_drops_private_source(self):
        entries = [
            dict(job(), message="PRIVATE CONTENT", options={}),
            dict(job(), id="private", ownership={"private": True}),
        ]
        self.library.service._schedules = NS(
            read_native_targets=lambda _targets, *, status: dict(state="ready", entries=entries)
        )
        self.library.service._read = AsyncMock(side_effect=lambda method: method())
        rows, targets = await NativeRead(self.hass).schedules(active_for={"target"})
        self.assertEqual(len(rows), 1)
        self.assertNotIn("message", rows[0])
        self.assertEqual(targets, {"target": "target"})


class NativeDeviceFixture:
    def register_services(self, hass):
        registered = {}

        def register(_hass, domain, name, handler, _schema, **options):
            self.assertEqual(domain, "vestahome")
            self.assertEqual(options["supports_response"], "optional")
            registered[name] = handler

        modules = {
            "probatio": NS(
                Required=lambda key: key, Optional=lambda key: key, Schema=lambda fields: fields
            ),
            "homeassistant.core": NS(SupportsResponse=NS(OPTIONAL="optional")),
            "homeassistant.exceptions": NS(HomeAssistantError=RuntimeError),
            "homeassistant.helpers.service": NS(async_register_admin_service=register),
        }
        self.enterContext(patch.dict(sys.modules, modules))
        native_actions.setup(hass)
        self.assertEqual(set(registered), native_actions.SERVICES)
        return registered

    def trigger_devices(self, entry_id="entry"):
        from custom_components.vestahome.board_native import register_playground_device
        from custom_components.vestahome.const import CONF_PLAYGROUND, PLAYGROUND_UNIQUE_ID

        off = dict.fromkeys(activity.DEFAULTS, False)
        entry = NS(
            entry_id=entry_id,
            domain="vestahome",
            title="Synthetic Playground",
            data={CONF_PLAYGROUND: True},
            unique_id=PLAYGROUND_UNIQUE_ID,
            options={activity.OPTION: off, activity.NOTE_OPTION: off},
        )
        devices, by_id = {}, {}

        def register(*, config_entry_id, identifiers, entry_type, name, **_):
            self.assertEqual(config_entry_id, entry.entry_id)
            self.assertEqual(entry_type, "service")
            ((domain, target),) = identifiers
            self.assertEqual(domain, entry.domain)
            if target in devices:
                devices[target].name = name
                return devices[target]
            row = NS(
                id=str(uuid4()),
                identifiers=identifiers,
                config_entries={config_entry_id},
                name=name,
            )
            devices[target] = by_id[row.id] = row
            return row

        registry = NS(
            async_get_or_create=register,
            async_get=by_id.get,
            async_get_device_by_identifier=lambda identity, owner: (
                devices.get(identity[1]) if owner == entry.entry_id else None
            ),
        )
        hass = NS(
            config_entries=NS(
                async_get_entry={entry_id: entry}.get, async_entries=lambda _: [entry]
            ),
            data={},
            bus=NS(async_fire=Mock()),
        )
        attached = AsyncMock(return_value="unsubscribe")
        event = NS(TRIGGER_SCHEMA=lambda value: value, async_attach_trigger=attached)
        # Import the complete adapter. Only the native HA schema and attachment seams are fake.
        self.enterContext(
            patch.dict(
                sys.modules,
                {
                    "probatio": NS(
                        Required=lambda value: value, In=lambda value: value, Invalid=ValueError
                    ),
                    "homeassistant.components.device_automation": NS(
                        DEVICE_TRIGGER_BASE_SCHEMA=NS(extend=lambda _: lambda value: value)
                    ),
                    "homeassistant.components.homeassistant.triggers": NS(event=event),
                    "homeassistant.helpers": NS(
                        device_registry=NS(
                            async_get=lambda _: registry, DeviceEntryType=NS(SERVICE="service")
                        )
                    ),
                },
            )
        )
        register_playground_device(hass, entry)
        spec = importlib.util.spec_from_file_location(
            "custom_components.vestahome.device_trigger", ROOT / "device_trigger.py"
        )
        adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter)
        self.services = self.register_services(hass)
        return adapter, hass, entry, devices, attached

    async def schedule_events(self, target, *, note=False):

        adapter, hass, entry, devices, attached = self.trigger_devices("synthetic")
        for key in (activity.OPTION, activity.NOTE_OPTION):
            entry.options[key] = dict(entry.options[key], schedule=True)
        identity = NOTE_HISTORY_TARGET if note else entry.entry_id
        target.publication_events = PublicationEvents(hass, identity, virtual=True)
        if note:
            target._activity = target.publication_events.notify
        rules = {}
        for key, device in devices.items():
            config = dict(device_id=device.id, type="schedule_skipped")
            await adapter.async_attach_trigger(hass, config, "action", "info")
            rules[key] = attached.await_args.args[1]
        triggers, records, attempts = [], [], []

        def fire(event, data, **_):
            if event == activity.EVENT and data["kind"] == "schedule_skipped":
                records.append((data["device_id"], data.get("reason")))
            if event in {"vestahome_publish_blocked", "vestahome_published"}:
                attempts.append(event)
            for key, rule in rules.items():
                if event == rule["event_type"] and rule["event_data"].items() <= data.items():
                    triggers.append(key)

        hass.bus.async_fire.side_effect = fire
        return NS(
            entry=entry,
            identity=identity,
            device=devices[identity].id,
            triggers=triggers,
            records=records,
            attempts=attempts,
        )


class NativeDeviceTriggerTests(NativeDeviceFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_native_registration_declares_optional_results_and_surfaces_failures(self):
        handler = self.register_services(NS(data={}))["publish_saved_board"]
        with patch.object(
            native_actions, "execute", return_value={"outcome": "published"}
        ) as execute:
            self.assertEqual((await handler(NS(return_response=True)))["outcome"], "published")
            execute.side_effect = OSError("Synthetic private exception")
            result = await handler(NS(return_response=True))
            self.assertEqual(result["outcome"], "uncertain")
            self.assertTrue(result["operation_id"])
            self.assertNotIn("Synthetic", str(result))
            with self.assertRaises(RuntimeError):
                await handler(NS(return_response=False))

    async def test_registered_refresh_checks_exact_sibling_before_and_after_dispatch(self):
        from custom_components.vestahome.domain.message import LogicalMessage
        from custom_components.vestahome.library_host import DATA_KEY
        from custom_components.vestahome.note_playground import NotePlayground
        from tests.test_note_playground import MemoryStore, frame_with, publish_frame

        _, hass, entry, devices, _ = self.trigger_devices()
        handler = self.services["refresh_board"]
        admin = NS(is_admin=True, is_active=True)
        hass.auth = NS(async_get_user=AsyncMock(return_value=admin))
        store = MemoryStore()

        def notify(kind, **details):
            activity.emit(hass, NOTE_HISTORY_TARGET, kind, note=True, **details)

        note = NotePlayground(store, activity=notify)
        read = AsyncMock(wraps=store.async_load_current)
        store.async_load_current = read
        hass.data[DATA_KEY] = NS(
            _stop_task=None,
            service=NS(backup_paused=False),
            connected_library=None,
            note_playground=note,
        )
        read_primary = AsyncMock(
            return_value=NS(message=LogicalMessage.blank(), published_utc=None)
        )
        primary = virtual_fixture.playground_type()(
            NS(
                service=NS(history_configured=False, async_get_playground=read_primary),
                async_start=AsyncMock(),
            ),
            target_id=entry.entry_id,
            hass=hass,
        )
        websocket = NS(
            _loaded_board=lambda _, key: (entry, primary) if key == entry.entry_id else None
        )
        self.enterContext(
            patch.dict(sys.modules, {"custom_components.vestahome.websocket": websocket})
        )

        async def refresh(**data):
            response = await handler(
                NS(
                    service="refresh_board",
                    data=data,
                    return_response=True,
                    context=NS(user_id="synthetic"),
                )
            )
            return response["outcome"]

        sibling = devices[NOTE_HISTORY_TARGET]
        with patch(
            "custom_components.vestahome.board_settings_host.board_visible", return_value=False
        ):
            self.assertEqual(await refresh(device_id=devices[entry.entry_id].id), "blocked")
            self.assertEqual(await refresh(device_id=sibling.id), "refreshed")
        read.assert_awaited_once()
        read_primary.assert_not_awaited()
        self.assertEqual(await refresh(device_id=devices[entry.entry_id].id), "refreshed")
        self.assertEqual(await refresh(config_entry_id=entry.entry_id), "refreshed")
        self.assertEqual(await refresh(), "blocked")
        self.assertEqual(
            await refresh(device_id=sibling.id, config_entry_id=entry.entry_id), "blocked"
        )
        self.assertEqual(await refresh(device_id="unknown"), "blocked")
        admin.is_admin = False
        self.assertEqual(await refresh(device_id=sibling.id), "blocked")
        read.assert_awaited_once()
        admin.is_admin = True
        hass.bus.async_fire.assert_not_called()
        await publish_frame(note, 0, frame_with("A"))
        self.assertEqual(await refresh(device_id=sibling.id), "refreshed")
        await publish_frame(NotePlayground(store), 1, frame_with("B"))
        await note.snapshot()
        await note.settings_snapshot()
        hass.bus.async_fire.assert_not_called()
        for _ in range(2):
            self.assertEqual(await refresh(device_id=sibling.id), "refreshed")
        read_primary.return_value = NS(
            message=LogicalMessage([["Heart"] * 22 for _ in range(6)]), published_utc=None
        )
        for _ in range(2):
            self.assertEqual(await refresh(device_id=devices[entry.entry_id].id), "refreshed")
        self.assertEqual(
            [call.args for call in hass.bus.async_fire.call_args_list],
            [
                (
                    native_board_events.EVENT,
                    dict(
                        version=1,
                        entry_id=NOTE_HISTORY_TARGET,
                        config_entry_id=entry.entry_id,
                        kind="observed",
                    ),
                ),
                (native_board_events.EVENT, dict(version=1, entry_id="entry", kind="observed")),
            ],
        )
        hass.bus.async_fire.reset_mock()
        await publish_frame(NotePlayground(store), 2, frame_with("C"))
        hass.data[DATA_KEY].note_playground = NotePlayground(store, activity=notify)
        self.assertEqual(await refresh(device_id=sibling.id), "refreshed")
        await publish_frame(NotePlayground(store), 3, frame_with("D"))

        async def retired():
            sibling.config_entries.clear()
            return await store.async_load()

        read.side_effect = retired
        self.assertEqual(await refresh(device_id=sibling.id), "blocked")
        self.assertEqual(read_primary.await_count, 4)
        hass.bus.async_fire.assert_not_called()

    async def test_connection_triggers_require_physical_read_evidence_for_either_product(self):
        from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
        from custom_components.vestahome.errors import CannotConnect
        from tests.test_publish_action_adapters import coordinator_type

        adapter, hass, entry, devices, attached = self.trigger_devices()
        health = {"connection_lost", "connection_restored"}
        for device in devices.values():
            for kind in health:
                config = dict(device_id=device.id, type=kind)
                with self.assertRaises(ValueError):
                    await adapter.async_validate_trigger_config(hass, config)
                with self.assertRaises(ValueError):
                    await adapter.async_attach_trigger(hass, config, "action", "info")
        attached.assert_not_awaited()
        device = devices[entry.entry_id]
        entry.unique_id = "synthetic-physical"
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            entry.data = {"product": product}
            triggers = await adapter.async_get_triggers(hass, device.id)
            rules = {}
            for item in triggers:
                if item["type"] in health:
                    await adapter.async_validate_trigger_config(hass, item)
                    await adapter.async_attach_trigger(hass, item, "action", "info")
                    rules[item["type"]] = attached.await_args.args[1]
            self.assertEqual(set(rules), health)
            send = AsyncMock()
            read = AsyncMock(side_effect=[frame, CannotConnect(), CannotConnect(), frame, frame])
            coordinator = coordinator_type(send, read)(hass, entry, object())
            hass.bus.async_fire.reset_mock()
            await coordinator._async_update_data()
            for count in (0, 1):
                with self.assertRaises(RuntimeError):
                    await coordinator._async_update_data()
                self.assertEqual(hass.bus.async_fire.call_count, count)
            for _ in range(2):
                await coordinator._async_update_data()
            self.assertEqual(hass.bus.async_fire.call_count, 2)
            for fired, kind in zip(
                hass.bus.async_fire.call_args_list,
                ("connection_lost", "connection_restored"),
                strict=True,
            ):
                self.assertEqual(fired.args[0], rules[kind]["event_type"])
                self.assertEqual(fired.args[1], {"version": 1, **rules[kind]["event_data"]})
            send.assert_not_awaited()

    async def test_trigger_is_device_entry_scoped_and_uses_native_event_attachment(self):
        from custom_components.vestahome.board_native import register_playground_device
        from custom_components.vestahome.publication_activity import PublicationActivity

        adapter, hass, entry, devices, attached = self.trigger_devices()
        self.assertEqual(set(devices), {"entry", NOTE_HISTORY_TARGET})
        rules = {}
        publication = {"published", "publish_blocked", "publish_failed"}
        for target, device in devices.items():
            triggers = await adapter.async_get_triggers(hass, device.id)
            self.assertEqual(
                {item["type"] for item in triggers},
                publication
                | {
                    "observed",
                    "schedule_skipped",
                    "rotation_started",
                    "rotation_completed",
                    "rotation_interrupted",
                },
            )
            for item in triggers:
                self.assertEqual(await adapter.async_validate_trigger_config(hass, item), item)
                unsubscribe = await adapter.async_attach_trigger(hass, item, "action", "info")
                self.assertEqual(unsubscribe, "unsubscribe")
                rules[target, item["type"]] = attached.await_args.args[1]
        # Re-register with the same IDs while a saved automation still owns
        # its original filters. Equal aliases must never join the two routes.
        identities = {target: device.id for target, device in devices.items()}
        for device in devices.values():
            device.name_by_user = "Shared alias"
        entry.title = "Changed entry"
        register_playground_device(hass, entry)
        self.assertEqual({target: device.id for target, device in devices.items()}, identities)
        self.assertEqual(devices[entry.entry_id].name, "Changed entry")
        self.assertEqual(devices[NOTE_HISTORY_TARGET].name, "Playground Assistant Note")
        for note in (False, True):
            retained = PublicationActivity(
                str(uuid4()), entry.entry_id, note, "manual", datetime.now(UTC).isoformat()
            )
            self.assertTrue(activity.deliver_publication(hass, retained))
        hass.bus.async_fire.assert_not_called()
        origin = object()
        context = activity.CONTEXT.set(origin)
        self.addCleanup(activity.CONTEXT.reset, context)
        for target, kind in rules:
            hass.bus.async_fire.reset_mock()
            note = target == NOTE_HISTORY_TARGET
            if kind in publication:
                PublicationEvents(hass, target, virtual=True).emit(
                    str(uuid4()), kind, activity=False
                )
            else:
                activity.emit(hass, target, kind, context=origin, note=note)
            hass.bus.async_fire.assert_called_once()
            fired = hass.bus.async_fire.call_args
            self.assertIs(fired.kwargs["context"], origin)
            event_type, data = fired.args
            self.assertEqual(
                event_type,
                "vestahome_" + kind
                if not note and kind in publication
                else native_board_events.EVENT,
            )
            self.assertEqual(data["entry_id"], target)
            if note:
                self.assertEqual(data["config_entry_id"], entry.entry_id)
                self.assertEqual(
                    rules[target, kind]["event_data"]["config_entry_id"], entry.entry_id
                )
            matching = [
                key
                for key, rule in rules.items()
                if rule["event_type"] == event_type and rule["event_data"].items() <= data.items()
            ]
            self.assertEqual(matching, [(target, kind)])

    async def test_device_triggers_reject_detached_ambiguous_or_foreign_targets(self):

        adapter, hass, entry, devices, attached = self.trigger_devices()
        primary, note = devices[entry.entry_id], devices[NOTE_HISTORY_TARGET]
        primary.config_entries.clear()
        note.identifiers.update(primary.identifiers)
        for device_id in ("missing", primary.id, note.id):
            config = {"device_id": device_id, "type": "published"}
            self.assertEqual(await adapter.async_get_triggers(hass, device_id), [])
            with self.assertRaises(ValueError):
                await adapter.async_validate_trigger_config(hass, config)
            with self.assertRaises(ValueError):
                await adapter.async_attach_trigger(hass, config, "action", "info")
        note.identifiers.difference_update(primary.identifiers)
        entry.data.clear()
        self.assertEqual(await adapter.async_get_triggers(hass, note.id), [])
        attached.assert_not_awaited()

    async def test_calendar_is_read_only_and_filters_native_board(self):
        class Coordinator:
            def __init__(self, coordinator, **_kwargs):
                self.coordinator = coordinator

        namespace = dict(
            CoordinatorEntity=Coordinator,
            CalendarEntity=object,
            callback=lambda function: function,
            visible_now=visible_now,
            visibility_stamp=visibility_stamp,
            CalendarEvent=lambda **fields: NS(**fields),
            DOMAIN="vestahome",
            HomeAssistantError=lambda *, translation_domain, translation_key: RuntimeError(
                f"{translation_domain}:{translation_key}"
            ),
            device_info=lambda _: {},
            owner=lambda *_, **__: NS(last_update_success=True, data={"next_publication": None}),
            board_display_name=board_display_name,
            calendar_events=AsyncMock(
                return_value=schedule_occurrences(
                    [
                        {**job(), "author": "Scheduler", "publication_type": "board"},
                        {
                            **job(local="2026-11-25T13:00", repeat="daily"),
                            "id": "private",
                            "private": True,
                            "author": "Private scheduler",
                            "publication_type": "rotation",
                        },
                        {
                            **job(local="2026-11-25T14:00", repeat="weekly"),
                            "id": "public-rotation",
                            "publication_type": "rotation",
                        },
                    ],
                    {"target": "native"},
                    datetime(2026, 11, 25, tzinfo=UTC),
                    datetime(2026, 11, 26, tzinfo=UTC),
                )
            ),
        )
        calendar = production_body(ROOT / "calendar.py", "BoardScheduleCalendar", namespace)
        entry = NS(entry_id="native", title="Test board", data={}, runtime_data=NS(closed=False))
        device = NS(name_by_user=None)
        settings = BoardSettingsHost(None)
        settings.management = NS(
            transaction=NS(hiding=frozenset(), visibility_generation={}),
            native=NS(devices=NS(async_get_device_by_identifier=lambda *_: device)),
        )
        hass = NS(data={BOARD_SETTINGS_KEY: settings})
        entity = calendar(hass, entry)
        entity.coordinator.data["visibility_stamp"] = board_visibility_stamp(hass, entry.entry_id)
        self.assertTrue(entity._attr_has_entity_name)
        self.assertIsNone(entity._attr_name)
        start = datetime(2026, 11, 25, tzinfo=UTC)
        events = await entity.async_get_events(None, start, start + timedelta(days=1))
        self.assertEqual(events[0].summary, "Scheduled board publication")
        self.assertEqual(
            events[0].description,
            "Target board: Test board\nScheduled by: Scheduler\nPublication type: Board",
        )
        self.assertEqual(events[1].summary, "Private scheduled publication")
        self.assertEqual(
            events[1].description,
            "Target board: Test board\nRepeats: Daily",
        )
        self.assertEqual(
            events[2].description,
            "Target board: Test board\nRepeats: Weekly\nPublication type: Rotation",
        )
        self.assertEqual(entity._attr_supported_features, 0)
        self.assertFalse(hasattr(entity, "async_create_event"))
        device.name_by_user = "Hallway"
        renamed = await entity.async_get_events(None, start, start + timedelta(days=1))
        self.assertEqual(renamed[1].description.splitlines()[0], "Target board: Hallway")
        self.assertEqual([row.uid for row in events], [row.uid for row in renamed])
        entry.runtime_data = object()
        with self.assertRaisesRegex(RuntimeError, "^vestahome:schedule_calendar_unavailable$"):
            await entity.async_get_events(None, start, start + timedelta(days=1))

    async def test_calendar_labels_follow_current_scope_without_inventing_events(self):
        class Coordinator:
            def __init__(self, coordinator, **_kwargs):
                self.coordinator = coordinator
                self.entity_id = "calendar.test"

        start = datetime.now(UTC) - timedelta(seconds=8)
        future = start + timedelta(days=2)
        note = NS(visibility_epoch=1)
        board = NS(entry_id="same-entry", runtime_data=NS(closed=False))
        state = NS(last_update_success=True, data={})
        registry_row = NS(hidden_by=None, translation_key="schedule", name="User name")
        update = Mock(side_effect=lambda _, **changes: vars(registry_row).update(changes))
        registry = NS(async_get=lambda _: registry_row, async_update_entity=update)
        calendar = production_body(
            ROOT / "calendar.py",
            "BoardScheduleCalendar",
            dict(
                CoordinatorEntity=Coordinator,
                CalendarEntity=object,
                CalendarEvent=lambda **fields: NS(**fields),
                device_info=lambda _: {},
                note_device_info=lambda: {},
                owner=lambda *_, **__: state,
                callback=lambda function: function,
                er=NS(async_get=lambda _: registry, RegistryEntryHider=NS(INTEGRATION="auto")),
                datetime=datetime,
                UTC=UTC,
                timedelta=timedelta,
                visible_now=visible_now,
                visibility_stamp=visibility_stamp,
                NOTE_HISTORY_TARGET=NOTE_HISTORY_TARGET,
            ),
        )
        for virtual_note in (False, True):
            hass = NS(data={STORAGE_KEY: note})
            entity = calendar(hass, board, note=virtual_note)
            identity = entity._attr_unique_id
            data = state.data = dict(
                next_publication=None,
                visible=True,
                visibility_stamp=entity._visibility_stamp(),
                rotation="idle",
            )

            def verify(label, *, data=data, entity=entity, identity=identity, **values):
                data.update(values)
                entity._sync_visibility(write_state=False)
                expected = "schedule" if label == "none_scheduled" else f"schedule_{label}"
                self.assertEqual(registry_row.translation_key, expected)
                self.assertEqual(entity.extra_state_attributes, {"schedule_status": label})
                self.assertEqual(registry_row.name, "User name")
                self.assertEqual(entity._attr_unique_id, identity)
                update.reset_mock()
                entity._sync_visibility(write_state=False)
                update.assert_not_called()

            verify("none_scheduled")
            self.assertIsNone(entity.event)
            verify("paused", all_paused=True)
            self.assertIsNone(entity.event)
            verify("scheduled", all_paused=False, next_publication=future)
            self.assertEqual(entity.event.start, future)
            verify("in_progress", current_start=start)
            self.assertEqual(entity.event.start, start)
            self.assertEqual(entity.event.end, start + timedelta(minutes=1))
            verify("scheduled", current_start=start - timedelta(minutes=1))
            self.assertEqual(entity.event.start, future)
            verify("in_progress", current_start=None, rotation="running", next_publication=None)
            self.assertIsNone(entity.event)
            if virtual_note:
                verify("hidden", visible=False, next_publication=future)
                self.assertIsNone(entity.event)
                self.assertEqual(await entity.async_get_events(hass, start, future), [])
                self.assertEqual(registry_row.hidden_by, "auto")
                verify("scheduled", visible=True, rotation="idle")
                self.assertIsNone(registry_row.hidden_by)
                note.visibility_epoch += 1
                self.assertFalse(entity.available)
                self.assertIsNone(entity.event)
            state.last_update_success = False
            self.assertFalse(entity.available)
            self.assertIsNone(entity.event)
            self.assertEqual(entity.extra_state_attributes["schedule_status"], "unavailable")
            state.last_update_success = True

    async def test_calendar_follows_board_visibility_and_retires_held_events(self):
        class Coordinator:
            def __init__(self, coordinator, **_kwargs):
                self.coordinator = coordinator
                self.entity_id = "calendar.renamed_board"
                self.async_on_remove = Mock()
                self.async_write_ha_state = Mock()

            async def async_added_to_hass(self):
                pass

        start = datetime.now(UTC) + timedelta(days=1)
        end = start + timedelta(days=1)
        integration, user = object(), object()
        settings = BoardSettingsHost(None)
        transaction = NS(hiding=frozenset(), visibility_generation={})
        settings.management = NS(transaction=transaction)
        hass = NS(data={BOARD_SETTINGS_KEY: settings})
        entry = NS(entry_id="native", runtime_data=NS(closed=False))
        registry_entry = NS(hidden_by=None, translation_key="schedule")
        hass.async_create_task = asyncio.create_task

        def update(entity_id, **changes):
            self.assertEqual(entity_id, "calendar.renamed_board")
            self.assertLessEqual(set(changes), {"hidden_by", "translation_key"})
            vars(registry_entry).update(changes)

        registry = NS(async_get=lambda _: registry_entry, async_update_entity=update)
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(*_):
            entered.set()
            await release.wait()
            return [
                dict(
                    start=start,
                    end=end,
                    private=False,
                    author=None,
                    repeat="once",
                    publication_type=None,
                    uid="old",
                )
            ]

        read = AsyncMock(side_effect=held)
        status = NS(
            last_update_success=True,
            async_request_refresh=AsyncMock(),
            data={
                "next_publication": start,
                "visibility_stamp": board_visibility_stamp(hass, entry.entry_id),
            },
        )
        calendar = production_body(
            ROOT / "calendar.py",
            "BoardScheduleCalendar",
            dict(
                CoordinatorEntity=Coordinator,
                CalendarEntity=object,
                CalendarEvent=lambda **fields: NS(**fields),
                HomeAssistantError=RuntimeError,
                device_info=lambda _: {},
                owner=lambda *_, **__: status,
                callback=lambda function: function,
                er=NS(
                    async_get=lambda _: registry,
                    RegistryEntryHider=NS(INTEGRATION=integration, USER=user),
                ),
                calendar_events=read,
                datetime=datetime,
                UTC=UTC,
                visible_now=visible_now,
                visibility_stamp=visibility_stamp,
                listen_board_visibility=listen_board_visibility,
                timedelta=timedelta,
            ),
        )
        entity = calendar(hass, entry)
        await entity.async_added_to_hass()
        self.assertIs(entity.event.start, start)
        listener = Mock()
        listen_board_visibility(hass, "other", listener)

        async def set_hidden(hidden):
            if hidden:
                transaction.visibility_generation[entry.entry_id] = (
                    transaction.visibility_generation.get(entry.entry_id, 0) + 1
                )
            settings.state = replace(settings.state, hidden=(entry.entry_id,) if hidden else ())

        task = asyncio.create_task(entity.async_get_events(hass, start, end))
        await entered.wait()
        try:
            await settings.run_management(lambda: set_hidden(True))
            self.assertIs(registry_entry.hidden_by, integration)
            self.assertTrue(entity.available)
            self.assertEqual(entity.extra_state_attributes["schedule_status"], "hidden")
            self.assertEqual(registry_entry.translation_key, "schedule_hidden")
            self.assertIsNone(entity.event)
            self.assertEqual(await entity.async_get_events(hass, start, end), [])
            read.assert_awaited_once()
            await settings.run_management(lambda: set_hidden(False))
            self.assertIsNone(registry_entry.hidden_by)
            self.assertFalse(entity.available)
            self.assertIsNone(entity.event)
            self.assertEqual(entity.async_write_ha_state.call_count, 2)
            await asyncio.sleep(0)
            status.async_request_refresh.assert_awaited_once()
            status.data["visibility_stamp"] = board_visibility_stamp(hass, entry.entry_id)
            entity._sync_visibility(write_state=False)
            self.assertTrue(entity.available)
            self.assertEqual(registry_entry.translation_key, "schedule_scheduled")
        finally:
            release.set()
        self.assertEqual(await task, [])
        registry_entry.hidden_by = user
        await settings.run_management(lambda: set_hidden(True))
        await settings.run_management(lambda: set_hidden(False))
        self.assertIs(registry_entry.hidden_by, user)
        remove = entity.async_on_remove.call_args.args[0]
        remove()
        await settings.run_management(lambda: set_hidden(True))
        self.assertEqual(entity.async_write_ha_state.call_count, 4)
        listener.assert_not_called()

        registry_entry.hidden_by = None
        reloaded = calendar(hass, entry)
        await reloaded.async_added_to_hass()
        self.assertIs(registry_entry.hidden_by, integration)
        self.assertEqual(reloaded.extra_state_attributes["schedule_status"], "hidden")
        self.assertIsNone(reloaded.event)
        self.assertEqual(await reloaded.async_get_events(hass, start, end), [])

    async def test_status_values_are_content_free_cached_and_retire_with_the_board(self):
        class Coordinator:
            def __class_getitem__(cls, _item):
                return cls

            def __init__(self, coordinator, **_kwargs):
                self.coordinator = coordinator

        namespace = dict(
            CoordinatorEntity=Coordinator,
            NativeStatus=object,
            SensorEntity=object,
            SensorDeviceClass=NS(TIMESTAMP="timestamp", ENUM="enum"),
            EntityCategory=NS(DIAGNOSTIC="diagnostic"),
            as_local=lambda instant: instant.astimezone(timezone(timedelta(hours=-5), "EST")),
            device_info=lambda _: {},
            note_device_info=lambda: {"model": "Playground Note"},
        )
        sensor = production_body(ROOT / "native_status.py", "BoardStatusSensor", namespace)
        observed = datetime(2026, 11, 25, tzinfo=UTC)
        status = NS(
            entry=NS(entry_id="board"),
            note=False,
            current=lambda: True,
            board=NS(last_update_success=True, last_observed_at=observed),
            published=None,
            data={"rotation": "running", "next_publication": observed},
            last_update_success=True,
        )
        values = {
            key: sensor(status, key)
            for key in (
                "connection_status",
                "last_observation",
                "last_publication",
                "rotation",
                "next_publication",
                "next_publication_summary",
            )
        }
        self.assertEqual(values["connection_status"].native_value, "ready")
        self.assertIs(values["last_observation"].native_value, observed)
        self.assertIsNone(values["last_publication"].native_value)
        status.board.virtual = True
        self.assertIs(values["last_publication"].native_value, observed)
        self.assertEqual(values["rotation"].native_value, "running")
        self.assertIs(values["next_publication"].native_value, observed)
        self.assertEqual(values["next_publication_summary"].native_value, "2026-11-24 19:00 EST")
        self.assertEqual(values["next_publication"]._attr_unique_id, "board_next_publication")
        self.assertEqual(values["next_publication"]._attr_device_class, "timestamp")
        self.assertEqual(values["next_publication"]._attr_entity_category, "diagnostic")
        self.assertFalse(values["next_publication"]._attr_entity_registry_visible_default)
        status.data["next_publication"] = None
        self.assertIsNone(values["next_publication"].native_value)
        self.assertEqual(values["next_publication_summary"].native_value, "None scheduled")
        status.last_update_success = False
        self.assertFalse(values["next_publication_summary"].available)
        self.assertIsNone(values["next_publication_summary"].native_value)
        status.last_update_success = True
        del status.data["next_publication"]
        self.assertIsNone(values["next_publication_summary"].native_value)
        self.assertTrue(
            all(not hasattr(row, "_attr_extra_state_attributes") for row in values.values())
        )
        status.current = lambda: False
        self.assertTrue(all(not row.available for row in values.values()))

        note = NS(visibility_epoch=1, last_observed_at=observed)
        status.note = True
        status.current = lambda: True
        status.published = None
        status.data = {
            "visible": True,
            "visibility_stamp": (note, 1),
            "rotation": "idle",
            "next_publication": observed,
        }
        note_values = {key: sensor(status, key) for key in values}
        self.assertTrue(
            all(row._attr_unique_id.startswith("board_note_") for row in note_values.values())
        )
        self.assertEqual(note_values["connection_status"].native_value, "ready")
        self.assertIs(note_values["last_observation"].native_value, observed)
        self.assertIs(note_values["last_publication"].native_value, observed)
        note.last_observed_at = observed + timedelta(minutes=1)
        self.assertIs(note_values["last_observation"].native_value, note.last_observed_at)
        self.assertIs(note_values["last_publication"].native_value, note.last_observed_at)
        self.assertEqual(note_values["rotation"].native_value, "idle")
        self.assertIs(note_values["next_publication"].native_value, observed)
        summary = note_values["next_publication_summary"]
        self.assertEqual(summary.native_value, "2026-11-24 19:00 EST")
        status.data["next_publication"] = None
        self.assertEqual(summary.native_value, "None scheduled")
        self.assertIsNone(note_values["next_publication"].native_value)
        note.visibility_epoch += 1
        self.assertEqual(note_values["connection_status"].native_value, "unavailable")
        self.assertIsNone(note_values["last_observation"].native_value)
        self.assertIsNone(note_values["last_publication"].native_value)
        self.assertIsNone(note_values["next_publication"].native_value)
        self.assertIsNone(summary.native_value)

    def test_native_empty_status_labels_preserve_the_idle_enum(self):
        for path in ("strings.json", "translations/en.json"):
            entities = json.loads((ROOT / path).read_text(encoding="utf-8"))["entity"]
            calendar = entities["calendar"]["schedule"]
            self.assertNotIn("name", calendar)
            for key, label in (
                ("schedule", "None scheduled"),
                ("schedule_scheduled", "Scheduled"),
                ("schedule_in_progress", "In progress"),
                ("schedule_paused", "Paused"),
                ("schedule_hidden", "Hidden"),
            ):
                item = entities["calendar"][key]
                self.assertNotIn("name", item)
                self.assertEqual(item["state"]["off"], label)
                self.assertEqual(
                    item["state"]["on"], "Hidden" if label == "Hidden" else "In progress"
                )
            sensors = entities["sensor"]
            self.assertEqual(sensors["rotation"]["state"]["idle"], "None active")
            self.assertEqual(
                sensors["next_publication_summary"]["name"], "Next scheduled publication"
            )

    async def test_connection_sensor_updates_card_visibility_without_changing_health(self):
        settings = BoardSettingsHost(None)
        hass = NS(data={BOARD_SETTINGS_KEY: settings})
        settings.management = NS(transaction=NS(hiding=frozenset()))

        class BoardEntity:
            def __init__(self, entry, _key):
                self.hass = hass
                self.coordinator = entry.runtime_data
                self.async_on_remove = Mock()
                self.async_write_ha_state = Mock()

            async def async_added_to_hass(self):
                pass

        kind = production_body(
            ROOT / "binary_sensor.py",
            "BoardConnection",
            dict(
                BoardEntity=BoardEntity,
                BinarySensorEntity=object,
                BinarySensorDeviceClass=NS(CONNECTIVITY="connectivity"),
                board_visible=board_visible,
                listen_board_visibility=listen_board_visibility,
            ),
        )
        connection = kind(NS(entry_id="physical", runtime_data=NS(last_update_success=True)))
        await connection.async_added_to_hass()
        self.assertEqual(connection.extra_state_attributes, {"vestahome_visible": True})

        async def hide():
            settings.state = replace(settings.state, hidden=("physical",))

        await settings.run_management(hide)
        connection.async_write_ha_state.assert_called_once()
        self.assertEqual(connection.extra_state_attributes, {"vestahome_visible": False})
        self.assertTrue(connection.is_on)
        connection.async_on_remove.call_args.args[0]()


class NativeRotationOwnerTests(
    runtime_fixture.RotationRuntimeFixture, unittest.IsolatedAsyncioTestCase
):
    """Exercise actual SQL run evidence and precommit fences with a fake HA boundary."""

    async def test_real_schedule_store_state_projects_to_calendar_and_next_timestamp(self):
        from custom_components.vestahome.schedule_store import ScheduleStore

        store = ScheduleStore(self.path.with_name("publication.sqlite3"))
        state = await self.call(store.initialize)
        payload = schedule_fixture.request(
            state,
            id=str(uuid4()),
            definition=schedule_fixture.definition(local="2026-11-25T12:00"),
            override_quiet=False,
        )
        state = await self.call(store.mutate, payload, datetime(2026, 11, 24, tzinfo=UTC), "UTC")
        self.assertEqual(state["entries"][0]["state"], "active")
        owner = NS(
            _stop_task=None,
            connected_schedules=None,
            service=NS(
                backup_paused=False, _schedules=store, _read=self.call, attribution_store=None
            ),
        )
        hass = NS(data={"vestahome_library": owner})
        start = datetime(2026, 11, 25, tzinfo=UTC)
        events = await calendar_events(hass, "synthetic", start, start + timedelta(days=1))
        self.assertEqual(len(events), 1)
        rows, targets = await NativeRead(hass).schedules(active_for={"synthetic"})
        self.assertEqual(
            schedule_statuses(rows, targets, start)["synthetic"][0],
            start + timedelta(hours=12),
        )

    def native_owner(self):
        from custom_components.vestahome.publication_author import assistant_group

        collection = str(uuid4())
        self.run = replace(self.run, group=assistant_group(collection))
        board = NS(closed=False)
        binding = NS(available={str(self.run.target)}, native={str(self.run.target): "native"})
        access = NS(check=Mock(), decision=lambda *_: "Allowed")

        def transaction(operation, *, access, rotation, write=False, before_commit=None):
            self.assertTrue(rotation)
            return self.transaction(
                lambda records: operation(NS(records=records)),
                write=write,
                before_commit=before_commit,
            )

        connected = NS(
            authority=NS(capture=lambda _: access), repository=NS(_transaction=transaction)
        )
        host = NS(
            closed=False,
            runtime=self.runtime,
            connected=connected,
            resolve=lambda _: board,
            call=self.call,
            available=self.store.available,
        )
        owner = NS(
            connected_rotations=host,
            connected_schedules=NS(bindings=lambda: binding),
            service=NS(_gateway_fences=set(), _startup_collection=collection),
        )
        return owner, board, collection, access

    async def stop(self, owner, board, collection, check=lambda: None):
        return await native_actions.stop_rotation(
            owner, object(), check, str(self.run.target), collection, str(uuid4()), "native", board
        )

    async def test_cold_status_uses_exact_connected_targets_without_creating_publication(self):
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )

        owner, *_ = self.native_owner()
        owner._stop_task = None
        owner.service.backup_paused = False
        host = owner.connected_rotations
        host.store = self.store
        queried = []

        async def read_only(call, *, read):
            self.assertTrue(read)
            queried.append(str(call.args[0]))
            return await self.call(call)

        host.connected._call = read_only
        owner.assistant_playground = lambda: AssistantPlaygroundTarget(
            virtual_id, "virtual", "Heart"
        )
        owner.shared_settings = NS(host=NS(store=NS(context=("installation_a",))))
        virtual_id = assistant_playground_identity("installation_a")
        reader = NativeRead(NS(data={"vestahome_library": owner}))
        publication = self.path.with_name("publication.sqlite3")
        self.assertFalse(publication.exists())
        for entry in ("native", "virtual", NOTE_HISTORY_TARGET):
            self.assertEqual(await reader.rotation_status(entry), "idle")
        self.assertIsNone(await reader.rotation_status("unbound"))
        self.assertEqual(
            queried, [str(self.run.target), virtual_id, VIRTUAL_NOTE_PLAYBACK_TARGET_ID]
        )
        self.assertFalse(publication.exists())
        self.assertFalse(self.runtime.initialized)
        self.assertEqual(self.sent, [])

    async def test_cold_status_does_not_resume_interrupt_or_hide_a_retained_claim(self):
        from custom_components.vestahome.domain.rotation_execution import RunStatus

        owner, *_ = self.native_owner()
        owner._stop_task = None
        owner.service.backup_paused = False
        host = owner.connected_rotations
        host.store = self.store

        async def read_only(call, *, read):
            self.assertTrue(read)
            return await self.call(call)

        host.connected._call = read_only
        reader = NativeRead(NS(data={"vestahome_library": owner}))
        await self.runtime.start(self.run)
        self.assertEqual(await reader.rotation_status("native"), "running")
        await self.call(self.store.claim, self.run.id, 5 * runtime_fixture.TICKS_PER_MINUTE)
        host.runtime = NS(initialized=False, closed=False)
        original = await self.call(self.store.original, self.run.id)
        self.assertIsNone(await reader.rotation_status("native"))
        self.assertEqual(await self.call(self.store.original, self.run.id), original)
        uncertain = await self.call(self.store.end, self.run.id, RunStatus.INTERRUPTED)
        self.assertIsNone(await reader.rotation_status("native"))
        host.runtime = self.runtime
        self.assertEqual(await reader.rotation_status("native"), "uncertain")
        self.assertEqual(await self.call(self.store.original, self.run.id), uncertain)
        self.assertEqual(len(self.sent), 1)

    async def test_active_status_is_metadata_only_and_does_not_hydrate_definition(self):
        from custom_components.vestahome import rotation_run_records

        await self.runtime.start(self.run)
        with patch.object(
            rotation_run_records.codec,
            "from_json",
            side_effect=AssertionError("No source hydration"),
        ):
            self.assertEqual(
                str(await self.call(self.store.active_status, self.run.target)), "active"
            )

    async def test_retained_terminal_status_is_idle_without_poisoning_library_admission(self):
        from custom_components.vestahome import rotation_run_records
        from custom_components.vestahome.domain.rotation_execution import RunStatus
        from custom_components.vestahome.library_service import LibraryService

        service = LibraryService(self.library, self.call)
        self.addAsyncCleanup(service.async_close)
        await service.async_start()
        for status in RunStatus:
            if status in {RunStatus.ACTIVE, RunStatus.UNCERTAIN}:
                continue
            with self.subTest(status=status):
                self.run = replace(self.run, id=uuid4())
                await self.runtime.start(self.run)
                if status == RunStatus.ACKNOWLEDGED:
                    await self.call(
                        self.store.claim, self.run.id, 5 * runtime_fixture.TICKS_PER_MINUTE
                    )
                    uncertain = await self.call(self.store.end, self.run.id, RunStatus.INTERRUPTED)
                    await self.call(self.store.acknowledge, uncertain.id, uncertain.revision)
                else:
                    await self.call(self.store.end, self.run.id, status)
                original = await self.call(self.store.original, self.run.id)
                self.assertEqual(original.status, status)
                # The startup validator deliberately admits terminal target links.
                await service._read(self.library.validate_startup)
                with patch.object(
                    rotation_run_records.codec,
                    "from_json",
                    side_effect=AssertionError("No source hydration"),
                ):
                    self.assertIsNone(
                        await service._read(partial(self.store.active_status, self.run.target))
                    )
                self.assertEqual(service.state, "ready")
                self.assertEqual(await self.call(self.store.original, self.run.id), original)

    async def test_unknown_status_still_closes_library_admission(self):
        from custom_components.vestahome.library_database import LibraryStorageError
        from custom_components.vestahome.library_service import LibraryService

        await self.runtime.start(self.run)
        service = LibraryService(self.library, self.call)
        self.addAsyncCleanup(service.async_close)
        await service.async_start()

        def corrupt_publication_run():
            publication_uri = self.path.with_name("publication.sqlite3").as_uri()
            with closing(
                sqlite3.connect(publication_uri + "?mode=rw", uri=True, autocommit=True)
            ) as connection:
                # Simulate on-disk corruption after write-time validation.
                connection.execute("PRAGMA ignore_check_constraints=ON")
                return connection.execute(
                    "UPDATE rotation_runs SET status='invalid-synthetic' WHERE id=?",
                    (str(self.run.id),),
                ).rowcount

        self.assertEqual(await self.call(corrupt_publication_run), 1)
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            await service._read(partial(self.store.active_status, self.run.target))
        self.assertEqual(service.state, "failed")

    async def test_stop_serializes_with_real_target_gate_and_preserves_original(self):
        owner, board, collection, _ = self.native_owner()
        await self.runtime.start(self.run)
        result = await self.stop(owner, board, collection)
        self.assertEqual(result["outcome"], "stopped")
        self.assertEqual(
            str((await self.call(self.store.original, self.run.id)).status), "interrupted"
        )
        self.assertNotIn(self.run.target, self.runtime.clocks)
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(owner.service._gateway_fences)

    async def test_uncertain_and_foreign_runs_are_never_acknowledged_or_stopped(self):
        from custom_components.vestahome.domain.rotation_execution import RunStatus
        from custom_components.vestahome.publication_author import assistant_group

        owner, board, collection, _ = self.native_owner()
        self.run = replace(self.run, group=uuid4())
        await self.runtime.start(self.run)
        with self.assertRaises(LibraryError):
            await self.stop(owner, board, collection)
        self.assertEqual(str(await self.call(self.store.active_status, self.run.target)), "active")
        # A claimed slot remains uncertain; Stop is not an original review/ACK.
        self.run = replace(self.run, group=assistant_group(collection))
        await self.call(self.store.end, self.run.id, RunStatus.REPLACED)
        self.run = replace(self.run, id=uuid4())
        await self.runtime.start(self.run)
        await self.call(self.store.claim, self.run.id, 5 * runtime_fixture.TICKS_PER_MINUTE)
        result = await self.stop(owner, board, collection)
        self.assertEqual(result["outcome"], "uncertain")
        self.assertEqual(
            str(await self.call(self.store.active_status, self.run.target)), "uncertain"
        )

    async def test_precommit_revocation_rolls_back_stop_without_losing_active_run(self):
        from custom_components.vestahome.gateway_approvals import ApprovalError

        owner, board, collection, access = self.native_owner()
        await self.runtime.start(self.run)
        revoked = False

        def check():
            if revoked:
                raise LibraryError("connected_unauthorized")

        def revoke():
            nonlocal revoked
            revoked = True

        access.check.side_effect = revoke
        with self.assertRaises(ApprovalError):
            await self.stop(owner, board, collection, check)
        access.check.assert_called()
        self.assertEqual(str(await self.call(self.store.active_status, self.run.target)), "active")
        self.assertIn(self.run.target, self.runtime.clocks)

    async def test_native_stop_of_retained_terminal_original_is_idle_without_activity(self):
        from custom_components.vestahome.domain.rotation_execution import RunStatus

        for terminal in RunStatus:
            if terminal in {RunStatus.ACTIVE, RunStatus.UNCERTAIN}:
                continue
            with self.subTest(terminal=terminal):
                self.run = replace(self.run, id=uuid4(), target=uuid4())
                owner, board, collection, _ = self.native_owner()
                await self.runtime.start(self.run)
                if terminal == RunStatus.ACKNOWLEDGED:
                    await self.call(
                        self.store.claim, self.run.id, 5 * runtime_fixture.TICKS_PER_MINUTE
                    )
                    uncertain = await self.call(self.store.end, self.run.id, RunStatus.INTERRUPTED)
                    await self.call(self.store.acknowledge, uncertain.id, uncertain.revision)
                else:
                    await self.call(self.store.end, self.run.id, terminal)
                self.runtime.clocks.pop(self.run.target, None)
                self.runtime.activity_runs.pop(self.run.id, None)
                original = await self.call(self.store.original, self.run.id)
                notifications = []
                self.runtime.activity = lambda *args, notices=notifications: notices.append(args)
                sent = list(self.sent)
                writes = []
                transaction = self.transaction

                def traced(
                    operation,
                    *,
                    write=False,
                    before_commit=None,
                    invoke=transaction,
                    attempts=writes,
                ):
                    attempts.append(write)
                    return invoke(operation, write=write, before_commit=before_commit)

                with patch.object(self, "transaction", traced):
                    result = await self.stop(owner, board, collection)

                self.assertEqual(result["outcome"], "idle")
                self.assertFalse(any(writes))
                self.assertEqual(await self.call(self.store.original, self.run.id), original)
                self.assertEqual(self.sent, sent)
                self.assertEqual(notifications, [])
                self.assertFalse(owner.service._gateway_fences)

    async def test_native_stop_without_any_run_is_idle_and_does_not_publish(self):
        owner, board, collection, _ = self.native_owner()
        result = await self.stop(owner, board, collection)
        self.assertEqual(result["outcome"], "idle")
        self.assertFalse(result["retry_safe"])
        self.assertEqual(self.sent, [])
        self.assertIsNone(await self.call(self.store.active, self.run.target))
        self.assertFalse(owner.service._gateway_fences)

    async def test_native_stop_postcommit_scope_loss_is_uncertain_not_rejected(self):
        owner, board, collection, _ = self.native_owner()
        await self.runtime.start(self.run)
        revoked = False
        calls = []

        def check():
            if revoked:
                raise LibraryError("connected_unauthorized")

        async def committed(method, *args, **kwargs):
            nonlocal revoked
            value = await self.call(method, *args, **kwargs)
            calls.append(True)
            revoked = True
            return value

        owner.connected_rotations.call = committed
        result = await self.stop(owner, board, collection, check)
        self.assertEqual(result["outcome"], "uncertain")
        self.assertFalse(result["retry_safe"])
        self.assertNotIn("reason", result)
        self.assertEqual(calls, [True])
        self.assertEqual(
            str((await self.call(self.store.original, self.run.id)).status), "interrupted"
        )
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(owner.service._gateway_fences)

    async def test_native_stop_preclaim_refusal_preserves_original_error_and_cleanup(self):
        owner, board, collection, _ = self.native_owner()
        expected = LibraryError("connected_unauthorized")

        async def refused(*_args, **_kwargs):
            raise expected

        owner.connected_rotations.call = refused
        with self.assertRaises(LibraryError) as failure:
            await self.stop(owner, board, collection)
        self.assertIs(failure.exception, expected)
        self.assertEqual(self.sent, [])
        self.assertFalse(owner.service._gateway_fences)
        self.assertFalse(self.runtime.operations)
        self.assertFalse(self.runtime.targets)

    async def test_native_stop_lost_commit_reply_never_reexecutes_or_reports_blocked(self):
        for error in (LibraryError("connected_unauthorized"), OSError("Synthetic lost reply")):
            with self.subTest(error=type(error).__name__):
                self.run = replace(self.run, id=uuid4(), target=uuid4())
                owner, board, collection, _ = self.native_owner()
                await self.runtime.start(self.run)
                calls = []
                sent = list(self.sent)

                async def lost(method, *args, failure=error, attempts=calls, **kwargs):
                    await self.call(method, *args, **kwargs)
                    attempts.append(True)
                    raise failure

                owner.connected_rotations.call = lost
                result = await self.stop(owner, board, collection)
                self.assertEqual(result["outcome"], "uncertain")
                self.assertFalse(result["retry_safe"])
                self.assertNotIn("reason", result)
                self.assertEqual(calls, [True])
                original = await self.call(self.store.original, self.run.id)
                self.assertEqual(str(original.status), "interrupted")
                self.assertEqual(self.sent, sent)
                self.assertFalse(owner.service._gateway_fences)

    async def test_native_stop_cancellation_drains_pre_and_postclaim_work_before_releasing_gate(
        self,
    ):
        from custom_components.vestahome.gateway_commit_fence import CommitFence

        loop = asyncio.get_running_loop()
        unhandled = []
        previous_handler = loop.get_exception_handler()
        loop.set_exception_handler(lambda _loop, context: unhandled.append(context))
        self.addCleanup(loop.set_exception_handler, previous_handler)
        for after_claim in (False, True):
            with self.subTest(after_claim=after_claim):
                self.run = replace(self.run, id=uuid4(), target=uuid4())
                owner, board, collection, _ = self.native_owner()
                await self.runtime.start(self.run)
                entered, release = threading.Event(), threading.Event()
                claim = CommitFence.claim
                sent = list(self.sent)

                def held(fence, after=after_claim, ready=entered, finish=release, invoke=claim):
                    if after:
                        invoke(fence)
                    ready.set()
                    if not finish.wait(5):
                        raise AssertionError("Synthetic Stop worker release timed out.")
                    if not after:
                        invoke(fence)

                with patch.object(CommitFence, "claim", held):
                    task = asyncio.create_task(self.stop(owner, board, collection))
                    try:
                        async with asyncio.timeout(5):
                            while not entered.is_set():
                                await asyncio.sleep(0.001)
                        for _ in range(2):
                            task.cancel()
                            await asyncio.sleep(0)
                            self.assertFalse(task.done())
                            self.assertIn(task, self.runtime.operations)
                            self.assertIn(self.run.target, self.runtime.targets)
                            self.assertTrue(owner.service._gateway_fences)
                    finally:
                        release.set()
                        await asyncio.gather(task, return_exceptions=True)
                self.assertTrue(task.cancelled())
                original = await self.call(self.store.original, self.run.id)
                self.assertEqual(str(original.status), "interrupted" if after_claim else "active")
                self.assertEqual(self.sent, sent)
                self.assertFalse(owner.service._gateway_fences)
                self.assertFalse(self.runtime.operations)
                self.assertFalse(self.runtime.targets)
        self.assertEqual(unhandled, [])


class NativePublicationOwnerTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    """Real connected role/permit and durable virtual commit, no HA or device I/O."""

    loop_factory = PollingWorkerLoop
    asyncSetUp = virtual_fixture.ConnectedPlaygroundPublicationTests.asyncSetUp
    worker = virtual_fixture.ConnectedPlaygroundPublicationTests.worker
    send = virtual_fixture.ConnectedPlaygroundPublicationTests.send
    virtual = virtual_fixture.ConnectedPlaygroundPublicationTests.virtual

    async def test_native_saved_rotation_starts_actual_virtual_execution(self):
        from custom_components.vestahome.domain import rotation_json
        from custom_components.vestahome.domain.message import LogicalMessage
        from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
        from custom_components.vestahome.domain.saved_rotation import ROOT_ID
        from custom_components.vestahome.schedule_runtime import ScheduleRuntime
        from custom_components.vestahome.schedule_store import ScheduleStore
        from tests.test_connected_library import live

        target = await self.virtual()
        history = self.library.service._history
        self.library.service._schedules = ScheduleStore(history._store._path, history=history)
        self.library.scheduler = ScheduleRuntime(
            self.library.service, self.host.resolve, lambda: "UTC", clock=self.host.clock
        )
        await self.library.async_attach_connected_schedules(live)
        source = await self.worker(partial(self.create, name="Rotation source"))
        rotation_id = str(uuid4())
        definition = BoardRotation(
            tuple(
                RotationEntry(uuid4(), runtime_fixture.UUID(source["id"]), LogicalMessage.blank())
                for _ in range(2)
            )
        )
        await self.worker(
            partial(
                self.execute,
                "alice",
                "rotation_save",
                dict(
                    identity=rotation_id,
                    revision="0",
                    name="Native rotation",
                    category_id=ROOT_ID,
                    definition=rotation_json.to_data(definition),
                ),
            )
        )
        entry = NS(entry_id="native_virtual")
        module = NS(
            _loaded_board=lambda _hass, identity: (
                (entry, target) if identity == entry.entry_id else None
            )
        )
        hass = NS(
            data={"vestahome_library": self.library},
            auth=NS(async_get_user=AsyncMock(return_value=NS(is_admin=True, is_active=True))),
        )
        call = NS(
            service="start_rotation",
            context=NS(user_id="administrator"),
            data=dict(config_entry_id=entry.entry_id, rotation_id=rotation_id),
        )
        with patch.dict(sys.modules, {"custom_components.vestahome.websocket": module}):
            result = await native_actions.execute(hass, call)
        self.assertEqual(result["outcome"], "started")
        run = await self.library.connected_rotations.call(
            self.library.connected_rotations.store.original,
            runtime_fixture.UUID(result["operation_id"]),
        )
        self.assertEqual(str(run.status), "active")
        self.assertEqual(str(run.last.outcome), "published")

    async def test_native_saved_action_uses_actual_role_permit_and_virtual_commit(self):
        target = await self.virtual()
        saved = await self.worker(partial(self.create, name="Native saved board"))
        entry = NS(entry_id="native_virtual")
        module = NS(
            _loaded_board=lambda _hass, identity: (
                (entry, target) if identity == entry.entry_id else None
            )
        )
        hass = NS(
            data={"vestahome_library": self.library},
            auth=NS(async_get_user=AsyncMock(return_value=NS(is_admin=True, is_active=True))),
        )
        call = NS(
            service="publish_saved_board",
            context=NS(user_id="administrator"),
            data=dict(config_entry_id=entry.entry_id, saved_board_id=saved["id"]),
        )
        with patch.dict(sys.modules, {"custom_components.vestahome.websocket": module}):
            result = await native_actions.execute(hass, call)
        self.assertEqual(result["outcome"], "published")
        self.assertEqual(target.data.to_json(), json.dumps(self.message, separators=(",", ":")))
        self.assertEqual(self.sends, [])
        self.assertEqual(len(self.host.permits), 1)
        receipt = next(iter(self.host.permits.values()))["receipt"]
        self.assertEqual(receipt["state"], "published")

    async def test_selector_catalogue_uses_actual_public_metadata_and_hides_private_records(self):
        from custom_components.vestahome.native_catalogue import choices

        await self.virtual()
        public = await self.worker(partial(self.create, name="Public choice"))
        await self.worker(partial(self.create, name="Private choice", private=True))
        boards, rotations = await choices(NS(data={"vestahome_library": self.library}))
        self.assertEqual(boards, [{"label": "Public choice", "value": public["id"]}])
        self.assertEqual(rotations, [])
