"""Browser admission errors stay distinct from storage faults; no HA or network."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from custom_components.vestahome.connected_library_browser import request, with_reviewer
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.library_host import DATA_KEY
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class BrowserBoundaryTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_rejected_browser_binding_reports_unauthorized(self):
        library = SimpleNamespace()
        hass = SimpleNamespace(data={DATA_KEY: library}, is_stopping=False)
        with self.assertRaises(LibraryError) as raised:
            await request(
                hass,
                object(),
                library,
                "{}",
                SimpleNamespace(active=True),
                bind=AsyncMock(side_effect=GatewayAuthorizationError()),
            )
        self.assertEqual(raised.exception.code, "unauthorized")

    async def test_revoked_reviewer_is_closed_and_reports_unauthorized(self):
        library = SimpleNamespace(connected_library=object())
        hass = SimpleNamespace(data={DATA_KEY: library}, is_stopping=False)
        closed = []

        def revoked(_owner):
            raise GatewayAuthorizationError()

        reviewer = SimpleNamespace(check_owner=revoked, close=lambda: closed.append(True))
        with self.assertRaises(LibraryError) as raised:
            await request(
                hass,
                object(),
                library,
                "{}",
                SimpleNamespace(active=True),
                bind=AsyncMock(return_value=reviewer),
            )
        self.assertEqual(raised.exception.code, "unauthorized")
        self.assertEqual(closed, [True])

    async def test_owner_replacement_retires_the_entire_browser_operation(self):
        carrier = SimpleNamespace(request=AsyncMock(return_value="reviewed"))
        library = SimpleNamespace(connected_library=carrier)
        hass = SimpleNamespace(data={DATA_KEY: library}, is_stopping=False)
        replacement = SimpleNamespace(request=AsyncMock())
        closed = []
        reviewer = SimpleNamespace(
            user_id="ha_admin",
            token_id="ha_browser",
            check_owner=lambda _: None,
            close=lambda: closed.append(True),
        )
        bind = AsyncMock(return_value=reviewer)

        async def operation(exchange):
            self.assertEqual(await exchange("policy"), "reviewed")
            library.connected_library = replacement
            return await exchange("change")

        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await with_reviewer(
                hass, object(), library, SimpleNamespace(active=True), operation, bind=bind
            )
        bind.assert_awaited_once()
        carrier.request.assert_awaited_once()
        replacement.request.assert_not_awaited()
        self.assertEqual(closed, [True])

    async def test_owner_replacement_during_reviewer_binding_refuses_dispatch(self):
        original = SimpleNamespace(request=AsyncMock())
        replacement = SimpleNamespace(request=AsyncMock())
        library = SimpleNamespace(connected_library=original)
        hass = SimpleNamespace(data={DATA_KEY: library}, is_stopping=False)
        close = Mock()
        reviewer = SimpleNamespace(check_owner=lambda _: None, close=close)

        async def bind(_hass, _connection, _owner, current):
            self.assertTrue(current(library))
            library.connected_library = replacement
            self.assertFalse(current(library))
            return reviewer

        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await request(
                hass, object(), library, "private-request", SimpleNamespace(active=True), bind=bind
            )
        original.request.assert_not_called()
        replacement.request.assert_not_called()
        close.assert_called_once()
