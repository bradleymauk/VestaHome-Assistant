"""Native Activity identity/context/trace metadata, with inert HA boundaries only."""

import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

from custom_components.vestahome import activity
from custom_components.vestahome.publication_events import PublicationEvents
from custom_components.vestahome.publish_action_dispatch import ACTION_ORIGIN
from custom_components.vestahome.publish_action_settings import OPTION, baseline
from tests.test_activity import fixture as activity_fixture
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_publish_actions import context, fixture
from tests.test_schedule_authority import production_body


def describe_factory(hass):
    registered = []
    namespace = dict(
        callback=lambda function: function,
        EVENT=activity.EVENT,
        ICONS=activity.ICONS,
        KINDS=activity.KINDS,
        REASONS=activity.REASONS,
        label=activity.label,
        script_identity=activity.script_identity,
    )
    setup = production_body(
        Path(__file__).parents[1] / "custom_components/vestahome/logbook.py",
        "async_describe_events",
        namespace,
    )
    setup(hass, lambda *args: registered.append(args))
    return registered[0][2]


class RichActivityTests(unittest.TestCase):
    def test_script_identity_is_bounded_and_confined_to_script_activity(self):
        hass, _, events = activity_fixture()
        with patch.object(activity, "device_for", lambda *_: NS(id="device")):
            activity.emit(
                hass,
                "one",
                "script_requested",
                script_entity_id="script.original",
                script_name="Original label",
            )
            self.assertEqual(events[-1][1]["script_name"], "Original label")
            for kind, identity in (
                ("published", "script.original"),
                ("script_requested", "automation.other"),
                ("script_requested", "https://example.test/"),
            ):
                activity.emit(hass, "one", kind, script_entity_id=identity, script_name="Ignored")
                self.assertNotIn("script_entity_id", events[-1][1])
            activity.emit(
                hass,
                "one",
                "script_requested",
                script_entity_id="script.original",
                script_name="Bad\nlabel",
            )
            self.assertNotIn("script_name", events[-1][1])

    def test_native_description_exposes_entity_and_real_trace_context_with_captured_name(self):
        hass = NS()
        registry = NS(async_get=lambda _: NS(name_by_user="Playground", name="Native"))
        helpers = NS(device_registry=NS(async_get=lambda _: registry))
        with patch.dict(sys.modules, {"homeassistant.helpers": helpers}):
            describe = describe_factory(hass)
            row = describe(
                NS(
                    context_id="actual-native-run",
                    data=dict(
                        device_id="device",
                        kind="script_requested",
                        script_entity_id="script.original",
                        script_name="Invoked name",
                        source="manual",
                    ),
                )
            )
        self.assertEqual(row["entity_id"], "script.original")
        self.assertEqual(row["context_id"], "actual-native-run")
        self.assertIn("Invoked name", row["message"])
        self.assertEqual(row["message"], 'Script started after Publish: "Invoked name".')
        self.assertNotIn("completed", row["message"])
        self.assertNotIn("url", row)
        self.assertEqual(row["icon"], "mdi:script-text-play-outline")

    def test_all_activity_categories_have_icons_and_old_records_need_no_new_fields(self):
        self.assertEqual(set(activity.ICONS), set(activity.DEFAULTS))
        with patch.dict(
            sys.modules,
            {
                "homeassistant.helpers": NS(
                    device_registry=NS(async_get=lambda _: NS(async_get=lambda _: None))
                )
            },
        ):
            describe = describe_factory(NS())
            for kind, (category, _) in activity.KINDS.items():
                row = describe(NS(data={"kind": kind}))
                self.assertEqual(row["icon"], activity.ICONS[category])
                self.assertNotIn("entity_id", row)
                self.assertNotIn("context_id", row)

    def test_native_request_context_reaches_events_and_is_reset_without_payload_change(self):
        native = context()
        tokens = activity.begin_request(NS(context=lambda _: native), {"context_id": "forged"})
        calls = []
        hass = NS(bus=NS(async_fire=lambda *args, **kwargs: calls.append((args, kwargs))))
        try:
            PublicationEvents(hass, "one").emit("publication", "published")
            self.assertIs(calls[0][1]["context"], native)
            self.assertEqual(
                set(calls[0][0][1]), {"version", "entry_id", "publication_id", "virtual"}
            )
        finally:
            activity.end_request(tokens)
        self.assertIsNone(activity.CONTEXT.get())
        self.assertIsNone(activity.SOURCE.get())


class RichScriptRequestTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def exercise(self, *, real_run=True, fail=False):
        host, hass, registry, _ = fixture()
        self.addAsyncCleanup(host.stop)
        events, listeners = [], []
        for entry in hass.config_entries.rows:
            entry.domain = "vestahome"
        hass.config_entries.async_get_entry = lambda identity: next(
            (row for row in hass.config_entries.rows if row.entry_id == identity), None
        )

        def listen(kind, callback):
            self.assertEqual(kind, "script_started")
            listeners.append(callback)
            return lambda: listeners.remove(callback)

        hass.bus = NS(
            async_listen=listen,
            async_fire=lambda kind, data, **kwargs: events.append((kind, data, kwargs)),
        )
        selected = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        host.save("virtual", baseline(None), selected, lambda: None)
        registry.async_get("stable-registry").name = "Invoked script"
        native = context()
        run = None

        async def invocation():
            nonlocal run
            action_context = hass.services.calls[-1][3]["context"]
            self.assertNotEqual(action_context.id, native.id)
            self.assertEqual(action_context.parent_id, native.id)
            external = ACTION_ORIGIN.set(False)
            try:
                self.assertTrue(host.dispatcher.originated(action_context))
                self.assertFalse(host.dispatcher.originated(native))
                self.assertFalse(host.dispatcher.originated(context(native.id)))
            finally:
                ACTION_ORIGIN.reset(external)
            run = context(action_context.id)
            for listener in tuple(listeners):
                listener(NS(data={"entity_id": "script.other"}, context=run))
                listener(
                    NS(data={"entity_id": "script.visible_name"}, context=context("unrelated"))
                )
                if real_run:
                    listener(NS(data={"entity_id": "script.visible_name"}, context=run))
            # Attachment/label turnover after dispatch cannot rewrite this attempt.
            registry.async_get("stable-registry").name = "Replacement label"
            hass.config_entries.rows[1].options[OPTION] = None
            if fail == "timeout":
                raise TimeoutError()
            if fail == "cancel":
                raise asyncio.CancelledError()
            if fail:
                raise RuntimeError("Private exception text")

        hass.services.callback = invocation
        token = activity.CONTEXT.set(native)
        try:
            with (
                patch.object(activity, "device_for", lambda *_: NS(id="virtual-device")),
                patch.dict(
                    sys.modules, {"homeassistant.core": NS(callback=lambda function: function)}
                ),
            ):
                host.acknowledged(host.capture("virtual"))
                await asyncio.gather(*host.dispatcher.tasks)
        finally:
            activity.CONTEXT.reset(token)
        self.assertEqual(listeners, [])
        self.assertEqual(len(hass.services.calls), 1)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][1]["script_name"], "Invoked script")
        self.assertEqual(events[0][1]["script_entity_id"], "script.visible_name")
        self.assertIs(
            events[0][2]["context"], run if real_run else hass.services.calls[0][3]["context"]
        )
        return events[0][1]

    async def test_actual_script_run_is_linked_and_snapshot_survives_attachment_turnover(self):
        self.assertEqual((await self.exercise())["kind"], "script_requested")

    async def test_unrelated_events_cannot_invent_a_trace(self):
        self.assertEqual((await self.exercise(real_run=False))["kind"], "script_requested")

    async def test_failure_keeps_truthful_outcome_and_removes_the_native_listener(self):
        self.assertEqual((await self.exercise(fail=True))["kind"], "script_failed")

    async def test_timeout_and_cancellation_remove_listener_without_claiming_failure_or_completion(
        self,
    ):
        for failure in ("timeout", "cancel"):
            with self.subTest(failure=failure):
                self.assertEqual((await self.exercise(fail=failure))["kind"], "script_uncertain")
