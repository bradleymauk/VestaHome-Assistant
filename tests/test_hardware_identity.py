"""Manufacturer identity, independent uniqueness and endpoint-save verification."""

import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from custom_components.vestahome.domain.board_save import native_boards
from custom_components.vestahome.domain.board_settings import BoardSettingsError
from custom_components.vestahome.domain.configuration_file import (
    ConfigurationFileError,
    format_configuration_file,
    parse_configuration_file,
)
from custom_components.vestahome.domain.hardware_identity import board_identity, identity_key
from tests import test_board_management as management_fixture
from tests.test_board_setup import DETAILS, flow_fixture
from tests.test_configuration_import import values


class HardwareIdentityTests(unittest.TestCase):
    def test_hyphenated_and_compact_ids_have_one_collision_key(self):
        self.assertEqual(identity_key("BD6-135-FEB"), identity_key("bd6135feb"))

    def test_trimmed_opaque_identity_and_bounded_invalid_input(self):
        self.assertEqual(board_identity("  copied-app-id_12  "), "copied-app-id_12")
        for invalid in (None, "", "has space", "x" * 129, "id\nsecond"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                board_identity(invalid)

    def test_fresh_configuration_v1_requires_id_after_name_and_retains_bit(self):
        data = values() | {"Board ID": "copied-board-123", "Bit": "Degree"}
        text = format_configuration_file(data)
        self.assertIn("Version: 1\r\n\r\nName: Studio\r\nBoard ID: copied-board-123\r\n", text)
        self.assertEqual(parse_configuration_file(text), data)
        with self.assertRaises(ConfigurationFileError):
            parse_configuration_file(text.replace("Board ID: copied-board-123\r\n", ""))


class HardwareSetupTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = management_fixture.ManagementTests.loop_factory

    async def test_duplicate_id_or_name_is_rejected_before_credentials_or_network(self):
        for duplicate in ("board_id", "name"):
            flow, _progress, _areas, _resolve, activate, verify = flow_fixture()
            flow.hass.config_entries.async_entries = lambda _domain, duplicate=duplicate: [
                SimpleNamespace(
                    title=DETAILS["name"] if duplicate == "name" else "Different name",
                    data={
                        "board_id": DETAILS["board_id"].upper()
                        if duplicate == "board_id"
                        else "other-id"
                    },
                )
            ]
            result = await flow._async_board_setup(DETAILS | {"api_key": "synthetic-key"})
            self.assertIn(
                "duplicate_configuration_" + ("board_id" if duplicate == "board_id" else "name"),
                result["errors"].values(),
            )
            activate.assert_not_awaited()
            verify.assert_not_awaited()


class HardwareAddressSaveTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = management_fixture.ManagementTests.loop_factory
    asyncSetUp = management_fixture.ManagementTests.asyncSetUp
    request = management_fixture.ManagementTests.request

    async def proposed(self):
        self.entries.entry.data = {
            "board_id": "manufacturer-123",
            "origin": "http://192.0.2.10:7000",
            "api_key": "synthetic-key",
        }
        state = await self.request()
        before = [
            row.document()
            for row in native_boards(
                [
                    {
                        key: value
                        for key, value in row.items()
                        if key not in {"available", "appearance"}
                    }
                    for row in state["boards"]
                ]
            )
        ]
        return dict(
            revision=state["revision"],
            preferred_entry_id=None,
            baseline=state["baseline"],
            appearances=[{"entry_id": "board-a", "appearance": "Black"}],
            native_before=before,
            native_after=[before[0] | {"origin": "192.0.2.20"}],
        )

    async def test_endpoint_edit_uses_same_key_and_preserves_identity_and_journal(self):
        change = await self.proposed()
        verify, reach = AsyncMock(), AsyncMock()
        with patch.dict(
            sys.modules,
            {
                "custom_components.vestahome.connection": SimpleNamespace(
                    async_verify_connection=verify
                ),
                "custom_components.vestahome.provisioning": SimpleNamespace(
                    async_check_origin=reach
                ),
            },
        ):
            result = await self.request("save", change)
        draft = verify.await_args.args[1]
        self.assertEqual(draft.origin, "http://192.0.2.20:7000")
        self.assertEqual(draft.api_key, "synthetic-key")
        self.assertEqual(result["boards"][0]["board_id"], "manufacturer-123")
        self.assertEqual(self.entries.entry.entry_id, "board-a")
        self.assertEqual(self.entries.entry.data["origin"], draft.origin)
        self.assertIsNone(result["recovery"])
        self.assertEqual(self.entries.reloads, ["board-a"])

    async def test_changed_entry_during_tcp_check_never_sends_the_previous_key(self):
        change = await self.proposed()
        verify = AsyncMock()

        async def replace_key(_origin):
            self.entries.entry.data["api_key"] = "synthetic-replacement"

        with (
            patch.dict(
                sys.modules,
                {
                    "custom_components.vestahome.connection": SimpleNamespace(
                        async_verify_connection=verify
                    ),
                    "custom_components.vestahome.provisioning": SimpleNamespace(
                        async_check_origin=replace_key
                    ),
                },
            ),
            self.assertRaises(BoardSettingsError),
        ):
            await self.request("save", change)
        verify.assert_not_awaited()
        self.assertEqual(self.entries.entry.data["api_key"], "synthetic-replacement")
        self.assertEqual(self.entries.entry.data["origin"], "http://192.0.2.10:7000")
        self.assertFalse(self.entries.reloads)

    async def test_failed_verification_keeps_old_endpoint_and_recovery_intent(self):
        change = await self.proposed()
        before = dict(self.entries.entry.data)
        with (
            patch.dict(
                sys.modules,
                {
                    "custom_components.vestahome.connection": SimpleNamespace(
                        async_verify_connection=AsyncMock(
                            side_effect=RuntimeError("synthetic failure")
                        )
                    ),
                    "custom_components.vestahome.provisioning": SimpleNamespace(
                        async_check_origin=AsyncMock()
                    ),
                },
            ),
            self.assertRaises(BoardSettingsError),
        ):
            await self.request("save", change)
        self.assertEqual(self.entries.entry.data, before)
        self.assertFalse(self.entries.reloads)
        self.assertIsNotNone((await self.request())["recovery"])

    async def test_board_id_is_immutable(self):
        change = await self.proposed()
        change["native_after"][0]["board_id"] = "different-hardware"
        with self.assertRaises(BoardSettingsError):
            await self.request("save", change)
        self.assertEqual(self.entries.entry.data["board_id"], "manufacturer-123")
