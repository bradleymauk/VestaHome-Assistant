"""Managed setup uses real temporary gateway originals and the production worker."""

import traceback
import unittest

from custom_components.vestahome.computer_host import KEY, Computers
from custom_components.vestahome.gateway_managed import configuration
from custom_components.vestahome.gateway_management_host import STATE_KEY
from tests import test_gateway_provisioning as fixture


class ManagedGatewayTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.ProvisioningTests.loop_factory
    make_store = fixture.ProvisioningTests.make_store
    make_host = fixture.ProvisioningTests.make_host
    capture = fixture.ProvisioningTests.capture
    commit = fixture.ProvisioningTests.commit
    bind = fixture.ProvisioningTests.bind
    asyncSetUp = fixture.ProvisioningTests.asyncSetUp
    asyncTearDown = fixture.ProvisioningTests.asyncTearDown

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
        self.assertIsNotNone(self.library.adoption_receipts)
        self.assertTrue(await self.runtime.configure(configuration(self.hass)))
        self.assertEqual(self.hass.data[STATE_KEY].host.coordinator.validated_identity, identity)

    async def test_restored_policy_prevents_automatic_setup_and_approval(self):
        computers = self.hass.data[KEY] = Computers(self.hass, self.library)
        await computers.load()
        self.hass.config.external_url = self.identity.origin
        await computers.change(
            0, lambda value: value.update(restore_pending=True, auto_approve=True)
        )
        self.assertFalse(await self.runtime.configure(configuration(self.hass)))
        self.assertNotIn(STATE_KEY, self.hass.data)
        self.assertFalse(self.directory.exists())
