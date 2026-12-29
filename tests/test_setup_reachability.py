"""Setup address admission over fake DNS/sockets; no device access."""

import asyncio
import ipaddress
import socket
import sys
import unittest
from itertools import product
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import urlsplit

from custom_components.vestahome.domain.configuration import InvalidOrigin, normalize_setup_origin
from custom_components.vestahome.errors import CannotConnect
from tests import test_board_management as management_fixture
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_board_setup import DETAILS, ROOT, flow_fixture
from tests.test_schedule_authority import production_body


def reachability(connection):
    return production_body(
        ROOT / "provisioning.py",
        "async_check_origin",
        dict(
            asyncio=asyncio,
            ipaddress=ipaddress,
            socket=SimpleNamespace(
                AF_INET=socket.AF_INET,
                SOCK_STREAM=socket.SOCK_STREAM,
                socket=MagicMock(return_value=connection),
            ),
            normalize_setup_origin=normalize_setup_origin,
            urlsplit=urlsplit,
            REQUEST_TIMEOUT_SECONDS=8,
            CannotConnect=CannotConnect,
        ),
    )


class SetupReachabilityTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def test_mobile_app_addresses_normalize_without_weakening_origin_validation(self):
        for value, expected in (
            ("vestaboard-7130424b.local", "http://vestaboard-7130424b.local:7000"),
            ("192.0.2.5", "http://192.0.2.5:7000"),
            (" board.local:8123 ", "http://board.local:8123"),
            ("http://board.local:7001", "http://board.local:7001"),
            ("http://board.local", "http://board.local"),
        ):
            self.assertEqual(normalize_setup_origin(value), expected)
        for value in (
            "board.local/path",
            "https://board.local",
            "user:secret@board.local",
            "127.1",
            "[::1]",
            "board.local:0",
            "board.local:",
            "board.local..",
            "board.local\n",
        ):
            with self.subTest(value=value), self.assertRaises(InvalidOrigin):
                normalize_setup_origin(value)

    async def test_plug_preserves_the_hostname_and_next_requires_a_fresh_check(self):
        for model in ("Flagship", "Note"):
            flow, _, _, check, activate, verify = flow_fixture()
            if model == "Note":
                await flow.async_step_note()
            origin = "board.local"
            result = await flow._async_board_setup(
                {"board_id": "", "origin": origin, "action": "test_address"}
            )
            check.assert_awaited_once_with(origin)
            self.assertEqual(result["description_placeholders"]["tested_origin"], origin)
            self.assertEqual(result["description_placeholders"]["address_checked_origin"], "")
            self.assertNotIn("origin", flow._board_details)
            self.assertEqual(result["description_placeholders"]["configuration_product"], model)
            result = await flow._async_board_setup(
                DETAILS | {"origin": origin, "action": "check_address"}
            )
            self.assertEqual(check.await_count, 2)
            check.assert_awaited_with("http://board.local:7000")
            self.assertEqual(
                result["description_placeholders"]["address_checked_origin"],
                "http://board.local:7000",
            )
            self.assertEqual(flow._board_details["origin"], "http://board.local:7000")
            flow.async_create_entry.assert_not_called()
            activate.assert_not_awaited()
            verify.assert_not_awaited()

    async def test_failed_or_cancelled_address_checks_cannot_open_authentication(self):
        for model, action in product(("Flagship", "Note"), ("test_address", "check_address")):
            for failure in (CannotConnect(), asyncio.CancelledError()):
                flow, _, _, check, activate, verify = flow_fixture()
                if model == "Note":
                    await flow.async_step_note()
                check.side_effect = failure
                if isinstance(failure, asyncio.CancelledError):
                    with self.assertRaises(asyncio.CancelledError):
                        await flow._async_board_setup(DETAILS | {"action": action})
                else:
                    result = await flow._async_board_setup(DETAILS | {"action": action})
                    self.assertEqual(result["errors"], {"origin": "address_unreachable"})
                    placeholders = result["description_placeholders"]
                    self.assertEqual(placeholders["address_checked_origin"], "")
                    self.assertNotIn("tested_origin", placeholders)
                    self.assertEqual(placeholders["configuration_product"], model)
                check.assert_awaited_once()
                flow.async_create_entry.assert_not_called()
                activate.assert_not_awaited()
                verify.assert_not_awaited()

    async def test_removed_flow_discards_late_address_success(self):
        for action in ("test_address", "check_address"):
            flow, progress, _, check, _, _ = flow_fixture()
            check.side_effect = lambda _origin, progress=progress: progress.clear()
            with self.assertRaises(asyncio.CancelledError):
                await flow._async_board_setup(DETAILS | {"action": action})
            flow.async_create_entry.assert_not_called()

    async def test_tcp_check_uses_only_resolved_ip_and_always_closes_socket(self):
        for failure in (None, OSError("private host"), TimeoutError(), asyncio.CancelledError()):
            connection = MagicMock()
            loop = asyncio.get_running_loop()
            check = reachability(connection)
            with (
                patch.object(
                    loop, "getaddrinfo", return_value=[(0, 0, 0, "", ("192.0.2.5", 8123))]
                ) as lookup,
                patch.object(loop, "sock_connect", AsyncMock(side_effect=failure)) as connect,
                patch.object(asyncio, "timeout", wraps=asyncio.timeout) as timeout,
            ):
                if failure is None:
                    await check("board.local:8123")
                else:
                    expected = (
                        asyncio.CancelledError
                        if isinstance(failure, asyncio.CancelledError)
                        else CannotConnect
                    )
                    with self.assertRaises(expected):
                        await check("board.local:8123")
                timeout.assert_called_once_with(8)
                lookup.assert_awaited_once_with(
                    "board.local", 8123, family=socket.AF_INET, type=socket.SOCK_STREAM
                )
                connect.assert_awaited_once_with(connection, ("192.0.2.5", 8123))
            connection.setblocking.assert_called_once_with(False)
            connection.close.assert_called_once()
            connection.send.assert_not_called()
            connection.sendall.assert_not_called()


class EditReachabilityTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop
    asyncSetUp = management_fixture.ManagementTests.asyncSetUp
    request = management_fixture.ManagementTests.request

    async def test_edit_accepts_bare_addresses_and_separates_validation_from_port_failure(self):
        from custom_components.vestahome.domain.board_settings import BoardSettingsError

        loop, connection = asyncio.get_running_loop(), MagicMock()
        with (
            patch.dict(
                sys.modules,
                {
                    "custom_components.vestahome.provisioning": SimpleNamespace(
                        async_check_origin=reachability(connection)
                    )
                },
            ),
            patch.object(
                loop, "getaddrinfo", return_value=[(0, 0, 0, "", ("192.0.2.5", 7000))]
            ) as lookup,
            patch.object(loop, "sock_connect", AsyncMock()) as connect,
        ):
            for model in ("Note", "Flagship"):
                self.entries.entry.data = {"product": model}
                request = {"entry_id": "board-a", "origin": "192.0.2.5"}
                lookup.reset_mock()
                connect.reset_mock()
                with self.assertRaisesRegex(BoardSettingsError, "invalid_origin"):
                    await self.request("check_address", request | {"origin": "board.local/path"})
                lookup.assert_not_awaited()
                connect.assert_not_awaited()
                connect.side_effect = ConnectionRefusedError()
                with self.assertRaisesRegex(BoardSettingsError, "address_unreachable"):
                    await self.request("check_address", request)
                connect.assert_awaited_once_with(connection, ("192.0.2.5", 7000))
                connect.side_effect = None
                result = await self.request("check_address", request)
                self.assertEqual(result, {"entry_id": "board-a", "tested_origin": "192.0.2.5"})
                self.assertEqual(connect.await_count, 2)
                self.assertFalse(self.entries.writes)
                self.assertFalse(self.entries.reloads)
