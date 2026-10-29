"""Live production authorization owners with synthetic HA identity seams only."""

import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

from custom_components.vestahome.gateway_authorization import (
    SCOPES,
    GatewayAuthorizationError,
    PairingAuthority,
    ReceiptAuthority,
)
from custom_components.vestahome.gateway_principal import HaPrincipal
from tests.test_animation_player import SocketFreeTestLoop


class FakeAuth:
    def __init__(self, user, token):
        self.user, self.token = user, token
        self.callbacks = set()
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.release.set()
        self.on_register = lambda: None

    def async_get_refresh_token(self, token_id):
        return self.token if self.token is not None and self.token.id == token_id else None

    async def async_get_user(self, _user_id):
        self.entered.set()
        await self.release.wait()
        return self.user

    def async_register_revoke_token_callback(self, _token_id, callback):
        self.callbacks.add(callback)
        self.on_register()
        return lambda: self.callbacks.remove(callback)

    def revoke(self):
        self.token = None
        for callback in self.callbacks:
            callback()


class FakeBus:
    def __init__(self):
        self.listeners = []

    def async_listen(self, event_type, callback):
        item = (event_type, callback)
        self.listeners.append(item)
        return lambda: self.listeners.remove(item)

    def fire(self, event_type, user_id):
        for kind, callback in list(self.listeners):
            if kind == event_type:
                callback(SimpleNamespace(data={"user_id": user_id}))


class AuthorizationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.owner = object()
        self.current = self.owner
        self.clock = 1000.0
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
        self.auth = FakeAuth(self.user, self.token)
        self.hass = SimpleNamespace(auth=self.auth, bus=FakeBus())
        self.connection = SimpleNamespace(
            hass=self.hass, user=self.user, refresh_token_id=self.token.id, subscriptions={}
        )
        self.registry = PairingAuthority(self.owner)
        self.principals = []

    async def asyncTearDown(self):
        for principal in self.principals:
            principal.close()
        self.registry.close()
        self.assertEqual(self.connection.subscriptions, {})
        self.assertEqual(self.auth.callbacks, set())
        self.assertEqual(self.hass.bus.listeners, [])

    async def bind(self):
        principal = await HaPrincipal.bind(
            self.hass,
            self.connection,
            self.owner,
            lambda owner: owner is self.current,
            listen=self.hass.bus.async_listen,
            now=lambda: self.clock,
        )
        self.principals.append(principal)
        return principal

    async def approved(self):
        principal = await self.bind()
        self.registry.approve(principal, "client-a", SCOPES, frozenset({"board-a"}))
        return principal

    async def test_authentication_is_not_pairing_or_publication_authority(self):
        principal = await self.bind()
        with self.assertRaises(GatewayAuthorizationError):
            self.registry.admit(principal, "client-a", "content")
        self.registry.approve(principal, "client-a", SCOPES, frozenset({"board-a"}))
        self.registry.admit(principal, "client-a", "content").check()
        for scope in ("publish", "schedule", "Content", "result", "", None, []):
            with self.subTest(scope=scope), self.assertRaises(GatewayAuthorizationError):
                self.registry.admit(principal, "client-a", scope)

    async def test_request_client_does_not_select_registration(self):
        principal = await self.approved()
        for client in ("client-b", "Client-a", "", None, []):
            with self.subTest(client=client), self.assertRaises(GatewayAuthorizationError):
                self.registry.admit(principal, client, "content")

    async def test_empty_profile_set_cannot_upgrade_content_scope_to_settings_access(self):
        from custom_components.vestahome.gateway_shared_settings import SharedSettingsGateway

        principal = await self.bind()
        self.registry.approve(principal, "client-a", frozenset({"content"}), frozenset())
        lease = self.registry.admit(principal, "client-a", "content")
        self.assertEqual(lease.scopes, frozenset({"content"}))
        host, bindings = Mock(), Mock()
        client = SimpleNamespace(
            check=lambda: principal.check_owner(self.owner),
            principal=principal,
            sessions=SimpleNamespace(admit=self.registry.admit),
            _resumed_client="client-a",
        )
        with self.assertRaises(GatewayAuthorizationError):
            await SharedSettingsGateway(host, bindings, ()).exchange(client, {}, lambda: None)
        host.read.assert_not_called()
        bindings.assert_not_called()
        self.registry.unpair("client-a")
        with self.assertRaises(GatewayAuthorizationError):
            _ = lease.scopes

    async def test_same_user_second_token_does_not_inherit_grants(self):
        await self.approved()
        second = SimpleNamespace(**vars(self.token))
        second.id = "token-b"
        self.auth.token = second
        self.user.refresh_tokens[second.id] = second
        self.connection.refresh_token_id = second.id
        principal = await self.bind()
        with self.assertRaises(GatewayAuthorizationError):
            self.registry.admit(principal, "client-a", "credential", "board-a")

    async def test_shared_token_or_client_cannot_be_approved_twice(self):
        principal = await self.approved()
        for client in ("client-a", "client-b"):
            with self.assertRaises(GatewayAuthorizationError):
                self.registry.approve(principal, client, SCOPES, frozenset())

    async def test_scope_and_original_receipt_grants_are_enforced(self):
        principal = await self.bind()
        self.registry.approve(principal, "client-a", frozenset({"content"}), frozenset())
        self.registry.admit(
            principal, "client-a", "content", receipt=ReceiptAuthority("client-a", "content", None)
        ).check()
        for receipt in (
            ReceiptAuthority("client-b", "content", None),
            ReceiptAuthority("client-a", "credential", "board-a"),
            ReceiptAuthority("client-a", "publish", "board-a"),
            {"client": "client-a", "scope": "content", "board": None},
        ):
            with self.subTest(receipt=type(receipt)), self.assertRaises(GatewayAuthorizationError):
                self.registry.admit(principal, "client-a", "content", receipt=receipt)

    async def test_board_grants_apply_to_direct_and_original_receipt_reads(self):
        principal = await self.approved()
        for scope in ("board-profile", "credential"):
            self.registry.admit(principal, "client-a", scope, "board-a").check()
            for board in ("board-b", None, [], "Board-a"):
                with self.subTest(board=board), self.assertRaises(GatewayAuthorizationError):
                    self.registry.admit(principal, "client-a", scope, board)
                with self.assertRaises(GatewayAuthorizationError):
                    self.registry.admit(
                        principal,
                        "client-a",
                        "content",
                        "board-a",
                        receipt=ReceiptAuthority("client-a", scope, board),
                    )

    async def test_unpair_and_repair_cannot_resurrect_captured_work(self):
        principal = await self.approved()
        lease = self.registry.admit(principal, "client-a", "content")
        self.registry.unpair("client-a")
        self.registry.approve(principal, "client-a", SCOPES, frozenset({"board-a"}))
        with self.assertRaises(GatewayAuthorizationError):
            lease.check()
        self.registry.admit(principal, "client-a", "content").check()

    async def test_restart_begins_unpaired_and_owner_replacement_fences_old_lease(self):
        principal = await self.approved()
        replacement = PairingAuthority(self.owner)
        with self.assertRaises(GatewayAuthorizationError):
            replacement.admit(principal, "client-a", "content")
        lease = self.registry.admit(principal, "client-a", "content")
        self.current = object()
        with self.assertRaises(GatewayAuthorizationError):
            lease.check()
        replacement.close()

    async def test_other_installation_cannot_use_or_approve_principal(self):
        principal = await self.approved()
        other = PairingAuthority(object())
        try:
            with self.assertRaises(GatewayAuthorizationError):
                other.approve(principal, "client-a", SCOPES, frozenset())
            with self.assertRaises(GatewayAuthorizationError):
                other.admit(principal, "client-a", "content")
        finally:
            other.close()

    async def test_role_token_and_connection_changes_fence_captured_lease(self):
        for mode in (
            "demote",
            "inactive",
            "user",
            "token-id",
            "deleted",
            "token-replaced",
            "membership",
            "token-user",
            "subscriptions",
            "auth-owner",
            "ha-owner",
            "closed",
        ):
            with self.subTest(mode=mode):
                principal = await self.approved()
                lease = self.registry.admit(principal, "client-a", "content")
                if mode == "demote":
                    self.user.is_admin = False
                elif mode == "inactive":
                    self.user.is_active = False
                elif mode == "user":
                    self.connection.user = SimpleNamespace(**vars(self.user))
                elif mode == "token-id":
                    self.connection.refresh_token_id = "token-b"
                elif mode == "deleted":
                    self.auth.token = None
                elif mode == "token-replaced":
                    self.auth.token = SimpleNamespace(**vars(self.token))
                elif mode == "membership":
                    self.user.refresh_tokens.clear()
                elif mode == "token-user":
                    self.token.user = SimpleNamespace(**vars(self.user))
                elif mode == "subscriptions":
                    self.connection.subscriptions = {}
                elif mode == "auth-owner":
                    self.hass.auth = object()
                elif mode == "ha-owner":
                    self.connection.hass = object()
                else:
                    self.registry.close()
                with self.assertRaises(GatewayAuthorizationError):
                    lease.check()
                await self.asyncTearDown()
                await self.asyncSetUp()

    async def test_revocation_and_disconnect_callbacks_do_not_mutate_ha_traversal(self):
        for mode in ("revoke", "disconnect"):
            principal = await self.approved()
            lease = self.registry.admit(principal, "client-a", "content")
            if mode == "revoke":
                self.auth.revoke()
            else:
                for callback in self.connection.subscriptions.values():
                    callback()
                self.connection.subscriptions.clear()
            with self.assertRaises(GatewayAuthorizationError):
                lease.check()
            await self.asyncTearDown()
            await self.asyncSetUp()

    async def test_register_callback_race_and_failure_leave_no_authority(self):
        self.auth.on_register = self.auth.revoke
        with self.assertRaises(GatewayAuthorizationError):
            await self.bind()

    async def test_queued_read_checks_after_current_user_lookup(self):
        for mode in ("demote", "revoke", "disconnect", "replace-user", "owner"):
            self.auth.release.clear()
            task = asyncio.create_task(self.bind())
            async with asyncio.timeout(2):
                await self.auth.entered.wait()
            if mode == "demote":
                self.user.is_admin = False
            elif mode == "revoke":
                self.auth.revoke()
            elif mode == "disconnect":
                for callback in self.connection.subscriptions.values():
                    callback()
            elif mode == "replace-user":
                self.auth.user = SimpleNamespace(**vars(self.user))
            else:
                self.current = object()
            self.auth.release.set()
            with self.assertRaises(GatewayAuthorizationError):
                await task
            await self.asyncTearDown()
            await self.asyncSetUp()

    async def test_cancelled_identity_lookup_releases_owned_callbacks(self):
        self.auth.release.clear()
        task = asyncio.create_task(self.bind())
        async with asyncio.timeout(2):
            await self.auth.entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task

    async def test_tokenless_normal_expired_or_malformed_identity_is_fail_closed(self):
        for mode in (
            "tokenless",
            "normal",
            "expired",
            "access-expired",
            "invalid-expiry",
            "invalid-clock",
            "inactive-owner",
            "unknown-token",
            "invalid-user-id",
        ):
            if mode == "tokenless":
                self.connection.refresh_token_id = None
            elif mode == "normal":
                self.token.token_type = "normal"
            elif mode == "expired":
                self.token.expire_at = self.clock
            elif mode == "access-expired":
                self.clock = 1100
            elif mode == "invalid-expiry":
                self.token.expire_at = float("nan")
            elif mode == "invalid-clock":
                self.clock = float("inf")
            elif mode == "inactive-owner":
                self.user.is_active = False
            elif mode == "unknown-token":
                self.auth.token = None
            else:
                self.user.id = "private-value\n"
            with self.assertRaisesRegex(GatewayAuthorizationError, "^gateway_unauthorized$"):
                await self.bind()
            await self.asyncTearDown()
            await self.asyncSetUp()

    async def test_current_expiry_is_checked_again_before_delivery(self):
        principal = await self.approved()
        lease = self.registry.admit(principal, "client-a", "content")
        self.clock = 1100
        with self.assertRaises(GatewayAuthorizationError):
            lease.check()

    async def test_user_change_event_invalidates_even_if_permission_was_restored(self):
        principal = await self.approved()
        lease = self.registry.admit(principal, "client-a", "content")
        self.hass.bus.fire("user_updated", "another-user")
        lease.check()
        self.hass.bus.fire("user_updated", self.user.id)
        with self.assertRaises(GatewayAuthorizationError):
            lease.check()

    async def test_unavailable_auth_hooks_are_redacted_and_release_all_owned_callbacks(self):
        for failure in ("lookup", "listen", "register"):

            def unavailable(*args):
                raise RuntimeError("synthetic-private-value")

            if failure == "lookup":
                self.auth.async_get_refresh_token = unavailable
            elif failure == "listen":
                self.hass.bus.async_listen = unavailable
            else:
                self.auth.async_register_revoke_token_callback = unavailable
            with self.assertRaisesRegex(GatewayAuthorizationError, "^gateway_unauthorized$"):
                await self.bind()
            await self.asyncTearDown()
            await self.asyncSetUp()

    async def test_cleanup_failure_does_not_skip_other_owned_unsubscriptions(self):
        principal = await self.approved()
        completed = []

        def unavailable():
            raise RuntimeError("synthetic-private-value")

        principal._listeners.insert(0, unavailable)
        principal._listeners.append(lambda: completed.append(True))
        principal.close()
        self.assertEqual(completed, [True])

    async def test_invalid_approval_does_not_allocate_a_registration(self):
        principal = await self.bind()
        for scopes, boards in (
            (frozenset(), frozenset()),
            (frozenset({"publish"}), frozenset()),
            (["content"], frozenset()),
            (SCOPES, ["board-a"]),
            (SCOPES, frozenset({"invalid/board"})),
        ):
            with self.assertRaises(GatewayAuthorizationError):
                self.registry.approve(principal, "client-a", scopes, boards)
        self.assertEqual(self.registry._registrations, {})
        self.assertEqual(self.registry.generation, 0)

    async def test_truthy_nonboolean_owner_proof_does_not_authorize(self):
        with self.assertRaises(GatewayAuthorizationError):
            await HaPrincipal.bind(
                self.hass,
                self.connection,
                self.owner,
                lambda _: "true",
                listen=self.hass.bus.async_listen,
                now=lambda: self.clock,
            )

    async def test_foreign_loop_cannot_use_authority_or_captured_lease(self):
        principal = await self.approved()
        lease = self.registry.admit(principal, "client-a", "content")
        original = self.registry._loop
        self.registry._loop = object()
        try:
            with self.assertRaises(GatewayAuthorizationError):
                self.registry.admit(principal, "client-a", "content")
            with self.assertRaises(GatewayAuthorizationError):
                lease.check()
        finally:
            self.registry._loop = original

    async def test_commit_can_survive_revocation_but_private_reply_is_suppressed(self):
        principal = await self.approved()
        lease = self.registry.admit(principal, "client-a", "content")
        receipt = []
        lease.check()
        receipt.append("committed-original-operation")
        self.auth.revoke()
        replies = []
        with self.assertRaises(GatewayAuthorizationError):
            lease.check()
            replies.append("private")
        self.assertEqual(receipt, ["committed-original-operation"])
        self.assertEqual(replies, [])

    async def test_precommit_fence_blocks_queued_work_after_unpair(self):
        principal = await self.approved()
        lease = self.registry.admit(principal, "client-a", "content")
        entered, release = asyncio.Event(), asyncio.Event()
        commits = []

        async def queued():
            entered.set()
            await release.wait()
            lease.check()
            commits.append("private")

        task = asyncio.create_task(queued())
        async with asyncio.timeout(2):
            await entered.wait()
        self.registry.unpair("client-a")
        release.set()
        with self.assertRaises(GatewayAuthorizationError):
            await task
        self.assertEqual(commits, [])

    async def test_private_identity_is_not_in_repr_and_close_is_idempotent(self):
        principal = await self.approved()
        row = self.registry._registrations[self.token.id]
        self.assertNotIn("token-a", repr(principal))
        self.assertNotIn("token-a", repr(row))
        principal.close()
        principal.close()
        self.registry.close()
        self.registry.close()
        with self.assertRaises(GatewayAuthorizationError):
            self.registry.admit(principal, "client-a", "content")

    async def test_server_receipt_binding_and_generation_changes_retire_commit_fences(self):
        from custom_components.vestahome.gateway_commit_fence import CommitFence

        principal = await self.approved()
        row = self.registry._registrations[self.token.id]
        lease = self.registry.admit(principal, "client-a", "content")
        self.assertEqual(lease.receipt_binding, ("client-a", "user-a", "token-a", row.epoch))
        for transition in ("unpair", "close"):
            fence = CommitFence(lease.check)
            cleanup = lease.watch_commit(fence)
            if transition == "unpair":
                self.registry.unpair("client-a")
            else:
                self.registry.close()
            self.assertFalse(fence._valid)
            cleanup()
            self.assertEqual(self.registry._commit_fences, set())
            if transition != "close":
                self.registry.resume(principal, row)
                lease = self.registry.admit(principal, "client-a", "content")
