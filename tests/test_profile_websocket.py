"""Execute the product responder with fake HA principal/worker boundaries."""

import ast
import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from custom_components.vestahome.action_attribution import record_action
from custom_components.vestahome.user_profiles import UserProfiles
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_user_profiles import seed_profile


class Lease:
    def __init__(self):
        self.active = True

    def __call__(self):
        self.active = False


def responder():
    path = Path(__file__).resolve().parents[1] / "custom_components/vestahome/profile_websocket.py"
    function = next(
        node
        for node in ast.parse(path.read_text(encoding="utf-8")).body
        if isinstance(node, ast.AsyncFunctionDef)
    )
    function.decorator_list = []
    namespace = {
        "asyncio": asyncio,
        "DATA_KEY": "owner",
        "LEASE": "profile",
        "_RequestLease": Lease,
    }
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
    return namespace[function.name]


class ProfileWebsocketTests(unittest.TestCase):
    def setUp(self):
        self.loop = SocketFreeTestLoop()
        self.addCleanup(self.loop.close)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.profiles = UserProfiles(Path(self.directory.name) / "profile.json")
        self.user = SimpleNamespace(id="trusted-user", is_admin=True)
        self.results, self.errors = [], []
        self.connection = SimpleNamespace(
            user=self.user,
            subscriptions={},
            send_result=lambda *args: self.results.append(args),
            send_error=lambda *args: self.errors.append(args),
        )
        self.owner = SimpleNamespace(
            profiles=self.profiles, service=SimpleNamespace(_call=self.call, state="ready")
        )
        self.hass = SimpleNamespace(data={"owner": self.owner})

    async def call(self, method, *args):
        return method(*args)

    def request(self, **fields):
        self.loop.run_until_complete(
            responder()(
                self.hass, self.connection, {"id": 1, "type": "vestahome/profile", **fields}
            )
        )

    def test_own_name_uses_host_identity_and_rejects_forged_actor(self):
        self.request(action="read")
        self.assertEqual(self.results[-1], (1, {"name": "VestaHome Assistant"}))
        self.request(action="save", name="Forged", actor="other")
        self.assertEqual(
            self.profiles.request("trusted-user", "read"), {"name": "VestaHome Assistant"}
        )
        self.assertEqual(len(self.errors), 1)

    def test_disconnected_or_replaced_user_receives_no_late_profile(self):
        for changed_user in (False, True):
            with self.subTest(changed_user=changed_user):
                self.connection.user = self.user

                async def changed(method, *args, changed_user=changed_user):
                    value = method(*args)
                    if changed_user:
                        self.connection.user = SimpleNamespace(id="other", is_admin=True)
                    else:
                        self.connection.subscriptions["profile"]()
                    return value

                self.owner.service._call = changed
                self.request(action="read")
                self.assertEqual(self.results, [])
        self.assertEqual(
            self.profiles.request("trusted-user", "read"), {"name": "VestaHome Assistant"}
        )

    def test_worker_failure_has_fixed_error_and_no_success(self):
        async def failed(*_args):
            raise OSError("private synthetic path")

        self.owner.service._call = failed
        self.request(action="read")
        self.assertEqual(self.results, [])
        self.assertEqual(
            self.errors, [(1, "profile_unavailable", "Your name could not be loaded or saved.")]
        )

    def test_legacy_schedule_actor_resolves_renamed_profile(self):
        seed_profile(self.profiles, "trusted-user", "Alex")
        self.profiles.record("trusted-user", "schedule_create", "schedule:1")
        seed_profile(self.profiles, "trusted-user", "Sam")
        self.assertEqual(self.profiles.schedule_actor("schedule"), "trusted-user")
        self.assertEqual(self.profiles.resolve_actor("trusted-user"), "VestaHome Assistant")

    def test_native_annotation_failure_keeps_confirmed_configuration_outcome(self):
        async def failed(*_args):
            raise OSError("private synthetic path")

        self.owner.service._call = failed
        with self.assertLogs(
            "custom_components.vestahome.action_attribution", level="ERROR"
        ) as captured:
            self.loop.run_until_complete(
                record_action(self.owner, self.user, "edit_board", "target")
            )
        self.assertEqual(self.owner.profile_error, "profile_unavailable")
        self.assertNotIn("private", " ".join(captured.output))
