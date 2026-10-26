"""Setup address admission over fake DNS/sockets; no device access."""

import asyncio
import socket
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import urlsplit

from custom_components.vestahome.domain.configuration import InvalidOrigin, normalize_setup_origin
from custom_components.vestahome.errors import CannotConnect
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_board_setup import DETAILS, ROOT, flow_fixture
from tests.test_schedule_authority import production_body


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

    async def test_details_check_returns_exact_normalized_origin_without_keys_or_entry(self):
        flow, _progress, _areas, resolve, activate, verify = flow_fixture()
        check = flow._async_board_setup.__globals__["async_check_origin"]
        result = await flow._async_board_setup(
            DETAILS | {"origin": "board.local", "action": "check_address"}
        )
        check.assert_awaited_once_with("http://board.local:7000")
        self.assertEqual(
            result["description_placeholders"]["address_checked_origin"], "http://board.local:7000"
        )
        flow.async_create_entry.assert_not_called()
        resolve.assert_not_awaited()
        activate.assert_not_awaited()
        verify.assert_not_awaited()

    async def test_failed_or_cancelled_address_checks_cannot_open_authentication(self):
        for failure in (CannotConnect(), asyncio.CancelledError()):
            flow, _progress, _areas, _resolve, activate, _verify = flow_fixture()
            check = flow._async_board_setup.__globals__["async_check_origin"]
            check.side_effect = failure
            if isinstance(failure, asyncio.CancelledError):
                with self.assertRaises(asyncio.CancelledError):
                    await flow._async_board_setup(DETAILS | {"action": "check_address"})
            else:
                result = await flow._async_board_setup(DETAILS | {"action": "check_address"})
                self.assertEqual(result["errors"], {"origin": "address_unreachable"})
                self.assertEqual(result["description_placeholders"]["address_checked_origin"], "")
            flow.async_create_entry.assert_not_called()
            activate.assert_not_awaited()

    async def test_removed_flow_discards_late_address_success(self):
        flow, progress, _areas, _resolve, _activate, _verify = flow_fixture()
        flow._async_board_setup.__globals__["async_check_origin"].side_effect = lambda _origin: (
            progress.clear()
        )
        with self.assertRaises(asyncio.CancelledError):
            await flow._async_board_setup(DETAILS | {"action": "check_address"})
        flow.async_create_entry.assert_not_called()

    async def test_tcp_check_uses_only_resolved_ip_and_always_closes_socket(self):
        for failure in (None, OSError("private host"), TimeoutError(), asyncio.CancelledError()):
            connection = MagicMock()
            namespace = dict(
                asyncio=asyncio,
                socket=SimpleNamespace(
                    AF_INET=socket.AF_INET,
                    SOCK_STREAM=socket.SOCK_STREAM,
                    socket=MagicMock(return_value=connection),
                ),
                async_resolve_origin=AsyncMock(return_value="http://192.0.2.5:7000"),
                urlsplit=urlsplit,
                REQUEST_TIMEOUT_SECONDS=8,
                CannotConnect=CannotConnect,
            )
            check = production_body(ROOT / "provisioning.py", "async_check_origin", namespace)
            with patch.object(
                asyncio.get_running_loop(), "sock_connect", AsyncMock(side_effect=failure)
            ) as connect:
                if failure is None:
                    await check("board.local")
                else:
                    expected = (
                        asyncio.CancelledError
                        if isinstance(failure, asyncio.CancelledError)
                        else CannotConnect
                    )
                    with self.assertRaises(expected):
                        await check("board.local")
                connect.assert_awaited_once_with(connection, ("192.0.2.5", 7000))
            connection.setblocking.assert_called_once_with(False)
            connection.close.assert_called_once()
