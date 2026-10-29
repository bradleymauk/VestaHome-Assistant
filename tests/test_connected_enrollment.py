"""Fresh prerelease enrollment, real stores/workers and synthetic HA boundaries."""

import asyncio
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from types import SimpleNamespace

from custom_components.vestahome.computer_host import KEY, Computers
from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from tests.test_connected_library import live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class ConnectedEnrollmentTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.repository = InstallationRepository(
            self.directory / "vestahome" / "library.sqlite3", connected_fresh=True
        )
        self.library = LibraryHost(self.repository, self.worker)
        self.addAsyncCleanup(self.library.async_stop, None)
        await self.library.async_start()
        await self.library.async_attach_existing_connected(live)
        self.hass = SimpleNamespace(
            data={"vestahome_library": self.library},
            is_stopping=False,
            config=SimpleNamespace(
                path=lambda *parts: str(self.directory.joinpath(*parts)),
                external_url="https://synthetic.invalid",
            ),
            async_add_executor_job=self.worker,
        )
        self.computers = self.hass.data[KEY] = Computers(self.hass, self.library)
        self.library.service.computers = self.computers
        await self.computers.load()

    async def worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def test_first_reviewed_enrollment_is_user_and_repeat_preserves_group_and_role(self):
        principal = SimpleNamespace(user_id="synthetic-user", token_id="synthetic-token")
        self.assertTrue(self.computers.role_bound)
        self.assertEqual(self.computers.snapshot["computers"], {})
        await self.computers.approved("desktop", principal)
        group = self.computers.snapshot["computers"]["desktop"]["group"]
        self.assertEqual(self.computers.snapshot["groups"][group], "User")
        self.assertTrue(self.computers.allows(principal.token_id, principal.user_id, "publishing"))
        self.assertTrue(self.computers.allows(principal.token_id, principal.user_id, "scheduling"))
        await self.worker(
            partial(
                self.computers.store.set_role,
                self.computers.snapshot["revision"],
                group,
                "Owner",
                before_commit=live,
            )
        )
        await self.computers.approved("desktop", principal)
        self.assertEqual(self.computers.snapshot["computers"]["desktop"]["group"], group)
        self.assertEqual(self.computers.snapshot["groups"][group], "Owner")
        self.assertEqual(
            set(self.computers.snapshot["computers"]["desktop"]),
            {"user", "token", "approved", "group"},
        )
        before = self.computers.store.path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "computer_change_unconfirmed"):
            await self.computers.approved(
                "desktop", SimpleNamespace(user_id="synthetic-user", token_id="other-token")
            )
        self.assertEqual(before, self.computers.store.path.read_bytes())

    async def test_dispatch_cache_is_immutable_and_revocation_is_immediate_without_reload(self):
        principal = SimpleNamespace(user_id="synthetic-user", token_id="synthetic-token")
        await self.computers.approved("desktop", principal)
        snapshot = self.computers.snapshot
        with self.assertRaises(TypeError):
            snapshot["computers"]["desktop"]["approved"] = False
        observed = []

        def before_commit():
            observed.append(self.computers.snapshot is None)

        await self.worker(
            partial(
                self.computers.store.set_approval,
                snapshot["revision"],
                "desktop",
                False,
                before_commit=before_commit,
            )
        )
        self.assertEqual(observed, [True])
        self.assertFalse(self.computers.allows(principal.token_id, principal.user_id))

    async def test_binding_read_returns_only_collection_on_the_approved_actor(self):
        principal = SimpleNamespace(user_id="synthetic-user", token_id="synthetic-token")
        await self.computers.approved("desktop", principal)
        actor = ServerActor("desktop", principal.user_id, principal.token_id)
        value = json.loads(
            await self.library.connected_library.request(
                actor, '{"version":2,"op":"binding"}', live
            )
        )
        self.assertEqual(value["version"], 2)
        self.assertEqual(set(value["result"]), {"collection"})
        self.assertTrue(value["result"]["collection"])

    async def test_normal_managed_gateway_can_bind_fresh_role_content_without_content_writes(self):
        from custom_components.vestahome.gateway_managed import configuration
        from custom_components.vestahome.gateway_runtime import RUNTIME_KEY, GatewayRuntime

        runtime = self.hass.data[RUNTIME_KEY] = GatewayRuntime(self.hass)
        self.addAsyncCleanup(runtime.async_stop)
        self.assertTrue(await runtime.configure(configuration(self.hass)))

    async def test_existing_standalone_store_is_never_upgraded_by_fresh_mode(self):
        path = self.directory / "standalone" / "library.sqlite3"
        original = InstallationRepository(path)
        await self.worker(original.validate_startup)
        before = path.read_bytes()
        selected = InstallationRepository(path, connected_fresh=True)
        await self.worker(selected.validate_startup)
        self.assertEqual(before, path.read_bytes())
        self.assertFalse(path.with_name("roles.json").exists())

    async def test_partial_role_initialization_is_preserved_and_never_restarted(self):
        path = self.directory / "partial" / "library.sqlite3"
        policy = ConnectedRoleStore(path.with_name("roles.json"))
        await self.worker(partial(policy.change, 0, lambda _value: None, live))
        before = policy.path.read_bytes()
        selected = InstallationRepository(path, connected_fresh=True)
        with self.assertRaises(LibraryStorageError):
            await self.worker(selected.validate_startup)
        self.assertEqual(before, policy.path.read_bytes())
        self.assertFalse(path.exists())

    async def test_standard_backup_holds_copied_role_policy_and_restores_only_live_admission(self):
        from custom_components.vestahome import backup

        principal = SimpleNamespace(user_id="synthetic-user", token_id="synthetic-token")
        await self.computers.approved("desktop", principal)
        await backup.async_pre_backup(self.hass)
        self.assertTrue(json.loads(self.computers.store.path.read_bytes())["restore_pending"])
        self.assertFalse(self.computers.allows(principal.token_id, principal.user_id))
        await backup.async_post_backup(self.hass)
        self.assertFalse(self.computers.snapshot["restore_pending"])
        self.assertTrue(self.computers.allows(principal.token_id, principal.user_id))
