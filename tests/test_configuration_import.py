"""Versioned private imports and board deletion over isolated synthetic seams."""

import asyncio
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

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
        note = {**values(), "Product": "Note", "Bit": "Heart"}
        note_text = format_configuration_file(note)
        self.assertIn("Version: 2", note_text)
        self.assertEqual(parse_configuration_file(note_text), note)
        with self.assertRaises(ConfigurationFileError):
            parse_configuration_file(note_text.replace("Bit: Heart", "Bit: Degree"))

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

    async def test_note_import_registers_only_after_matching_read_and_preserves_product(self):
        from custom_components.vestahome.errors import BoardTypeMismatch

        flow, _progress, activate, verify = self.flow()
        note = values() | {"Product": "Note", "Bit": "Heart"}
        result = await flow.async_step_import_configuration(
            {"configuration_file": format_configuration_file(note)}
        )
        self.assertEqual(result["step_id"], "board")
        self.assertNotIn("special_bit", result["data_schema"])
        flow.async_create_entry.assert_not_called()
        draft = dict(
            board_id=note["Board ID"],
            origin=note["Endpoint"],
            name=note["Name"],
            appearance=note["Color"],
            area_id="living",
            enablement_token=note["Enablement Token"],
            api_key=note["Local API Key"],
        )
        verify.side_effect = [BoardTypeMismatch(), None]
        with patch.dict(
            "sys.modules",
            {
                "custom_components.vestahome.config_flow": SimpleNamespace(
                    async_verify_connection=verify
                )
            },
        ):
            invalid = await flow._async_board_setup(draft | {"special_bit": "Degree"})
            self.assertEqual(invalid["errors"], {"base": "invalid_response"})
            verify.assert_not_awaited()
            failure = await flow._async_board_setup(draft)
            self.assertEqual(failure["errors"], {"base": "board_type_mismatch"})
            flow.async_create_entry.assert_not_called()
            registered = await flow._async_board_setup(draft)
        self.assertEqual(registered["data"]["product"], "Note")
        self.assertEqual(registered["options"]["special_bit"], "Heart")
        self.assertEqual(verify.await_count, 2)
        self.assertTrue(all(call.kwargs == {"product": "Note"} for call in verify.await_args_list))
        activate.assert_not_awaited()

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

    async def test_explicit_no_room_survives_failed_verification_for_either_product(self):
        for product in ("Flagship", "Note"):
            with self.subTest(product=product):
                flow, _progress, activate, verify = self.flow()
                imported = values() | {"Product": product, "Location": "Missing room"}
                await flow.async_step_import_configuration(
                    {"configuration_file": format_configuration_file(imported)}
                )
                draft = dict(
                    board_id=imported["Board ID"],
                    origin=imported["Endpoint"],
                    name=imported["Name"],
                    enablement_token=imported["Enablement Token"],
                    api_key=imported["Local API Key"],
                    area_id="",
                    area_reviewed=True,
                )
                verify.side_effect = [CannotConnect(), None]
                with patch.dict(
                    "sys.modules",
                    {
                        "custom_components.vestahome.config_flow": SimpleNamespace(
                            async_verify_connection=verify
                        )
                    },
                ):
                    rejected = await flow._async_board_setup(draft | {"area_reviewed": "true"})
                    self.assertEqual(rejected["errors"], {"area_id": "invalid_area"})
                    failed = await flow._async_board_setup(draft)
                    self.assertEqual(failed["description_placeholders"]["import_ready"], "true")
                    self.assertEqual(
                        failed["description_placeholders"]["import_location"], "Missing room"
                    )
                    self.assertTrue(flow._board_details["area_reviewed"])
                    flow.async_create_entry.assert_not_called()
                    registered = await flow._async_board_setup(draft)
                self.assertIsNone(registered["options"]["initial_area_id"])
                self.assertEqual(registered["data"].get("product", "Flagship"), product)
                self.assertEqual(verify.await_count, 2)
                self.assertEqual(
                    verify.await_args.kwargs, {"product": "Note"} if product == "Note" else {}
                )
                activate.assert_not_awaited()

    async def test_verification_cannot_register_replacement_setup_details(self):
        verified = asyncio.Event()
        release = asyncio.Event()
        flow, _progress, activate, verify = self.flow()

        async def hold_verification(*_args, **_kwargs):
            verified.set()
            await release.wait()

        verify.side_effect = hold_verification
        with patch.dict(
            "sys.modules",
            {
                "custom_components.vestahome.config_flow": SimpleNamespace(
                    async_verify_connection=verify
                )
            },
        ):
            original = asyncio.create_task(
                flow._async_board_setup(
                    dict(
                        origin="http://board.local:7000",
                        board_id="synthetic-board-id",
                        name="Studio",
                        api_key="synthetic-key",
                    )
                )
            )
            try:
                await asyncio.wait_for(verified.wait(), timeout=2)
                await flow.async_step_note()
            finally:
                release.set()
            with self.assertRaises(asyncio.CancelledError):
                await original
        flow.async_create_entry.assert_not_called()
        flow.async_set_unique_id.assert_not_awaited()
        activate.assert_not_awaited()
        self.assertEqual(flow._board_details["name"], "Vestaboard Note")

    async def test_setup_rechecks_collisions_after_claiming_the_hardware_identity(self):
        for product in ("Note", "Flagship"):
            for same_identity in (True, False):
                with self.subTest(product=product, same_identity=same_identity):
                    await self.check_registration_collision(product, same_identity)

    async def check_registration_collision(self, product, same_identity):
        entries = []
        flow, _progress, activate, verify = self.flow(entries)
        original_identity = "synthetic-board-id"

        async def add_concurrent_registration(_key):
            existing_identity = original_identity.upper() if same_identity else "other-board-id"
            entries.append(
                SimpleNamespace(
                    title="Existing board" if same_identity else "Studio",
                    data={
                        "board_id": existing_identity,
                        "origin": "http://other.local",
                        "product": "Flagship" if product == "Note" else "Note",
                    },
                )
            )

        flow.async_set_unique_id.side_effect = add_concurrent_registration
        with patch.dict(
            "sys.modules",
            {
                "custom_components.vestahome.config_flow": SimpleNamespace(
                    async_verify_connection=verify
                )
            },
        ):
            result = await flow._async_board_setup(
                dict(
                    origin="http://board.local:7000",
                    board_id=original_identity,
                    name="Studio",
                    api_key="synthetic-key",
                    product=product,
                )
            )
        expected = (
            "duplicate_configuration_board_id" if same_identity else "duplicate_configuration_name"
        )
        self.assertEqual(result["errors"], {"base": expected})
        verify.assert_awaited_once()
        activate.assert_not_awaited()
        flow.async_create_entry.assert_not_called()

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
            store = ScheduleStore(Path(root) / "publication.sqlite3")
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
            path = Path(root) / "publication.sqlite3"
            ScheduleStore(path).remove_target("removed")
            self.assertFalse(path.exists())
