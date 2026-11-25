"""Synthetic registry/config/service boundaries; no HA instance, sockets or credentials."""

import asyncio
import json
import unittest
from types import SimpleNamespace as NS
from uuid import uuid4

from custom_components.vestahome.attribution_store import PUBLICATION_ACTOR
from custom_components.vestahome.publish_action_dispatch import (
    ACTION_ORIGIN,
    ROTATION_ACTION_METADATA,
    ActionDispatcher,
    PublicationIdentity,
)
from custom_components.vestahome.publish_action_settings import (
    OPTION,
    OUTCOME,
    PublishActionError,
    baseline,
    discover,
    resolve,
    selection,
)
from custom_components.vestahome.publish_actions_host import PublishActionsHost
from tests.test_animation_player import SocketFreeTestLoop


def context(parent=None, *, parent_id=None, user_id=None):
    return NS(id=uuid4().hex, parent_id=parent_id or parent, user_id=user_id)


class Registry:
    """HA indexes entities by entity_id; async_get also resolves stable entry IDs."""

    def __init__(self, rows):
        self.entities = {row.entity_id: row for row in rows}

    def async_get(self, identity):
        return self.entities.get(identity) or next(
            (row for row in self.entities.values() if row.id == identity), None
        )

    def rename(self, identity, entity_id):
        row = self.async_get(identity)
        del self.entities[row.entity_id]
        row.entity_id = entity_id
        self.entities[entity_id] = row


class Entries:
    def __init__(self):
        self.rows = [
            NS(
                entry_id="physical",
                title="Private target title",
                options={},
                data={"board_id": "hardware-id"},
            ),
            NS(entry_id="virtual", title="Playground", options={}, data={"playground": True}),
        ]
        self.denied = False

    def async_entries(self, domain):
        assert domain == "vestahome"
        return self.rows

    def async_update_entry(self, entry, *, options):
        if self.denied:
            raise OSError("private persistence text")
        entry.options = dict(options)


class Services:
    def __init__(self):
        self.calls = []
        self.failure = None
        self.callback = None

    def has_service(self, domain, service):
        return (domain, service) == ("script", "turn_on")

    async def async_call(self, domain, service, data, **options):
        self.calls.append((domain, service, data, options))
        if self.callback:
            await self.callback()
        if self.failure:
            raise self.failure


def fixture():
    entry = NS(
        id="stable-registry",
        entity_id="script.visible_name",
        disabled_by=None,
        name="Private action label",
        original_name=None,
        unique_id="stable_script",
    )
    automation = NS(
        id="automation-registry",
        entity_id="automation.conditioned",
        disabled_by=None,
        name="Conditional automation",
        original_name=None,
        unique_id="automation-unique",
    )
    registry = Registry([entry, automation])
    states = {entry.entity_id: NS(state="off"), automation.entity_id: NS(state="on")}
    hass = NS(config_entries=Entries(), states=states, services=Services(), data={})
    host = PublishActionsHost(hass, registry, context)
    return host, hass, registry, states


