"""Native Activity association over fake registries/platforms, with no HA I/O."""

import asyncio
import sys
import unittest
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

from custom_components.vestahome import activity
from custom_components.vestahome.const import CONF_PLAYGROUND, CONF_PRODUCT, DOMAIN
from tests.test_activity import fixture
from tests.test_activity_rich import describe_factory
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_schedule_authority import production_body

ROOT = Path(__file__).parents[1] / "custom_components/vestahome"


class ActivityFilteringTests(unittest.TestCase):
    def test_native_renamed_source_filters_events_without_replacing_script_links_or_context(self):
        hass, _, events = fixture()
        row = NS(config_entry_id="one", disabled_by=None)
        registry = NS(
            async_get_entity_id=Mock(return_value="sensor.owner_renamed_activity"),
            async_get=lambda _: row,
        )
        helpers = NS(
            entity_registry=NS(async_get=lambda _: registry),
            device_registry=NS(
                async_get=lambda _: NS(async_get=lambda _: NS(name_by_user="Playground"))
            ),
        )
        native_context = NS(id="real-script-run")
        with (
            patch.dict(sys.modules, {"homeassistant.helpers": helpers}),
            patch.object(activity, "device_for", lambda *_: NS(id="device-one")),
        ):
            for kind in ("published", "script_requested", "observed"):
                activity.emit(
                    hass,
                    "one",
                    kind,
                    context=native_context,
                    script_entity_id="script.original",
                    script_name="Turn On Office On Air Light",
                )
            describe = describe_factory(hass)
            for _, data, context in events:
                # HA Recorder's entity filter selects the raw event entity_id.
                self.assertEqual(data["entity_id"], "sensor.owner_renamed_activity")
                self.assertIs(context["context"], native_context)
                described = describe(NS(data=data, context_id=native_context.id))
                self.assertEqual(described["context_id"], native_context.id)
                if data["kind"] == "script_requested":
                    self.assertEqual(described["entity_id"], "script.original")
                    self.assertEqual(
                        described["message"],
                        'Script started after Publish: "Turn On Office On Air Light".',
                    )
                else:
                    self.assertEqual(described["entity_id"], data["entity_id"])
                    if data["kind"] == "published":
                        self.assertEqual(described["message"], "Board published")
        registry.async_get_entity_id.assert_called_with("sensor", DOMAIN, "one_activity")

    def test_disabled_missing_wrong_entry_or_unavailable_registry_never_invents_an_entity(self):
        for row in (
            None,
            NS(config_entry_id="other", disabled_by=None),
            NS(config_entry_id="one", disabled_by="user"),
        ):
            registry = NS(
                async_get_entity_id=lambda *_: "sensor.example", async_get=Mock(return_value=row)
            )
            with patch.dict(
                sys.modules,
                {
                    "homeassistant.helpers": NS(
                        entity_registry=NS(async_get=Mock(return_value=registry))
                    )
                },
            ):
                self.assertIsNone(activity.entity_for(NS(), "one"))
        with patch.dict(sys.modules, {"homeassistant.helpers": NS()}):
            self.assertIsNone(activity.entity_for(NS(), "one"))

    def test_activity_source_is_content_free_nonpolling_and_attached_to_the_correct_device(self):
        source = production_body(
            ROOT / "sensor.py",
            "BoardActivitySource",
            dict(
                __package__="custom_components.vestahome",
                SensorEntity=object,
                DeviceInfo=lambda **fields: fields,
                EntityCategory=NS(DIAGNOSTIC="diagnostic"),
                CONF_PLAYGROUND=CONF_PLAYGROUND,
                DOMAIN=DOMAIN,
            ),
        )
        native_status = ModuleType("custom_components.vestahome.native_status")
        device_namespace = dict(
            __package__="custom_components.vestahome",
            DeviceInfo=lambda **fields: fields,
            DeviceEntryType=NS(SERVICE="service"),
            CONF_PLAYGROUND=CONF_PLAYGROUND,
            CONF_PRODUCT=CONF_PRODUCT,
            DOMAIN=DOMAIN,
        )
        production_body(ROOT / "native_status.py", "_playground_device_info", device_namespace)
        native_status.device_info = production_body(
            ROOT / "native_status.py",
            "device_info",
            device_namespace,
        )
        cases = (
            ({}, "Flagship"),
            ({CONF_PLAYGROUND: True}, "Playground"),
            ({CONF_PRODUCT: "Note"}, "Note"),
        )
        with patch.dict(sys.modules, {native_status.__name__: native_status}):
            for data, model in cases:
                entry = NS(entry_id="native-entry", title="Example", data=data)
                entity = source(entry)
                self.assertEqual(entity._attr_unique_id, "native-entry_activity")
                self.assertEqual(
                    entity._attr_device_info["identifiers"], {(DOMAIN, "native-entry")}
                )
                self.assertEqual(entity._attr_device_info["model"], model)
                self.assertEqual(entity._attr_native_value, "ready")
                self.assertFalse(entity._attr_should_poll)
                self.assertFalse(hasattr(entity, "_attr_extra_state_attributes"))


class ActivityPlatformLifecycleTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def exercise(self, failure=None):
        coordinator = NS(async_start=AsyncMock(), async_shutdown=AsyncMock())
        forward = AsyncMock(side_effect=failure)
        unload = AsyncMock(return_value=True)
        hass = NS(
            data={},
            config_entries=NS(async_unload_platforms=unload),
            bus=NS(async_listen_once=Mock(return_value=lambda: None)),
        )
        entry = NS(
            entry_id="virtual",
            options={},
            title="Playground",
            domain=DOMAIN,
            data={CONF_PLAYGROUND: True},
            runtime_data=None,
            async_on_unload=Mock(),
            add_update_listener=Mock(),
        )
        modules = {
            "homeassistant.const": NS(
                CONF_API_KEY="api_key",
                Platform=NS(SENSOR="sensor", CALENDAR="calendar"),
                EVENT_HOMEASSISTANT_STOP="stop",
            ),
            "homeassistant.exceptions": NS(ConfigEntryError=ValueError),
            "custom_components.vestahome.coordinator": NS(BoardCoordinator=Mock()),
            "custom_components.vestahome.entity": NS(PLATFORMS=("sensor",)),
            "custom_components.vestahome.native_attribution": NS(project=AsyncMock()),
            "custom_components.vestahome.board_native": NS(register_playground_device=Mock()),
            "custom_components.vestahome.library_host": NS(async_setup_library=AsyncMock()),
            "custom_components.vestahome.playground": NS(
                PlaygroundCoordinator=Mock(return_value=coordinator)
            ),
            "custom_components.vestahome.playground_presentation": NS(
                board_display_name=Mock(), sync_entry_device_name=Mock()
            ),
            "custom_components.vestahome.publish_actions_host": NS(KEY="actions"),
            "custom_components.vestahome.setup_diagnostics": NS(setup_stage=Mock()),
            "custom_components.vestahome.platform_setup": NS(forward=forward),
        }
        setup = production_body(
            ROOT / "__init__.py",
            "async_setup_entry",
            {"__package__": "custom_components.vestahome"},
        )
        with patch.dict(sys.modules, modules):
            if failure is not None:
                with self.assertRaises(type(failure)):
                    await setup(hass, entry)
                coordinator.async_shutdown.assert_awaited_once()
                self.assertIsNone(entry.runtime_data)
                unload.assert_awaited_once_with(entry, ("sensor", "calendar"))
            else:
                self.assertTrue(await setup(hass, entry))
                entry.async_on_unload.assert_any_call(entry.add_update_listener.return_value)
                forward.assert_awaited_once_with(hass, entry, ("sensor", "calendar"))
                teardown = production_body(
                    ROOT / "__init__.py",
                    "async_unload_entry",
                    {"__package__": "custom_components.vestahome"},
                )
                unload.return_value = False
                self.assertFalse(await teardown(hass, entry))
                self.assertIs(entry.runtime_data, coordinator)
                coordinator.async_shutdown.assert_not_awaited()
                unload.return_value = True
                self.assertTrue(await teardown(hass, entry))
                coordinator.async_shutdown.assert_awaited_once()
                self.assertIsNone(entry.runtime_data)

    async def test_virtual_activity_platform_is_awaited_and_teardown_respects_native_refusal(self):
        await self.exercise()

    async def test_failed_or_cancelled_virtual_platform_leaves_no_runtime_owner(self):
        for failure in (RuntimeError("synthetic"), asyncio.CancelledError()):
            await self.exercise(failure)
