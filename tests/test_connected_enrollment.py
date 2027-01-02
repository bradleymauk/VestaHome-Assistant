"""Fresh prerelease enrollment, real stores/workers and synthetic HA boundaries."""

import asyncio
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.computer_host import KEY, Computers
from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from tests import role_fixture
from tests.catalog_fixture import catalog_installation
from tests.library_header_fixture import seed_retired_library_header
from tests.storage_failure_evidence import storage_failure_evidence
from tests.test_connected_library import live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class ConnectedEnrollmentTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.repository = catalog_installation(self.directory / "vestahome" / "library.sqlite3")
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

    @storage_failure_evidence
    async def test_first_reviewed_enrollment_is_user_and_repeat_preserves_group_and_role(self):
        principal = SimpleNamespace(user_id="synthetic-user", token_id="synthetic-token")
        self.assertIs(self.computers.store, self.library.connected_library.authority.store)
        self.assertEqual(self.computers.snapshot["computers"], {})
        await self.computers.approved("desktop", principal)
        group = self.computers.snapshot["computers"]["desktop"]["group"]
        self.assertEqual(self.computers.snapshot["groups"][group], "User")
        self.assertTrue(self.computers.allows(principal.token_id, principal.user_id, "publishing"))
        self.assertTrue(self.computers.allows(principal.token_id, principal.user_id, "scheduling"))
        await self.worker(
            partial(
                role_fixture.set_role,
                self.computers.store,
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

    async def test_first_enrollment_captures_display_metadata_without_changing_role_or_existing_profile(
        self,
    ):
        principal = SimpleNamespace(user_id="synthetic-user", token_id="synthetic-token")
        profile = dict(name="Alex", accent="#F59E0B", preview="Realistic")
        await self.computers.approved(
            "desktop", principal, label="Test PC", customization=profile, app_version="1.2.3"
        )
        state = self.computers.snapshot
        group = state["computers"]["desktop"]["group"]
        self.assertEqual(state["groups"][group], "User")
        self.assertEqual(dict(state["customizations"][group]), profile)
        self.assertEqual(state["client_labels"]["desktop"], "Test PC")
        self.assertEqual(state["client_versions"]["desktop"], "1.2.3")
        await self.computers.approved(
            "desktop", principal, customization=profile | {"name": "Other"}
        )
        self.assertEqual(dict(self.computers.snapshot["customizations"][group]), profile)
        self.assertEqual(self.computers.snapshot["client_versions"]["desktop"], "1.2.3")

    async def test_enrollment_transaction_failure_retains_exact_policy_and_never_grants_token(self):
        principal = SimpleNamespace(user_id="synthetic-user", token_id="synthetic-token")
        before = self.computers.store.path.read_bytes()
        revision = self.computers.snapshot["revision"]
        with (
            self.assertLogs("custom_components.vestahome.computer_policy", level="ERROR") as logs,
            patch(
                "custom_components.vestahome.connected_role_store.write_role_rows",
                side_effect=OSError(5, "synthetic private path and token"),
            ),
        ):
            with self.assertRaisesRegex(LibraryError, "^computer_change_unconfirmed$"):
                await self.computers.approved("desktop", principal)
        self.assertEqual(self.computers.store.path.read_bytes(), before)
        self.assertEqual(self.computers.snapshot["revision"], revision)
        self.assertFalse(self.computers.allows(principal.token_id, principal.user_id))
        self.assertEqual(list(self.computers.store.path.parent.glob(".computers-*")), [])
        self.assertIn("stage=transaction code=5", logs.output[0])
        self.assertNotIn("synthetic private", str(logs.output))
        await self.computers.load()
        self.assertEqual(self.computers.snapshot["computers"], {})

    async def test_enrollment_lost_commit_ack_requires_readback_not_automatic_reapproval(self):
        principal = SimpleNamespace(user_id="synthetic-user", token_id="synthetic-token")
        from contextlib import contextmanager

        from custom_components.vestahome.connected_role_store import open_role_rows

        commits = []

        @contextmanager
        def committed_then_failed(*args, **kwargs):
            with open_role_rows(*args, **kwargs) as connection:
                yield connection
            if kwargs.get("write"):
                commits.append(1)
                raise OSError(5, "synthetic lost transaction acknowledgement")

        with (
            self.assertLogs("custom_components.vestahome.computer_policy", level="ERROR"),
            patch(
                "custom_components.vestahome.connected_role_store.open_role_rows",
                side_effect=committed_then_failed,
            ),
        ):
            with self.assertRaisesRegex(LibraryError, "^computer_change_unconfirmed$"):
                await self.computers.approved("desktop", principal)
        self.assertEqual(len(commits), 1)
        committed = self.computers.store.path.read_bytes()
        self.assertFalse(self.computers.allows(principal.token_id, principal.user_id))
        await self.computers.load()
        self.assertEqual(self.computers.store.path.read_bytes(), committed)
        self.assertIn("desktop", self.computers.snapshot["computers"])
        self.assertFalse(self.computers.allows(principal.token_id, principal.user_id))

    async def test_enrollment_authority_loss_before_commit_leaves_no_policy_change(self):
        principal = SimpleNamespace(user_id="synthetic-user", token_id="synthetic-token")
        before = self.computers.store.path.read_bytes()

        def revoke():
            raise LibraryError("connected_unauthorized")

        with self.assertRaisesRegex(LibraryError, "^computer_change_unconfirmed$"):
            await self.computers.approved("desktop", principal, check=revoke)
        self.assertEqual(self.computers.store.path.read_bytes(), before)
        self.assertFalse(self.computers.allows(principal.token_id, principal.user_id))
        self.assertEqual(list(self.computers.store.path.parent.glob(".computers-*")), [])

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
                role_fixture.set_approval,
                self.computers.store,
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
        from custom_components.vestahome.gateway_provisioning_store import DATABASE
        from custom_components.vestahome.gateway_runtime import RUNTIME_KEY, GatewayRuntime

        directory = self.repository.database._path.parent
        before = {
            name: (directory / name).read_bytes() for name in ("library.sqlite3", "roles.sqlite3")
        }
        runtime = self.hass.data[RUNTIME_KEY] = GatewayRuntime(self.hass)
        self.addAsyncCleanup(runtime.async_stop)
        settings = configuration(self.hass)
        self.assertTrue(await runtime.configure(settings))
        gateway = directory / "gateway"
        original = (gateway / DATABASE).read_bytes()
        self.assertTrue(await runtime.configure(settings))
        self.assertEqual((gateway / DATABASE).read_bytes(), original)
        self.assertFalse((directory / "adoption-receipts.sqlite3").exists())
        self.assertFalse((directory / "adoption-receipts.registered").exists())
        self.assertEqual({name: (directory / name).read_bytes() for name in before}, before)

    async def test_current_installation_refuses_retired_headers_without_loading_or_rewriting(self):
        for version in (4, 6):
            with self.subTest(version=version):
                path = self.directory / f"retired-{version}" / "library.sqlite3"
                await self.worker(
                    partial(
                        seed_retired_library_header, self.repository.database._path, path, version
                    )
                )
                before = await self.worker(path.read_bytes)
                selected = InstallationRepository(path)
                with (
                    patch.object(
                        selected, "_read_catalog", side_effect=AssertionError("loaded catalog")
                    ),
                    self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"),
                ):
                    await self.worker(selected.validate_startup)
                self.assertEqual(before, await self.worker(path.read_bytes))
                self.assertFalse(path.with_name("roles.sqlite3").exists())

    async def test_partial_role_initialization_is_preserved_and_never_restarted(self):
        path = self.directory / "partial" / "library.sqlite3"
        policy = ConnectedRoleStore(path.with_name("roles.sqlite3"))
        await self.worker(partial(policy.change, 0, lambda _value: None, live))
        before = policy.path.read_bytes()
        selected = InstallationRepository(path)
        with self.assertRaises(LibraryStorageError):
            await self.worker(selected.validate_startup)
        self.assertEqual(before, policy.path.read_bytes())
        self.assertFalse(path.exists())

    async def test_standard_backup_holds_copied_role_policy_and_restores_only_live_admission(self):
        from custom_components.vestahome import backup

        principal = SimpleNamespace(user_id="synthetic-user", token_id="synthetic-token")
        await self.computers.approved("desktop", principal)
        await backup.async_pre_backup(self.hass)
        held = await self.worker(self.computers.store.read)
        self.assertTrue(held["restore_pending"])
        self.assertFalse(self.computers.allows(principal.token_id, principal.user_id))
        await backup.async_post_backup(self.hass)
        self.assertFalse(self.computers.snapshot["restore_pending"])
        self.assertTrue(self.computers.allows(principal.token_id, principal.user_id))
