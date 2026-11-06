"""Browser admission errors stay distinct from storage faults; no HA or network."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from custom_components.vestahome.connected_library_browser import request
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