class PublishSettingsTests(unittest.TestCase):
    def test_catalog_discovers_only_scripts_and_distinguishes_running_from_availability(self):
        host, _, _, states = fixture()
        by_id = {row["entity_id"]: row for row in host.snapshot()["actions"]}
        self.assertEqual(set(by_id), {"script.visible_name"})
        self.assertEqual(by_id["script.visible_name"]["state"], "ready")
        states["script.visible_name"].state = "on"
        by_id = {row["entity_id"]: row for row in host.snapshot()["actions"]}
        self.assertEqual(by_id["script.visible_name"]["state"], "running")
        states["script.visible_name"].state = "unavailable"
        row = host.snapshot()["actions"][0]
        self.assertEqual(row["state"], "unavailable")
        self.assertFalse(row["available"])

    def test_selection_closed_shape_and_bounds(self):
        host, hass, _, _ = fixture()
        valid = host.snapshot()["actions"][0]
        value = {key: valid[key] for key in ("version", "registry_id", "entity_id")}
        self.assertEqual(selection(value), value)
        self.assertIsNone(selection(None))
        for invalid in (
            {},
            [],
            False,
            {**value, "version": True},
            {**value, "registry_id": ""},
            {**value, "entity_id": "light.unrelated"},
            {**value, "payload": "private"},
        ):
            with (
                self.subTest(invalid=type(invalid).__name__),
                self.assertRaises(PublishActionError),
            ):
                selection(invalid)
        self.assertEqual(
            [row["entry_id"] for row in host.snapshot()["boards"]], ["physical", "virtual"]
        )
        self.assertNotIn(OPTION, hass.config_entries.rows[0].options)

    def test_registry_fixture_matches_the_verified_ha_public_lookup_boundary(self):
        host, _, registry, _ = fixture()
        self.assertIn("script.visible_name", registry.entities)
        self.assertNotIn("stable-registry", registry.entities)
        selected = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        host.save("physical", baseline(None), selected, lambda: None)
        self.assertEqual(host.snapshot()["boards"][0]["selection"], selected)

    def test_save_clear_and_stale_revision_never_publish(self):
        host, hass, _, _ = fixture()
        value = host.snapshot()["actions"][0]
        value = {key: value[key] for key in ("version", "registry_id", "entity_id")}
        before = host.snapshot()["boards"][0]
        after = host.save("physical", before["baseline"], value, lambda: None)["boards"][0]
        self.assertEqual(after["selection"], value)
        with self.assertRaises(PublishActionError):
            host.save("physical", before["baseline"], None, lambda: None)
        host.save("physical", after["baseline"], None, lambda: None)
        self.assertNotIn(OPTION, hass.config_entries.rows[0].options)
        self.assertEqual(hass.services.calls, [])

    def test_registry_rename_survives_but_removed_identity_cannot_rebind(self):
        host, _, registry, states = fixture()
        value = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        entry = registry.async_get(value["registry_id"])
        registry.rename(entry.id, "script.renamed")
        states[entry.entity_id] = NS(state="off")
        self.assertEqual(resolve(registry, states, value), "script.renamed")
        del registry.entities[entry.entity_id]
        with self.assertRaises(PublishActionError):
            resolve(registry, states, value)
        self.assertEqual(len(host.snapshot()["actions"]), 0)

    def test_unavailable_disabled_and_unrelated_domains_are_not_executable(self):
        _, _, registry, states = fixture()
        value = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        states["script.visible_name"].state = "unavailable"
        with self.assertRaises(PublishActionError):
            resolve(registry, states, value)
        self.assertFalse(
            next(
                row for row in discover(registry, states) if row["registry_id"] == "stable-registry"
            )["available"]
        )
        registry.async_get("stable-registry").disabled_by = "user"
        self.assertEqual(len(discover(registry, states)), 0)
        with self.assertRaises(PublishActionError):
            resolve(registry, states, value)

    def test_disconnect_or_owner_change_at_save_admission_preserves_options(self):
        host, hass, _, _ = fixture()

        def denied():
            raise PublishActionError("unauthorized")

        with self.assertRaises(PublishActionError):
            host.save("physical", baseline(None), None, denied)
        self.assertEqual(hass.config_entries.rows[0].options, {})
        with self.assertRaises(PublishActionError):
            host.save("missing", baseline(None), None, lambda: None)

    def test_playground_selection_is_saved_without_requiring_physical_boards(self):
        host, hass, _, _ = fixture()
        hass.config_entries.rows = [hass.config_entries.rows[1]]
        selected = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        result = host.save("virtual", baseline(None), selected, lambda: None)
        self.assertEqual(len(result["boards"]), 1)
        self.assertEqual(result["boards"][0]["name"], "Playground Assistant")
        self.assertEqual(result["boards"][0]["selection"], selected)
        self.assertEqual(hass.services.calls, [])

    def test_native_options_roundtrip_retains_selection_but_never_replays_pending(self):
        host, hass, registry, states = fixture()
        value = dict(version=1, registry_id="stable-registry", entity_id="script.visible_name")
        options = {
            OPTION: value,
            OUTCOME: dict(version=1, publication_id="original", status="pending"),
        }
        hass.config_entries.rows[0].options = json.loads(json.dumps(options))
        restored = PublishActionsHost(hass, registry, context)
        snapshot = restored.snapshot()["boards"][0]
        self.assertEqual(snapshot["selection"], value)
        self.assertEqual(snapshot["outcome"], "uncertain")
        self.assertFalse(restored.dispatcher.tasks)
        self.assertEqual(hass.services.calls, [])


class PublishActionRuntimeTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.host, self.hass, self.registry, self.states = fixture()
        self.addAsyncCleanup(self.host.stop)
        self.selected = dict(
            version=1, registry_id="stable-registry", entity_id="script.visible_name"
        )
        self.host.save("physical", baseline(None), self.selected, lambda: None)

    async def drain(self):
        tasks = tuple(self.host.dispatcher.tasks)
        if tasks:
            await asyncio.wait_for(asyncio.gather(*tasks), 1)

    async def test_script_start_resolves_registry_rename_and_identity_only_original_publisher(self):
        token = PUBLICATION_ACTOR.set("vhc_original_computer")
        rotation = ROTATION_ACTION_METADATA.set(("run-id", "member-id", 2))
        try:
            captured = self.host.capture("physical")
        finally:
            ROTATION_ACTION_METADATA.reset(rotation)
            PUBLICATION_ACTOR.reset(token)
        self.registry.rename("stable-registry", "script.renamed")
        self.states["script.renamed"] = NS(state="off")
        self.host.acknowledged(captured)
        await self.drain()
        domain, service, data, options = self.hass.services.calls[0]
        self.assertEqual((domain, service), ("script", "turn_on"))
        self.assertEqual(set(data), {"entity_id", "variables"})
        self.assertEqual(data["entity_id"], "script.renamed")
        self.assertEqual(data["variables"]["vestahome"]["publisher_id"], "vhc_original_computer")
        self.assertEqual(data["variables"]["vestahome"]["board_id"], "hardware-id")
        self.assertEqual(data["variables"]["vestahome"]["rotation_id"], "run-id")
        self.assertEqual(data["variables"]["vestahome"]["occurrence"], 2)
        self.assertNotIn("Private", json.dumps(data))
        self.assertTrue(options["blocking"])
        self.assertEqual(self.host.snapshot()["boards"][0]["outcome"], "completed")

    async def test_automation_ids_cannot_be_saved_or_executed_even_from_retained_options(self):
        value = dict(
            version=1, registry_id="automation-registry", entity_id="automation.conditioned"
        )
        for entry in self.hass.config_entries.rows:
            with self.assertRaises(PublishActionError):
                self.host.save(
                    entry.entry_id, baseline(entry.options.get(OPTION)), value, lambda: None
                )
            entry.options = {OPTION: value, "unrelated": "preserve"}
            current = self.host.snapshot()["boards"]
            row = next(row for row in current if row["entry_id"] == entry.entry_id)
            self.assertEqual(row["selection"], value)
            self.assertFalse(row["available"])
            self.host.acknowledged(self.host.capture(entry.entry_id))
            self.assertFalse(self.host.dispatcher.tasks)
            self.assertEqual(entry.options[OPTION], value)
            with self.assertRaises(PublishActionError):
                await self.host.invoke(
                    PublicationIdentity(entry.entry_id, "actor", str(uuid4())), value, context()
                )
            self.host.save(entry.entry_id, row["baseline"], self.selected, lambda: None)
            self.assertEqual(entry.options, {OPTION: self.selected, "unrelated": "preserve"})
        self.assertEqual(self.hass.services.calls, [])

    async def test_script_start_unavailable_is_separate_and_never_falls_back_to_other_services(
        self,
    ):
        self.hass.services.has_service = lambda *_: False
        self.host.acknowledged(self.host.capture("physical"))
        await self.drain()
        self.assertEqual(self.hass.services.calls, [])
        self.assertEqual(self.host.snapshot()["boards"][0]["outcome"], "failed")

    async def test_action_failure_is_observed_without_retry_or_exception_payload(self):
        self.hass.services.failure = OSError("PRIVATE BODY")
        self.host.acknowledged(self.host.capture("physical"))
        await self.drain()
        self.assertEqual(len(self.hass.services.calls), 1)
        row = self.host.snapshot()["boards"][0]
        self.assertEqual(row["outcome"], "failed")
        self.assertNotIn("PRIVATE BODY", json.dumps(row))

    async def test_selection_changed_after_capture_does_not_execute_old_action(self):
        captured = self.host.capture("physical")
        self.host.save("physical", baseline(self.selected), None, lambda: None)
        self.host.acknowledged(captured)
        await self.drain()
        self.assertEqual(self.hass.services.calls, [])
        self.assertEqual(self.host.snapshot()["boards"][0]["outcome"], "failed")

    async def test_native_persistence_failure_does_not_escape_action_boundary(self):
        self.hass.config_entries.denied = True
        self.host.acknowledged(self.host.capture("physical"))
        await self.drain()
        self.assertEqual(len(self.hass.services.calls), 1)
        self.assertEqual(self.host.snapshot()["boards"][0]["outcome"], "uncertain")

    async def test_timeout_and_shutdown_are_uncertain_never_retried(self):
        entered = asyncio.Event()

        async def stalled():
            entered.set()
            await asyncio.Event().wait()

        self.hass.services.callback = stalled
        self.host.dispatcher.timeout = 0.01
        self.host.acknowledged(self.host.capture("physical"))
        await self.drain()
        self.assertEqual(self.host.snapshot()["boards"][0]["outcome"], "uncertain")
        self.host.dispatcher.timeout = 30
        entered.clear()
        self.host.acknowledged(self.host.capture("physical"))
        await asyncio.wait_for(entered.wait(), 1)
        await self.host.stop()
        self.assertEqual(len(self.hass.services.calls), 2)
        self.host.acknowledged(self.host.capture("physical"))
        self.assertEqual(len(self.hass.services.calls), 2)

    async def test_recursive_action_origin_suppresses_followup_without_blocking_independent_publish(
        self,
    ):
        async def recursive():
            self.assertTrue(ACTION_ORIGIN.get())
            self.host.acknowledged(self.host.capture("physical"))

        self.hass.services.callback = recursive
        self.host.acknowledged(self.host.capture("physical"))
        await self.drain()
        self.assertEqual(len(self.hass.services.calls), 1)
        self.hass.services.callback = None
        self.host.acknowledged(self.host.capture("physical"))
        await self.drain()
        self.assertEqual(len(self.hass.services.calls), 2)

    async def test_parent_context_chain_is_tracked_across_targets_without_payloads(self):
        dispatcher = self.host.dispatcher
        root = context()
        dispatcher.remember(root)
        child = context(root.id)
        dispatcher.observe(NS(context=child))
        grandchild = context(child.id)
        self.assertTrue(dispatcher.originated(grandchild))
        self.assertFalse(dispatcher.originated(context()))
        self.assertEqual(set(dispatcher.contexts), {root.id, child.id})

    async def test_no_selection_missing_and_closed_admission_create_no_tasks(self):
        self.assertIsNone(self.host.capture("missing"))
        self.host.save("physical", baseline(self.selected), None, lambda: None)
        self.host.acknowledged(self.host.capture("physical"))
        self.assertFalse(self.host.dispatcher.tasks)

    async def test_child_task_retains_origin_after_parent_returns_without_context_leak(self):
        release = asyncio.Event()
        children = []

        async def later():
            await release.wait()
            self.assertTrue(ACTION_ORIGIN.get())
            self.host.acknowledged(self.host.capture("physical"))

        async def action():
            children.append(asyncio.create_task(later()))

        self.hass.services.callback = action
        self.host.acknowledged(self.host.capture("physical"))
        await self.drain()
        self.assertFalse(self.host.dispatcher.contexts)
        self.assertFalse(ACTION_ORIGIN.get())
        release.set()
        await asyncio.wait_for(asyncio.gather(*children), 1)
        self.assertEqual(len(self.hass.services.calls), 1)

    async def test_resource_capacity_reports_separately_without_replay(self):
        dispatcher = ActionDispatcher(self.host.invoke, self.host.outcome)
        dispatcher.context_capacity = True
        identity = PublicationIdentity("physical", "actor", str(uuid4()))
        dispatcher.acknowledged(identity, self.selected, context())
        self.assertFalse(dispatcher.tasks)
        self.assertEqual(self.host.snapshot()["boards"][0]["outcome"], "capacity")
        await dispatcher.stop()
