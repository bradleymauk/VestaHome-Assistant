"""Execute the product responder with fake HA principal/worker boundaries."""

import ast
import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from custom_components.vestahome.action_attribution import (
    record_action,
    record_library,
    record_schedule,
)
from custom_components.vestahome.user_profiles import UserProfiles
from tests.test_animation_player import SocketFreeTestLoop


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
        self.request(action="save", name="Alex")
        self.assertEqual(self.results[-1], (1, {"name": "Alex"}))
        self.request(action="save", name="Forged", actor="other")
        self.assertEqual(self.profiles.request("trusted-user", "read"), {"name": "Alex"})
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
                self.request(action="save", name="Alex")
                self.assertEqual(self.results, [])
        self.assertEqual(self.profiles.request("trusted-user", "read"), {"name": "Alex"})

    def test_worker_failure_has_fixed_error_and_no_success(self):
        async def failed(*_args):
            raise OSError("private synthetic path")

        self.owner.service._call = failed
        self.request(action="save", name="Alex")
        self.assertEqual(self.results, [])
        self.assertEqual(
            self.errors, [(1, "profile_unavailable", "Your name could not be loaded or saved.")]
        )

    def test_confirmed_actions_record_references_but_prepare_does_not(self):
        self.profiles.request("trusted-user", "save", "Alex")
        import json

        async def run():
            reply = json.dumps(
                {"status": "committed", "references": [{"id": "board", "revision": "2"}]}
            )
            await record_library(
                self.owner, self.user, json.dumps({"op": "prepare", "command": "create"}), reply
            )
            self.assertEqual(self.profiles.resolve("create", "board:2"), "")
            await record_library(
                self.owner, self.user, json.dumps({"op": "execute", "command": "create"}), reply
            )
            await record_schedule(
                self.owner, self.user, {"op": "create", "id": "schedule"}, '{"generation":"1"}'
            )

        self.loop.run_until_complete(run())
        self.profiles.request("trusted-user", "save", "Sam")
        self.assertEqual(self.profiles.resolve("create", "board:2"), "Sam")
        self.assertEqual(self.profiles.resolve("schedule_create", "schedule:1"), "Sam")

    def test_metadata_failure_does_not_reclassify_a_confirmed_publish_as_uncertain(self):
        async def failed(*_args):
            raise OSError("private synthetic path")

        self.owner.service._call = failed
        with self.assertLogs(
            "custom_components.vestahome.action_attribution", level="ERROR"
        ) as captured:
            self.loop.run_until_complete(record_action(self.owner, self.user, "publish", "target"))
        self.assertEqual(self.owner.profile_error, "profile_unavailable")
        self.assertNotIn("private", " ".join(captured.output))
