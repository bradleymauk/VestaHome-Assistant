"""Managed setup uses real temporary gateway originals and the production worker."""

import traceback
import unittest
from functools import partial
from types import SimpleNamespace

from custom_components.vestahome.computer_host import KEY, Computers
from custom_components.vestahome.gateway_managed import configuration
from custom_components.vestahome.gateway_management_host import STATE_KEY
from custom_components.vestahome.gateway_runtime import RUNTIME_KEY, GatewayRuntime
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from tests import test_gateway_provisioning as fixture
from tests.library_header_fixture import seed_retired_library_header


class ManagedOriginTests(unittest.TestCase):
    def test_internal_origin_wins_and_detected_api_address_does_not_downgrade_ssl(self):
        config = SimpleNamespace(
            internal_url="http://ha.local:8123", external_url="https://remote.invalid", api=None
        )
        hass = SimpleNamespace(config=config)
        self.assertEqual(configuration(hass)["gateway"]["origin"], config.internal_url)
        config.internal_url = config.external_url = None
        self.assertIsNone(configuration(hass))
        config.api = SimpleNamespace(local_ip="192.168.1.20", port=8123, use_ssl=False)
        self.assertEqual(configuration(hass)["gateway"]["origin"], "http://192.168.1.20:8123")
        config.api.use_ssl = True
        self.assertIsNone(configuration(hass))


class ManagedGatewayTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.ProvisioningTests.loop_factory
    make_store = fixture.ProvisioningTests.make_store
    make_host = fixture.ProvisioningTests.make_host
    capture = fixture.ProvisioningTests.capture
    commit = fixture.ProvisioningTests.commit
    bind = fixture.ProvisioningTests.bind
    files = fixture.ProvisioningTests.files
    asyncTearDown = fixture.ProvisioningTests.asyncTearDown

    async def asyncSetUp(self):
        await fixture.ProvisioningTests.asyncSetUp(self)
        await self.library.async_stop(None)
        self.config_root = self.root / "managed-current-ha"
        self.config_root.mkdir()
        self.directory = self.config_root / "vestahome" / "gateway"
        self.library = LibraryHost(
            InstallationRepository(self.directory.parent / "library.sqlite3"), self.execute
        )
        self.hass.data[DATA_KEY] = self.library
        await self.library.async_start()
        await self.library.async_attach_existing_connected(lambda: None)

    async def test_managed_gateway_keeps_retired_library_unchanged_and_unavailable(self):
        await self.library.async_stop(None)
        path = self.root / "existing-user" / "library.sqlite3"
        await self.execute(
            partial(
                seed_retired_library_header,
                self.library.service._repository.database._path,
                path,
                4,
            )
        )
        self.library = LibraryHost(InstallationRepository(path), self.execute)
        self.hass.data[DATA_KEY] = self.library
        await self.library.async_start()
        before = await self.execute(path.read_bytes)
        computers = self.hass.data[KEY] = Computers(self.hass, self.library)
        with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
            await computers.load()
        self.hass.config.internal_url = "http://ha.local:8123/"
        self.assertFalse(await self.runtime.configure(configuration(self.hass)))
        self.assertEqual(self.library.service.state, "failed")
        self.assertEqual(await self.execute(path.read_bytes), before)
        self.assertFalse(self.directory.exists())

    async def test_fresh_http_managed_setup_reopens_the_same_identity(self):
        computers = self.hass.data[KEY] = Computers(self.hass, self.library)
        await computers.load()
        self.hass.config.internal_url = "http://ha.local:8123/"
        self.assertTrue(await self.runtime.configure(configuration(self.hass)))
        first = self.hass.data[STATE_KEY].host.coordinator.validated_identity
        self.assertEqual(first.origin, self.hass.config.internal_url)
        await self.runtime.async_stop()
        self.runtime = self.hass.data[RUNTIME_KEY] = GatewayRuntime(self.hass)
        self.assertTrue(await self.runtime.configure(configuration(self.hass)))
        self.assertEqual(self.hass.data[STATE_KEY].host.coordinator.validated_identity, first)

    async def test_normal_setup_manages_checkpoint_and_preserves_identity_on_restart(self):
        computers = self.hass.data[KEY] = Computers(self.hass, self.library)
        await computers.load()
        self.hass.config.external_url = self.identity.origin
        evidence = []

        async def traced(call):
            def observed():
                try:
                    return call()
                except Exception:
                    evidence.append(traceback.format_exc())
                    raise

            return await self.execute(observed)

        self.library.service._executor = traced
        self.hass.async_add_executor_job = traced
        self.assertTrue(await self.runtime.configure(configuration(self.hass)), "\n".join(evidence))
        manager = self.hass.data[STATE_KEY]
        identity = manager.host.coordinator.validated_identity
        self.assertTrue(self.runtime.configuration.managed)
        self.assertEqual(
            self.runtime.configuration.checkpoint_directory,
            self.directory.parent / "gateway-checkpoint",
        )
        self.assertEqual(
            (await self.execute(lambda: fixture.provisioning_record(self.directory)))[1:],
            ("VestaHomeAssistant", 1),
        )
        self.assertTrue(await self.runtime.configure(configuration(self.hass)))
        self.assertEqual(self.hass.data[STATE_KEY].host.coordinator.validated_identity, identity)

    async def test_restored_policy_prevents_automatic_setup_and_approval(self):
        computers = self.hass.data[KEY] = Computers(self.hass, self.library)
        await computers.load()
        self.hass.config.external_url = self.identity.origin
        await computers.change(
            computers.snapshot["revision"],
            lambda value: value.update(restore_pending=True),
        )
        self.assertFalse(await self.runtime.configure(configuration(self.hass)))
        self.assertNotIn(STATE_KEY, self.hass.data)
        self.assertFalse(self.directory.exists())

    async def test_managed_restart_reuses_sqlite_with_no_content_writes(self):
        computers = self.hass.data[KEY] = Computers(self.hass, self.library)
        await computers.load()
        self.hass.config.external_url = self.identity.origin
        self.assertTrue(await self.runtime.configure(configuration(self.hass)))
        await self.runtime.async_stop()

        before = await self.execute(self.files)
        self.runtime = self.hass.data[RUNTIME_KEY] = GatewayRuntime(self.hass)
        self.assertTrue(await self.runtime.configure(configuration(self.hass)))
        self.assertIn(STATE_KEY, self.hass.data)
        self.assertEqual(self.library.service.state, "ready")
        self.assertEqual(await self.execute(self.files), before)
