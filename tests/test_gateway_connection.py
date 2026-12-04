"""Read-only connection checks over synthetic HA identity and setup, never sockets."""

import ast
import asyncio
import hashlib
import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from custom_components.vestahome.gateway_connection import (
    CAPABILITY,
    COMMAND,
    MAX_BYTES,
    STATE_KEY,
    classify_response,
    descriptor,
)
from custom_components.vestahome.gateway_connection_host import (
    async_check,
    begin_setup,
    finish_setup,
)
from custom_components.vestahome.gateway_principal import HaPrincipal
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_gateway_authorization import FakeAuth, FakeBus
from tools.check_gateway_connection import check_document, read_vectors


def response(result=None):
    return json.dumps(
        {
            "id": 1,
            "type": "result",
            "success": True,
            "result": descriptor() if result is None else result,
        }
    ).encode()


class ConnectionCodecTests(unittest.TestCase):
    def test_registered_async_adapter_keeps_admin_check_outside_async_scheduling(self):
        root = Path(__file__).resolve().parents[1] / "custom_components" / "vestahome"
        adapter = ast.parse((root / "gateway_connection_websocket.py").read_text(encoding="utf-8"))
        handler = next(node for node in adapter.body if isinstance(node, ast.AsyncFunctionDef))
        names = [
            ast.unparse(decorator.func if isinstance(decorator, ast.Call) else decorator)
            for decorator in handler.decorator_list
        ]
        self.assertEqual(
            names,
            [
                "websocket_api.websocket_command",
                "websocket_api.require_admin",
                "websocket_api.async_response",
            ],
        )
        setup = ast.parse((root / "__init__.py").read_text(encoding="utf-8"))
        registrations = [
            node
            for node in ast.walk(setup)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "async_register_command"
            and len(node.args) == 2
            and isinstance(node.args[1], ast.Name)
            and node.args[1].id == "websocket_connection_check"
        ]
        self.assertEqual(len(registrations), 1)

    def test_descriptor_and_limits_are_independent_of_pairing_content_or_physical_boards(self):
        original = response()
        self.assertEqual(classify_response(original), "Completed")
        self.assertEqual(classify_response(original.ljust(MAX_BYTES)), "Completed")
        for data in (
            original.ljust(MAX_BYTES + 1),
            bytearray(original),
            b"\xef\xbb\xbf" + original,
            b"\xff",
            b"[]",
        ):
            self.assertEqual(classify_response(data), "InvalidMessage")
        first = descriptor()
        first["capabilities"].clear()
        self.assertEqual(
            descriptor()["capabilities"],
            [
                CAPABILITY,
                "rotation-deliveries-v1",
                "publication-saver-v1",
                "category-permissions-v1",
                "admin-history-delete-v1",
                "client-platform-v1",
                "library-delta-v1",
                "library-peer-delta-v1",
                "rotation-get-batch-v1",
                "library-rejections-v1",
                "library-rejections-v2",
                "note-library-policy-v1",
            ],
        )
        self.assertEqual(set(descriptor()), {"product", "version", "capabilities"})

    def test_invalid_capabilities_versions_unicode_duplicates_and_depth_fail_closed(self):
        for name in ("", "space forbidden", "\u00e9", "a" * 65, None, [], {}):
            value = descriptor()
            value["capabilities"] = [name]
            self.assertEqual(classify_response(response(value)), "InvalidMessage")
        for version in (None, True, "1", 1.0, -1, 0, 2147483648):
            value = descriptor()
            value["version"] = version
            self.assertEqual(classify_response(response(value)), "InvalidMessage")
        for names in ([CAPABILITY, CAPABILITY], [f"cap-{index}" for index in range(33)], {}):
            value = descriptor()
            value["capabilities"] = names
            self.assertEqual(classify_response(response(value)), "InvalidMessage")
        for data in (
            b'{"id":1,"type":"result","success":false,"error":{"code":"x","code":"y","message":"x"}}',
            b'{"id":1,"type":"result","success":false,"error":{"code":"x","message":"\\ud800"}}',
            b'{"id":1,"type":"result","success":false,"error":{"code":"x","message":"x","nested":[[[]]]}}',
            b'{"id":1,"type":"result","success":false,"error":{"code":"x","message":"x","n":NaN}}',
        ):
            self.assertEqual(classify_response(data), "InvalidMessage")

    def test_explicit_checker_preserves_pinned_contracts_and_rejects_wrong_hash_or_expectations(
        self,
    ):
        document = {
            "version": 1,
            "cases": [{"id": "compatible", "json": response().decode(), "status": "Completed"}],
        }
        self.assertEqual(check_document(document), 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cases.json"
            data = json.dumps(document).encode()
            path.write_bytes(data)
            self.assertEqual(read_vectors(path, hashlib.sha256(data).hexdigest()), 1)
            with self.assertRaises(ValueError):
                read_vectors(path, "0" * 64)
        document["cases"][0]["status"] = "Incompatible"
        with self.assertRaises(ValueError):
            check_document(document)
        for invalid in (None, {}, {"version": True, "cases": []}, {"version": 1, "cases": []}):
            with self.assertRaises(ValueError):
                check_document(invalid)


class ConnectionHostTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.user = SimpleNamespace(id="user-a", is_active=True, is_admin=True, refresh_tokens={})
        self.token = SimpleNamespace(
            id="token-a",
            user=self.user,
            token_type="long_lived_access_token",
            created_at=datetime.fromtimestamp(900, UTC),
            access_token_expiration=timedelta(seconds=200),
            expire_at=None,
        )
        self.user.refresh_tokens[self.token.id] = self.token
        self.hass = SimpleNamespace(
            data={}, auth=FakeAuth(self.user, self.token), bus=FakeBus(), is_stopping=False
        )
        self.replies = []
        self.connection = SimpleNamespace(
            hass=self.hass,
            user=self.user,
            refresh_token_id=self.token.id,
            subscriptions={},
            send_result=lambda identity, value: self.replies.append((identity, value)),
            send_error=lambda identity, code, _message: self.replies.append((identity, code)),
        )
        self.state = begin_setup(self.hass)
        finish_setup(self.hass, self.state)

    async def asyncTearDown(self):
        self.assertEqual(self.connection.subscriptions, {})
        self.assertEqual(self.hass.auth.callbacks, set())
        self.assertEqual(self.hass.bus.listeners, [])

    async def bind(self, hass, connection, owner, current):
        return await HaPrincipal.bind(
            hass, connection, owner, current, listen=hass.bus.async_listen, now=lambda: 1000.0
        )

    async def check(self, message=None):
        await async_check(
            self.hass,
            self.connection,
            {"id": 1, "type": COMMAND, "version": 1} if message is None else message,
            bind=self.bind,
        )

    async def test_success_is_only_a_constant_descriptor_without_identity_store_or_content(self):
        await self.check()
        self.assertEqual(self.replies, [(1, descriptor())])
        self.assertEqual(set(self.hass.data), {STATE_KEY})

    async def test_unsupported_version_missing_setup_and_shutdown_never_return_success(self):
        await self.check({"id": 1, "type": COMMAND, "version": 2})
        self.assertEqual(self.replies.pop(), (1, "incompatible"))
        self.state["ready"] = False
        await self.check()
        self.assertEqual(self.replies.pop(), (1, "unavailable"))
        self.hass.is_stopping = True
        finish_setup(self.hass, self.state)
        self.assertFalse(self.state["ready"])
        await self.check()
        self.assertEqual(self.replies.pop(), (1, "unavailable"))

    async def test_non_admin_inactive_normal_token_or_wrong_identity_is_denied(self):
        for field, value in (("is_admin", False), ("is_active", False)):
            setattr(self.user, field, value)
            await self.check()
            self.assertEqual(self.replies.pop(), (1, "unauthorized"))
            setattr(self.user, field, True)
        for token_type in ("normal", "system"):
            self.token.token_type = token_type
            await self.check()
            self.assertEqual(self.replies.pop(), (1, "unauthorized"))
        self.token.token_type = "long_lived_access_token"
        self.connection.refresh_token_id = None
        await self.check()
        self.assertEqual(self.replies.pop(), (1, "unauthorized"))

    async def test_revocation_setup_replacement_shutdown_and_cancel_during_lookup_do_not_leak_success(
        self,
    ):
        for mode in ("revoke", "replace", "shutdown", "cancel"):
            self.replies.clear()
            self.hass.auth.token = self.token
            self.hass.is_stopping = False
            self.state = begin_setup(self.hass)
            finish_setup(self.hass, self.state)
            self.hass.auth.entered.clear()
            self.hass.auth.release.clear()
            task = asyncio.create_task(self.check())
            try:
                await asyncio.wait_for(self.hass.auth.entered.wait(), 2)
                if mode == "revoke":
                    self.hass.auth.revoke()
                elif mode == "replace":
                    replacement = begin_setup(self.hass)
                    finish_setup(self.hass, self.state)
                    self.assertFalse(replacement["ready"])
                elif mode == "shutdown":
                    self.hass.is_stopping = True
                else:
                    task.cancel()
            finally:
                self.hass.auth.release.set()
            if mode == "cancel":
                with self.assertRaises(asyncio.CancelledError):
                    await task
            else:
                await asyncio.wait_for(task, 2)
            self.assertFalse(any(type(reply[1]) is dict for reply in self.replies))
            self.assertEqual(self.connection.subscriptions, {})
            self.assertEqual(self.hass.auth.callbacks, set())

    async def test_untrusted_request_claims_and_invalid_ids_do_not_bind_or_initialize(self):
        for message in (
            {"id": True},
            {"id": 0},
            {"id": 1, "type": COMMAND, "version": True},
            {"id": 1, "type": COMMAND, "version": 1, "owner": {}},
            {"id": 1, "type": "other", "version": 1},
        ):
            await self.check(message)
        self.assertFalse(any(type(reply[1]) is dict for reply in self.replies))
        self.assertEqual(set(self.hass.data), {STATE_KEY})
