"""Versioned private imports and board deletion over isolated synthetic seams."""

import asyncio
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from custom_components.vestahome.domain.configuration_file import (
    ConfigurationFileError,
    format_configuration_file,
    parse_configuration_file,
)
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.errors import CannotConnect
from custom_components.vestahome.schedule_store import ScheduleStore
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_board_setup import flow_fixture
from tests.test_scheduling import NOW, definition, request


def values():
    return {
        "Name": "Studio",
        "Board ID": "synthetic-board-id",
        "Location": "Living room",
        "Product": "Flagship",
        "Color": "White",
        "API": "Local",
        "Endpoint": "http://board.local:7000",
        "Enablement Token": "synthetic-token",
        "Local API Key": "synthetic-key",
        "Bit": "Heart",
    }


class ConfigurationImportTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def test_bit_variant_roundtrip_and_missing_bit_rejection(self):
        text = format_configuration_file({**values(), "Bit": "Degree"})
        self.assertEqual(parse_configuration_file(text)["Bit"], "Degree")
        missing = text.replace("Bit: Degree\r\n", "")
        with self.assertRaises(ConfigurationFileError):
            parse_configuration_file(missing)
        with self.assertRaises(ConfigurationFileError):
            parse_configuration_file(text.replace("Bit: Degree", "Bit: Unknown"))

    def test_versioned_roundtrip_and_rejected_versions_fields_and_products(self):
        text = format_configuration_file(values())
        self.assertIn("Format: vestahome.board-configuration\r\nVersion: 1", text)
        self.assertEqual(parse_configuration_file(text), values())
        self.assertEqual(parse_configuration_file(text.replace("\r\n", "\n")), values())
        for old, new in (
            ("Version: 1", "Version: 2"),
            ("Product: Flagship", "Product: Note"),
            ("Product: Flagship", "Product: Unknown"),
            ("Product: Flagship\r\n", ""),
            ("API: Local", "API: Cloud"),
            ("Name: Studio", "Location: Studio"),
            ("Enablement Token: synthetic-token", "Enablement Token: "),
        ):
            with self.subTest(old=old), self.assertRaises(ConfigurationFileError):
                parse_configuration_file(text.replace(old, new))
        for invalid in (
            text + "unknown: field\n",
            "x" * 16385,
            text.replace("synthetic-key", "injected\nName: fake"),
        ):
            with self.assertRaises(ConfigurationFileError):
                parse_configuration_file(invalid)

    def flow(self, entries=()):
        flow, progress, areas, resolve, activate, verify = flow_fixture()
        flow.hass.config_entries.async_entries = lambda _domain: entries
        registry = SimpleNamespace(
            async_list_areas=lambda: [SimpleNamespace(id="living", name="Living room")],
            async_get_area=lambda key: SimpleNamespace(name="Living room") if key else None,
        )
        flow._setup_form.__globals__["area_registry"] = SimpleNamespace(
            async_get=lambda _hass: registry
        )
        return flow, progress, activate, verify

    async def test_import_checks_endpoint_then_returns_prefilled_authentication_without_save(self):
        flow, _progress, activate, verify = self.flow()
        result = await flow.async_step_import_configuration(
            {"configuration_file": format_configuration_file(values())}
        )
        self.assertEqual(result["step_id"], "board")
        self.assertEqual(result["description_placeholders"]["import_ready"], "true")
        self.assertEqual(flow._board_details["area_id"], "living")
        flow._setup_form.__globals__["async_check_origin"].assert_awaited_once_with(
            "http://board.local:7000"
        )
        flow.async_create_entry.assert_not_called()
        activate.assert_not_awaited()
        verify.assert_not_awaited()

    async def test_duplicate_name_or_endpoint_and_unreachable_import_do_not_advance(self):
        for entry, code in (
            (
                SimpleNamespace(title="studio", data={"origin": "http://other.local:7000"}),
                "duplicate_configuration_name",
            ),
            (
                SimpleNamespace(title="Other", data={"origin": "board.local"}),
                "duplicate_configuration_endpoint",
            ),
        ):
            flow, _progress, activate, _verify = self.flow([entry])
            result = await flow.async_step_import_configuration(
                {"configuration_file": format_configuration_file(values())}
            )
            self.assertEqual(result["step_id"], "import_configuration")
            self.assertEqual(result["errors"], {"base": code})
            flow._setup_form.__globals__["async_check_origin"].assert_not_awaited()
            activate.assert_not_awaited()
        flow, _progress, _activate, _verify = self.flow()
        flow._setup_form.__globals__["async_check_origin"].side_effect = CannotConnect()
        self.assertEqual(
            (
                await flow.async_step_import_configuration(
                    {"configuration_file": format_configuration_file(values())}
                )
            )["errors"],
            {"base": "address_unreachable"},
        )

    async def test_missing_or_ambiguous_imported_room_cannot_reach_credentials_until_reconciled(
        self,
    ):
        for duplicate in (False, True):
            with self.subTest(duplicate=duplicate):
                flow, _progress, activate, verify = self.flow()
                areas = [SimpleNamespace(id="one", name="Living room")]
                if duplicate:
                    areas.append(SimpleNamespace(id="two", name="Living room"))
                registry = SimpleNamespace(
                    async_list_areas=lambda areas=areas: areas,
                    async_get_area=lambda key, areas=areas: next(
                        (row for row in areas if row.id == key), None
                    ),
                )
                flow._setup_form.__globals__["area_registry"] = SimpleNamespace(
                    async_get=lambda _hass, registry=registry: registry
                )
                imported = values() | {"Location": "Living room" if duplicate else "Missing room"}
                await flow.async_step_import_configuration(
                    {"configuration_file": format_configuration_file(imported)}
                )
                self.assertEqual(flow._board_details["area_id"], "")
                result = await flow._async_board_setup(
                    dict(
                        board_id=imported["Board ID"],
                        origin=imported["Endpoint"],
                        name=imported["Name"],
                        appearance=imported["Color"],
                        area_id="",
                        enablement_token=imported["Enablement Token"],
                        api_key=imported["Local API Key"],
                    )
                )
                self.assertEqual(result["errors"]["area_id"], "invalid_area")
                flow.async_create_entry.assert_not_called()
                activate.assert_not_awaited()
                verify.assert_not_awaited()

    async def test_import_rechecks_duplicates_after_reachability_and_discards_closed_flow(self):
        for closed in (False, True):
            entries = []
            flow, progress, _activate, _verify = self.flow(entries)

            def complete(_origin, closed=closed, progress=progress, entries=entries):
                if closed:
                    progress.clear()
                else:
                    entries.append(
                        SimpleNamespace(title="Studio", data={"origin": "http://other.local:7000"})
                    )

            flow._setup_form.__globals__["async_check_origin"].side_effect = complete
            if closed:
                with self.assertRaises(asyncio.CancelledError):
                    await flow.async_step_import_configuration(
                        {"configuration_file": format_configuration_file(values())}
                    )
            else:
                result = await flow.async_step_import_configuration(
                    {"configuration_file": format_configuration_file(values())}
                )
                self.assertEqual(result["errors"], {"base": "duplicate_configuration_name"})
            flow.async_create_entry.assert_not_called()


