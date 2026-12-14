"""Normal HA metadata journal/config-entry writes over synthetic native owners."""

import sys
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.domain.board_settings import BoardSettingsError
from custom_components.vestahome.domain.shared_board_configuration import SharedBoardConfiguration
from custom_components.vestahome.domain.shared_settings import SharedSettingsError
from custom_components.vestahome.shared_board_application import PENDING, apply_entry
from tests import test_board_management as fixture


class SharedBoardApplicationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.ManagementTests.loop_factory

    async def asyncSetUp(self):
        await fixture.ManagementTests.asyncSetUp(self)
        self.entries.entry.data = {
            "origin": "http://old.synthetic.invalid:7000",
            "api_key": "old-key",
            "local": "preserved",
        }
        self.entries.entry.options = {
            "special_bit": "Heart",
            "local": "preserved",
            "setup_appearance": "Black",
        }
        self.entries.unloads = []

        async def unload(target):
            self.entries.unloads.append(target)
            return True

        self.entries.async_unload = unload
        self.proposed = SharedBoardConfiguration(
            "Shared board",
            "Shared label",
            "http://shared.synthetic.invalid:7000",
            "White",
            "Degree",
            "synthetic-key",
            None,
        )

    async def apply(self, proposed=None, check=lambda: None, *, metadata_only=False):
        with patch.dict(
            sys.modules, {"homeassistant.const": SimpleNamespace(CONF_API_KEY="api_key")}
        ):
            return await self.owner.run_management(
                lambda: apply_entry(
                    self.native.hass,
                    self.manager,
                    "board-a",
                    proposed or self.proposed,
                    check,
                    metadata_only=metadata_only,
                ),
                check,
            )

    async def test_normal_config_owner_saves_metadata_connection_and_preserves_area_polling(self):
        self.assertEqual(await self.apply(), "applied")
        entry = self.entries.entry
        self.assertEqual(
            (entry.title, entry.data["api_key"], entry.options["special_bit"]),
            ("Shared board", "synthetic-key", "Degree"),
        )
        self.assertEqual(entry.options["local"], "preserved")
        self.assertNotIn(PENDING, entry.options)
        self.assertEqual(entry.options["setup_appearance"], "Black")
        self.assertEqual(dict(self.owner.state.profiles)["board-a"], "White")
        self.assertEqual(self.devices.writes, [])
        self.assertFalse(entry.pref_disable_polling)
        self.assertEqual(self.entries.reloads, ["board-a"])
        self.assertTrue(self.journal.value.completed)

    async def test_removal_unloads_without_using_or_restoring_old_credentials(self):
        self.assertEqual(
            await self.apply(replace(self.proposed, api_key=None)), "saved_requires_credentials"
        )
        self.assertEqual(self.entries.entry.data["api_key"], "")
        self.assertEqual(self.entries.unloads, ["board-a"])
        self.assertEqual(self.entries.reloads, [])

    async def test_metadata_only_application_preserves_local_credentials_and_options(self):
        self.entries.entry.data["enablement_token"] = "synthetic-local-enablement"
        self.assertEqual(await self.apply(metadata_only=True), "applied")
        entry = self.entries.entry
        self.assertEqual(entry.data["api_key"], "old-key")
        self.assertEqual(entry.data["enablement_token"], "synthetic-local-enablement")
        self.assertEqual(entry.data["origin"], self.proposed.endpoint)
        self.assertNotIn("shared_location", entry.options)
        self.assertFalse(entry.pref_disable_polling)
        self.assertEqual(self.devices.writes, [])
        self.assertEqual(self.entries.reloads, ["board-a"])

    async def test_failure_after_hold_requires_explicit_recovery_and_never_reloads(self):
        original = self.entries.async_update_entry

        def fail_after_hold(entry, **fields):
            original(entry, **fields)
            if fields.get("options", {}).get(PENDING):
                raise SharedSettingsError("synthetic_after_hold")

        with (
            patch.object(self.entries, "async_update_entry", fail_after_hold),
            self.assertRaises(BoardSettingsError),
        ):
            await self.apply()
        self.assertTrue(self.entries.entry.options[PENDING])
        self.assertEqual(self.entries.entry.data["api_key"], "old-key")
        self.assertEqual(self.entries.reloads, [])

    async def test_revocation_before_unload_has_no_native_effect(self):
        def retired():
            raise SharedSettingsError("retired")

        with self.assertRaises(BoardSettingsError):
            await self.apply(check=retired)
        self.assertEqual(self.entries.writes, [])
        self.assertEqual(self.entries.unloads, [])

    async def test_restart_hold_stops_before_attribution_or_provider_setup(self):
        class EntryError(Exception):
            def __init__(self, message, *, translation_domain, translation_key):
                super().__init__(message)
                self.translation_domain = translation_domain
                self.translation_key = translation_key

        async def forbidden(*_args):
            raise AssertionError("Pending application must not enter runtime setup")

        path = Path(__file__).resolve().parents[1] / "custom_components/vestahome/__init__.py"
        setup = fixture.production_body(
            path, "async_setup_entry", {"__package__": "custom_components.vestahome"}
        )
        modules = {
            "homeassistant.const": SimpleNamespace(CONF_API_KEY="api_key"),
            "homeassistant.exceptions": SimpleNamespace(ConfigEntryError=EntryError),
            "custom_components.vestahome.coordinator": SimpleNamespace(BoardCoordinator=forbidden),
            "custom_components.vestahome.entity": SimpleNamespace(PLATFORMS=[]),
            "custom_components.vestahome.native_attribution": SimpleNamespace(project=forbidden),
        }
        with patch.dict(sys.modules, modules), self.assertRaises(EntryError) as failure:
            await setup(SimpleNamespace(), SimpleNamespace(options={PENDING: True}))
        self.assertEqual(failure.exception.translation_domain, "vestahome")
        self.assertEqual(failure.exception.translation_key, "shared_configuration_recovery")

    async def test_conflicting_target_is_rejected_before_unload(self):
        self.entries.rows["other-board"] = SimpleNamespace(
            entry_id="other-board",
            domain="vestahome",
            title="Other",
            data={"origin": self.proposed.endpoint},
        )
        with self.assertRaises(BoardSettingsError):
            await self.apply()
        self.assertEqual(self.entries.unloads, [])
        self.assertEqual(self.entries.writes, [])

    async def test_invalid_native_metadata_is_rejected_before_unload_or_hold(self):
        with self.assertRaises(BoardSettingsError):
            await self.apply(replace(self.proposed, name="Playground"))
        self.assertEqual(self.entries.unloads, [])
        self.assertEqual(self.entries.writes, [])
