"""Approved credential receive and original lookup with real isolated private stores."""

import asyncio
import json
import unittest
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.board_provisioning_store import BoardProvisioningStore
from custom_components.vestahome.connected_board_settings import ConnectedBoardSettings
from custom_components.vestahome.domain.shared_settings import SharedSettingsError
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.gateway_board_provisioning import request
from tests import test_board_management as native_fixture
from tests import test_gateway_shared_settings as settings_fixture
from tests.test_shared_settings import BOARD, ZONES, Permit


class CredentialExchangeTests(unittest.IsolatedAsyncioTestCase):
    scopes = ("board-profile", "content", "credential")
    loop_factory = settings_fixture.SettingsExchangeTests.loop_factory
    make_store = settings_fixture.SettingsExchangeTests.make_store
    make_host = settings_fixture.SettingsExchangeTests.make_host
    capture = settings_fixture.SettingsExchangeTests.capture
    before_state = settings_fixture.SettingsExchangeTests.before_state
    commit = settings_fixture.SettingsExchangeTests.commit
    payload = settings_fixture.SettingsExchangeTests.payload
    resume = settings_fixture.SettingsExchangeTests.resume
    check = settings_fixture.SettingsExchangeTests.check
    exchange = settings_fixture.SettingsExchangeTests.exchange

    async def asyncSetUp(self):
        await settings_fixture.SettingsExchangeTests.seed_settings(self)
        store = BoardProvisioningStore(self.root / "board-provisioning", self.before.context)
        await self.execute(partial(store.initialize, Permit()))
        await self.execute(partial(store.bind, BOARD, "board-a", frozenset({"board-a"}), Permit()))
        self.settings = ConnectedBoardSettings(
            self.library,
            self.root,
            lambda: [dict(native="board-a")],
            lambda: self.before.context[:2],
            ZONES,
        )
        self.gateway = await self.settings.open(self.before.context, self.check)
        self.participant = self.gateway.host
        self.private = self.library.board_provisioning.host

    async def test_application_composition_owns_one_durable_registry_and_backup_pause(self):
        self.assertIs(await self.settings.open(self.before.context, self.check), self.gateway)
        self.assertIs(self.library.shared_settings.bindings(), self.private.current_bindings())
        await self.private.pause_for_backup()
        with self.assertRaises(SharedSettingsError):
            self.library.shared_settings.bindings()
        with self.assertRaises(SharedSettingsError):
            await self.exchange(self.wire(str(uuid4())))
        self.private.resume_after_backup()
        self.assertIsNotNone(await self.exchange(self.wire(str(uuid4()))))
        self.private.begin_close()
        with self.assertRaises(SharedSettingsError):
            self.library.shared_settings.bindings()

    async def asyncTearDown(self):
        self.release.set()
        await self.library.board_configuration.stop()
        await self.private.stop()
        await settings_fixture.SettingsExchangeTests.asyncTearDown(self)

    async def test_full_application_owner_reads_durable_profiles_keys_and_reuses_native_journal(
        self,
    ):
        from custom_components.vestahome.board_management import BoardManagement
        from custom_components.vestahome.board_save_transaction import CombinedBoardSave
        from custom_components.vestahome.board_settings_host import DATA_KEY, BoardSettingsHost
        from tests.test_board_settings import MemoryStore

        native, entries, devices = native_fixture.native_fixture()
        entries.entry.data = {
            "origin": "http://old.synthetic.invalid:7000",
            "api_key": "old-key",
            "board_id": "hardware-44444444-4444-4444-8444-444444444444",
        }
        entries.entry.options = {"special_bit": "Heart"}

        async def execute(call):
            return call()

        async def unload(_target):
            return True

        entries.async_unload = unload
        metadata = BoardSettingsHost(MemoryStore())
        metadata.management = BoardManagement(
            metadata, CombinedBoardSave(metadata.store, execute, native), native
        )
        await metadata.read()
        native.hass.data = {DATA_KEY: metadata}
        await self.exchange(self.wire(str(uuid4())))
        with patch.dict(
            "sys.modules", {"homeassistant.const": SimpleNamespace(CONF_API_KEY="api_key")}
        ):
            self.assertEqual(
                await self.library.board_configuration.apply(native.hass, "board-a", self.check),
                "applied",
            )
        self.assertEqual(entries.entry.data["api_key"], "synthetic-key")
        self.assertEqual(entries.entry.title, "Synthetic board")
        self.assertEqual(devices.writes, [])
        self.assertEqual(entries.reloads, ["board-a"])
        self.assertFalse(self.private.paused)
        self.assertFalse(self.participant.paused)

    async def test_cancelled_application_retains_and_drains_actual_work_before_reopening_participants(
        self,
    ):
        from custom_components.vestahome.board_settings_host import DATA_KEY

        entered, release = asyncio.Event(), asyncio.Event()
        owner = SimpleNamespace(closed=False, management=object())

        async def run(operation, admission):
            return await operation()

        owner.run_management = run

        async def blocked(
            _hass, _management, _target, _proposed, admission, *, metadata_only=False
        ):
            self.assertFalse(metadata_only)
            entered.set()
            await release.wait()
            admission()

        with patch("custom_components.vestahome.shared_board_application.apply_entry", blocked):
            task = asyncio.create_task(
                self.library.board_configuration.apply(
                    SimpleNamespace(data={DATA_KEY: owner}), "board-a", self.check
                )
            )
            try:
                async with asyncio.timeout(5):
                    await entered.wait()
                self.assertTrue(self.private.paused)
                with self.assertRaises(SharedSettingsError):
                    self.library.board_configuration.begin_backup()
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                drain = asyncio.create_task(self.library.board_configuration.stop())
                await asyncio.sleep(0)
                self.assertFalse(drain.done())
                release.set()
                async with asyncio.timeout(5):
                    await drain
            finally:
                release.set()
        self.assertFalse(self.private.paused)

    async def test_backup_reservation_rejects_application_before_admission_or_any_await(self):
        application = self.library.board_configuration
        application.begin_backup()
        with self.assertRaises(SharedSettingsError):
            application.begin_backup()

        def forbidden():
            raise AssertionError("Backup reservation must reject before application admission")

        with self.assertRaises(SharedSettingsError):
            await self.library.board_configuration.apply(SimpleNamespace(), "board-a", forbidden)
        self.assertFalse(application.busy)
        application.end_backup()

    def wire(self, operation, *, command="receive", revision="1", value="synthetic-key"):
        return dict(
            version=1,
            kind="board-credential-request",
            request=str(uuid4()),
            coordinator=self.before.context[0],
            history=self.before.context[1],
            collection=self.before.context[2],
            command=command,
            operation=operation,
            board=BOARD,
            credential_kind="local_api_key",
            revision=revision,
            value=value,
        )

    async def test_receive_rotation_original_lookup_and_removal_never_return_a_key(self):
        operation = str(uuid4())
        first = await self.exchange(self.wire(operation))
        self.assertNotIn("synthetic-key", json.dumps(first))
        self.assertEqual(first["receipt"]["revision"], "1")
        await self.exchange(self.wire(str(uuid4()), revision="4", value="rotated-key"))
        self.assertEqual((await self.exchange(self.wire(operation)))["receipt"], first["receipt"])
        original = await self.exchange(self.wire(operation, command="lookup", value=None))
        self.assertEqual(original["receipt"], first["receipt"])
        state = await self.execute(self.private.store.read)
        self.assertEqual(state.resolve("board-a", "local_api_key"), "rotated-key")
        self.assertIsNone(
            (await self.exchange(self.wire(str(uuid4()), command="lookup", value=None)))["receipt"]
        )
        await self.exchange(self.wire(str(uuid4()), revision="5", value=None))
        self.assertIsNone(
            (await self.execute(self.private.store.read)).resolve("board-a", "local_api_key")
        )

    async def test_revocation_before_claim_rolls_back_value_and_original(self):
        operation = str(uuid4())
        original = self.private.store.receive

        def revoked(*args):
            self.settings_current = False
            return original(*args)

        with (
            patch.object(self.private.store, "receive", revoked),
            self.assertRaises(SharedSettingsError),
        ):
            await self.exchange(self.wire(operation))
        self.settings_current = True
        self.assertIsNone(
            await self.execute(partial(self.private.store.lookup, operation, "client-a"))
        )
        self.assertIsNone(
            (await self.execute(self.private.store.read)).resolve("board-a", "local_api_key")
        )

    async def test_private_registry_replacement_and_missing_scope_block_delivery(self):
        original = self.sessions.admit

        def missing(principal, client, scope, board=None, **kwargs):
            if scope == "credential":
                raise GatewayAuthorizationError()
            return original(principal, client, scope, board, **kwargs)

        with (
            patch.object(self.sessions, "admit", missing),
            self.assertRaises(GatewayAuthorizationError),
        ):
            await self.exchange(self.wire(str(uuid4())))
        self.assertFalse((await self.execute(self.private.store.read)).document()["entries"])
        self.private.registry = None
        with self.assertRaises(SharedSettingsError):
            await self.exchange(self.wire(str(uuid4())))

    async def test_cancelled_write_stays_owned_and_stopped_until_actual_worker_drains(self):
        self.worker_release.clear()
        original = self.private.store.receive

        def blocked(*args):
            self.worker_entered.set()
            if not self.worker_release.wait(5):
                raise AssertionError("Synthetic worker release missing")
            return original(*args)

        with patch.object(self.private.store, "receive", blocked):
            pending = asyncio.create_task(self.exchange(self.wire(str(uuid4()))))
            try:
                async with asyncio.timeout(5):
                    while not self.worker_entered.is_set():
                        await asyncio.sleep(0.001)
                pending.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await pending
                self.assertFalse(self.private._pending.done())
                self.private.begin_close()
            finally:
                self.worker_release.set()
                await self.private.stop()
        self.assertFalse((await self.execute(self.private.store.read)).document()["entries"])

    async def test_decoder_refuses_pairing_tokens_duplicate_fields_and_unknown_shapes(self):
        valid = self.wire(str(uuid4()))
        self.assertIsNotNone(request(self.payload(valid)))
        for row in (
            valid | {"credential_kind": "pairing_token"},
            valid | {"version": True},
            valid | {"version": 1.0},
            valid | {"extra": 1},
            valid | {"value": "has space"},
            valid | {"value": "x" * 513},
            valid | {"revision": "01"},
            valid | {"board": "native-a"},
            valid | {"command": "read-key"},
            valid | {"command": "lookup"},
            valid | {"operation": "bad"},
        ):
            self.assertIsNone(request(self.payload(row)))
        for raw in (b"[]", b"[" * 10000, b" " * 8193, b'{"version":1,"version":1}'):
            self.assertIsNone(request(raw))
