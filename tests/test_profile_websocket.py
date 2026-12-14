"""Exercise the authenticated fixed identity response, without storage or worker use."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from custom_components.vestahome.publication_author import ASSISTANT_NAME
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_schedule_authority import production_body


class ProfileWebsocketTests(unittest.TestCase):
    def setUp(self):
        self.loop = SocketFreeTestLoop()
        self.addCleanup(self.loop.close)
        self.user = SimpleNamespace(id="trusted-user", is_admin=True)
        self.results, self.errors = [], []
        self.connection = SimpleNamespace(
            user=self.user,
            send_result=lambda *args: self.results.append(args),
            send_error=lambda *args: self.errors.append(args),
        )
        self.worker = AsyncMock(side_effect=AssertionError("Profile response called the worker"))
        self.owner = SimpleNamespace(service=SimpleNamespace(_call=self.worker, state="ready"))
        self.hass = SimpleNamespace(data={"owner": self.owner})
        path = Path(__file__).parents[1] / "custom_components/vestahome/profile_websocket.py"
        self.respond = production_body(
            path, "websocket_profile", {"DATA_KEY": "owner", "ASSISTANT_NAME": ASSISTANT_NAME}
        )

    def request(self, **fields):
        self.loop.run_until_complete(
            self.respond(
                self.hass, self.connection, {"id": 1, "type": "vestahome/profile", **fields}
            )
        )
        self.worker.assert_not_called()

    def test_read_returns_the_fixed_identity_without_worker_or_storage(self):
        self.request(action="read")
        self.assertEqual(self.results, [(1, {"name": "VestaHome Assistant"})])
        self.assertEqual(self.errors, [])

    def test_read_rejects_a_submitted_actor_and_profile_updates(self):
        for fields in (
            {"action": "read", "actor": "other"},
            {"action": "save", "name": "Synthetic private name"},
            {"action": "read", "name": "Synthetic private name"},
        ):
            with self.subTest(fields=fields):
                self.request(**fields)
                self.assertEqual(self.errors[-1][1], "profile_unavailable")
        self.assertEqual(self.results, [])

    def test_missing_principal_inactive_owner_or_nonadmin_receives_no_profile(self):
        for user in (
            None,
            SimpleNamespace(id="user", is_admin=False),
            SimpleNamespace(id="", is_admin=True),
        ):
            with self.subTest(user=user):
                self.connection.user = user
                self.request(action="read")
                self.assertEqual(self.errors[-1][1], "profile_unavailable")
        self.connection.user = self.user
        for status in ("closing", "closed"):
            self.owner.service.state = status
            self.request(action="read")
            self.assertEqual(self.errors[-1][1], "profile_unavailable")
        self.assertEqual(self.results, [])