class BoardScheduleRemovalTests(unittest.TestCase):
    def test_all_schedule_states_are_removed_without_resurrection_or_other_target_changes(self):
        with TemporaryDirectory(prefix="vestahome-removal-") as root:
            store = ScheduleStore(Path(root) / "schedules.sqlite3")
            store.initialize()
            for index, target in enumerate(("removed", "removed", "removed", "retained")):
                import uuid

                store.mutate(
                    request(
                        store.snapshot(),
                        id=str(uuid.uuid4()),
                        definition=definition(local=f"2026-10-19T12:0{index + 1}", target=target),
                    ),
                    NOW,
                    "UTC",
                )
            entries = store.snapshot()["entries"]
            first, _quiet = store.claim(entries[0]["id"], entries[0]["revision"])
            store.finish(first, "failed", NOW + timedelta(minutes=2))
            second, _quiet = store.claim(entries[1]["id"], entries[1]["revision"])
            store.finish(second, "interrupted", NOW + timedelta(minutes=3))
            third, _quiet = store.claim(entries[2]["id"], entries[2]["revision"])
            retained = next(
                row for row in store.snapshot()["entries"] if row["target_id"] == "retained"
            )
            store.remove_target("removed")
            self.assertEqual(store.snapshot()["entries"], [retained])
            generation = store.snapshot()["generation"]
            store.remove_target("removed")
            self.assertEqual(store.snapshot()["generation"], generation)
            with self.assertRaises(ScheduleError):
                store.finish(third, "interrupted", NOW)
            self.assertEqual(store.snapshot()["entries"], [retained])

    def test_removing_target_does_not_initialize_a_missing_schedule_store(self):
        with TemporaryDirectory(prefix="vestahome-removal-") as root:
            path = Path(root) / "schedules.sqlite3"
            ScheduleStore(path).remove_target("removed")
            self.assertFalse(path.exists())
