"""Configured application owners over isolated prepared stores, never live HA."""

import asyncio
import json
import shutil
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_identity import ExpectedCheckpoint
from custom_components.vestahome.gateway_management_host import COMMAND, STATE_KEY, async_manage
from custom_components.vestahome.gateway_runtime import (
    RUNTIME_KEY,
    GatewayConfiguration,
    GatewayRuntime,
    async_setup_gateway,
)
from tests import test_adoption_host_control as adoption_control
from tests import test_gateway_client_host as fixture
from tests.test_adoption_negotiation import offer


class GatewayRuntimeTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.ClientTransportTests.loop_factory
    make_store = fixture.ClientTransportTests.make_store
    make_host = fixture.ClientTransportTests.make_host
    capture = fixture.ClientTransportTests.capture
    commit = fixture.ClientTransportTests.commit
    bind = fixture.ClientTransportTests.bind
    client_bind = fixture.ClientTransportTests.client_bind
    send = fixture.ClientTransportTests.send
    prepare_resume = fixture.ClientTransportTests.prepare_resume
    attach_library = fixture.ClientTransportTests.attach_library
    library_request = fixture.ClientTransportTests.library_request

    async def asyncSetUp(self):
        await fixture.ClientTransportTests.asyncSetUp(self)
        self.resume_frame = await self.prepare_resume()
        self.manager.close()
        self.reviewer.close()
        await self.host.async_stop()
        await self.coordinator.async_stop()
        self.config_root = self.root / "ha"
        self.gateway_directory = self.config_root / "vestahome" / "gateway"
        self.gateway_directory.mkdir(parents=True)
        shutil.copytree(self.identities.directory, self.gateway_directory / "identity")
        shutil.copytree(self.ledger.directory, self.gateway_directory / "ledger")
        self.hass.data.pop(STATE_KEY, None)
        self.hass.config = SimpleNamespace(
            path=lambda *parts: str(self.config_root.joinpath(*parts))
        )
        self.hass.async_add_executor_job = self.execute
        self.runtime = self.hass.data[RUNTIME_KEY] = GatewayRuntime(self.hass)
        self.settings = {
            "gateway": {
                "enabled": True,
                "origin": self.identity.origin,
                "checkpoint_directory": str(self.checkpoints.directory),
            }
        }

    async def asyncTearDown(self):
        self.release.set()
        self.worker_release.set()
        await self.runtime.async_stop()
        await fixture.ClientTransportTests.asyncTearDown(self)

    async def configure(self):
        self.assertTrue(await self.runtime.configure(self.settings))
        self.manager = self.hass.data[STATE_KEY]
        return self.manager

    async def manage(self, action, **extra):
        await async_manage(
            self.hass,
            self.browser,
            {"id": 1, "type": COMMAND, "action": action, **extra},
            bind=self.bind,
        )
        return self.responses[-1]

    async def activate(self):
        inspected = await self.manage("checkpoint-inspect")
        self.assertEqual(len(inspected), 2)
        reviewed = await self.manage("checkpoint-review", operation="activate")
        confirmation = reviewed[1]["checkpoint"]["confirmation"]
        result = await self.manage(
            "checkpoint-confirm", operation="activate", confirmation=confirmation
        )
        self.assertEqual(len(result), 2)

    async def test_absent_or_disabled_configuration_opens_no_gateway_store(self):
        with patch("custom_components.vestahome.gateway_runtime._existing") as opening:
            for config in (None, {}, {"gateway": {"enabled": False}}):
                self.assertTrue(await self.runtime.configure(config))
                self.assertEqual(self.runtime.status, "disabled")
                self.assertNotIn(STATE_KEY, self.hass.data)
            opening.assert_not_called()

    async def test_enabled_provider_is_suspended_until_explicit_browser_activation_and_resume(self):
        manager = await self.configure()
        self.assertEqual(self.runtime.status, "configured")
        self.assertIsNone(manager.host.coordinator._active)
        await self.activate()
        result = await self.send(self.resume_frame)
        self.assertEqual(json.loads(result[1])["kind"], "resume-result")
        await self.attach_library()
        self.assertEqual(
            json.loads((await self.send(self.library_request()))[1])["kind"], "categories"
        )
        self.assertTrue(manager.host.coordinator.validated_identity)

    async def test_configuration_is_exact_and_checkpoint_cannot_be_inside_ha_backup_tree(self):
        for value in (
            [],
            {"enabled": 1},
            {"enabled": False, "origin": "private"},
            {"enabled": True},
            {**self.settings["gateway"], "token": "private"},
            {**self.settings["gateway"], "origin": "http://synthetic.invalid/"},
            {**self.settings["gateway"], "checkpoint_directory": "relative"},
            {**self.settings["gateway"], "checkpoint_directory": str(self.config_root / "check")},
            {**self.settings["gateway"], "checkpoint_directory": str(self.root)},
        ):
            with self.subTest(value_type=type(value).__name__):
                with self.assertRaises(ApprovalError):
                    GatewayConfiguration.read({"gateway": value}, self.config_root)
        self.assertFalse(await self.runtime.configure([]))
        self.assertNotIn(STATE_KEY, self.hass.data)

    async def test_reload_retires_old_client_grants_then_requires_fresh_activation(self):
        first = await self.configure()
        await self.activate()
        await self.send(self.resume_frame)
        self.assertTrue(first.clients)
        self.assertTrue(await self.runtime.configure(self.settings))
        self.assertTrue(first.closed)
        self.assertFalse(first.clients)
        self.assertFalse(first.browsers)
        second = self.hass.data[STATE_KEY]
        self.assertIsNot(first, second)
        self.assertIsNone(second.host.coordinator._active)
        self.assertTrue(first.host.coordinator.closed)
        self.assertTrue(await self.runtime.configure({"gateway": {"enabled": False}}))
        self.assertTrue(second.closed)
        self.assertNotIn(STATE_KEY, self.hass.data)

    async def test_missing_stores_never_initialize_or_repair(self):
        targets = (
            self.gateway_directory / "identity" / "identity.sqlite3",
            self.gateway_directory / "ledger" / "ledger.sqlite3",
            self.checkpoints.path,
        )
        for target in targets:
            with self.subTest(store=target.name):
                original = target.read_bytes()
                target.unlink()
                try:
                    self.assertFalse(await self.runtime.configure(self.settings))
                    self.assertNotIn(STATE_KEY, self.hass.data)
                    self.assertFalse(target.exists())
                finally:
                    target.write_bytes(original)

    async def test_bad_reload_still_drains_and_closes_existing_provider(self):
        manager = await self.configure()
        self.assertFalse(await self.runtime.configure({"gateway": {"enabled": "yes"}}))
        self.assertTrue(manager.closed)
        self.assertTrue(manager.host.coordinator.closed)
        self.assertNotIn(STATE_KEY, self.hass.data)

    async def test_cancelled_open_cannot_publish_late_and_stop_retains_actual_drain(self):
        self.release.clear()
        self.entered.clear()
        opening = asyncio.create_task(self.runtime.configure(self.settings))
        async with asyncio.timeout(5):
            await self.entered.wait()
        opening.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await opening
        stopping = asyncio.create_task(self.runtime.async_stop())
        await asyncio.sleep(0)
        stopping.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await stopping
        self.assertFalse(self.runtime._stop.done())
        self.assertNotIn(STATE_KEY, self.hass.data)
        self.release.set()
        await self.runtime._stop
        self.assertNotIn(STATE_KEY, self.hass.data)
        self.assertEqual(self.runtime.status, "closed")

    async def test_setup_registers_one_stop_observer_and_reuses_owned_runtime(self):
        self.hass.data.pop(RUNTIME_KEY)
        callbacks = []
        self.hass.bus.async_listen_once = lambda event, callback: callbacks.append(callback)
        ha = types.ModuleType("homeassistant")
        constants = types.ModuleType("homeassistant.const")
        constants.EVENT_HOMEASSISTANT_STOP = "stop"
        with patch.dict(sys.modules, {"homeassistant": ha, "homeassistant.const": constants}):
            self.assertTrue(await async_setup_gateway(self.hass, self.settings))
            self.runtime = self.hass.data[RUNTIME_KEY]
            self.assertTrue(await async_setup_gateway(self.hass, self.settings))
        self.assertEqual(len(callbacks), 1)
        await callbacks[0](None)
        self.assertEqual(self.runtime.status, "closed")
        self.assertNotIn(STATE_KEY, self.hass.data)

    async def test_replacement_waits_for_old_guarded_worker_before_reopening_paths(self):
        manager = await self.configure()
        await self.activate()
        principal = await self.client_bind(
            self.hass, self.connection, manager.owner, lambda owner: owner is manager.owner
        )
        self.release.clear()
        self.entered.clear()
        reading = asyncio.create_task(manager.host.snapshot(principal))
        replacing = None
        try:
            async with asyncio.timeout(5):
                await self.entered.wait()
            replacing = asyncio.create_task(self.runtime.configure(self.settings))
            await asyncio.sleep(0)
            self.assertTrue(manager.closed)
            self.assertFalse(replacing.done())
            self.assertNotIn(STATE_KEY, self.hass.data)
            self.assertIs(self.runtime._provider.manager, manager)
        finally:
            self.release.set()
            principal.close()
        self.assertTrue(await replacing)
        with self.assertRaises(ApprovalError):
            await reading
        self.assertIsNot(self.hass.data[STATE_KEY], manager)
        self.assertTrue(manager.host.coordinator.closed)

    async def test_failed_partial_construction_releases_all_path_owners_for_retry(self):
        with patch(
            "custom_components.vestahome.gateway_runtime.GuardedLedgerHost",
            side_effect=ApprovalError(),
        ):
            self.assertFalse(await self.runtime.configure(self.settings))
            self.assertNotIn(STATE_KEY, self.hass.data)
        self.assertTrue(await self.runtime.configure(self.settings))

    async def test_future_and_foreign_stores_are_rejected_without_writes(self):
        targets = (
            self.gateway_directory / "identity" / "identity.sqlite3",
            self.gateway_directory / "ledger" / "ledger.sqlite3",
            self.checkpoints.path,
        )
        for target in targets:
            with self.subTest(store=target.name):
                before = target.read_bytes()
                future = bytearray(before)
                future[60:64] = (99).to_bytes(4, "big")
                target.write_bytes(future)
                try:
                    self.assertFalse(await self.runtime.configure(self.settings))
                    self.assertEqual(target.read_bytes(), future)
                    self.assertNotIn(STATE_KEY, self.hass.data)
                finally:
                    target.write_bytes(before)
        foreign = {"gateway": {**self.settings["gateway"], "origin": "https://other.invalid/"}}
        self.assertFalse(await self.runtime.configure(foreign))
        self.assertTrue(await self.runtime.configure(self.settings))

    async def test_pending_checkpoint_is_inspectable_but_never_recovered_on_setup(self):
        def prepare():
            record = self.checkpoints.load()
            expected = record.checkpoint
            proposed = ExpectedCheckpoint(
                expected.identity, expected.ledger_generation + 1, "a" * 64
            )
            self.checkpoints.save(record, record.prepare(expected, proposed))

        await self.execute(prepare)
        before = self.checkpoints.path.read_bytes()
        manager = await self.configure()
        self.assertIsNone(manager.host.coordinator._active)
        self.assertEqual(len(await self.manage("checkpoint-inspect")), 2)
        rejected = await self.manage("checkpoint-review", operation="activate")
        self.assertEqual(rejected[1], "unconfirmed")
        self.assertEqual(before, self.checkpoints.path.read_bytes())
        self.assertIsNotNone(manager.host.capture_record()[0].pending)

    async def test_configured_provider_reaches_explicit_adoption_control_and_negotiation(self):
        await self.configure()
        await self.activate()
        await self.send(self.resume_frame)
        library, store = await adoption_control.AdoptionControlTests.ready(self)
        self.assertEqual(json.loads((await self.send(offer()))[1])["status"], "unsupported")
        self.assertTrue(
            (await adoption_control.AdoptionControlTests.control(self, "enable"))[1]["enabled"]
        )
        self.assertEqual(json.loads((await self.send(offer()))[1])["status"], "supported")
        self.assertEqual(library.adoption_receipts.path, store.path)

    async def test_browser_or_client_message_cannot_supply_trusted_configuration(self):
        manager = await self.configure()
        self.assertEqual(
            (await self.manage("configure", origin="https://other.invalid/"))[1], "invalid_format"
        )
        self.assertIs(self.hass.data[STATE_KEY], manager)

    async def test_stop_timeout_keeps_one_retained_worker_and_no_late_provider(self):
        self.release.clear()
        self.entered.clear()
        opening = asyncio.create_task(self.runtime.configure(self.settings))
        try:
            async with asyncio.timeout(5):
                await self.entered.wait()
            with patch("custom_components.vestahome.gateway_runtime.STOP_SECONDS", 0.01):
                await self.runtime.async_stop()
                drain = self.runtime._stop
                await self.runtime.async_stop()
                self.assertIs(self.runtime._stop, drain)
                self.assertFalse(drain.done())
                self.assertNotIn(STATE_KEY, self.hass.data)
        finally:
            self.release.set()
        self.assertFalse(await opening)
        await self.runtime._stop
        self.assertEqual(self.runtime.status, "closed")
