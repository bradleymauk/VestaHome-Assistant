"""Lossless identity management, live policy and coherent synthetic recovery."""

import asyncio
import json
import unittest
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import content_backup
from custom_components.vestahome.connected_computer_control import async_status
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_approvals import ApprovalError
from tests import test_connected_library_host as host_tests
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tools.review_computers import ReviewBrowser


class ConnectedIntegrationTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = host_tests.ConnectedLibraryHostTests.asyncSetUp
    worker = host_tests.ConnectedLibraryHostTests.worker
    send = host_tests.ConnectedLibraryHostTests.send

    async def test_linked_customizations_use_selected_primary_and_independent_accepted_updates(
        self,
    ):
        async def initialize(actor, name, accent, preview):
            return await self.send(
                actor,
                "customization_initialize",
                operation=str(uuid4()),
                profile=dict(name=name, accent=accent, preview=preview),
            )

        await initialize("alice", "Alex", "#F59E0B", "Realistic")
        await initialize("bob", "Jordan", "#3B82F6", "Simple")
        historical = await self.worker(
            partial(self.create, "alice", "Historical private board", True)
        )
        source = (await self.send("alice", "customization_get"))["group"]
        with self.assertRaises(LibraryError):
            await self.send(
                "controller", "computer_review", kind="link", source="alice", target="bob"
            )
        await self.manage("link", "alice", "bob", primary=source)
        current = await self.send("bob", "customization_get")
        self.assertEqual(
            current["profile"], dict(name="Alex", accent="#F59E0B", preview="Realistic")
        )
        operation = str(uuid4())
        receipt = await self.send(
            "bob", "customization_update", operation=operation, field="accent", value="#A855F7"
        )
        self.assertEqual(
            receipt, await self.send("bob", "customization_original", operation=operation)
        )
        self.assertEqual(
            receipt,
            await self.send(
                "bob", "customization_update", operation=operation, field="accent", value="#A855F7"
            ),
        )
        await self.send(
            "alice", "customization_update", operation=str(uuid4()), field="name", value="Sam"
        )
        await self.send(
            "bob", "customization_update", operation=str(uuid4()), field="preview", value="Simple"
        )
        await initialize("alice", "Stale", "#EF4444", "Realistic")
        for actor in ("alice", "bob"):
            self.assertEqual(
                (await self.send(actor, "customization_get"))["profile"],
                dict(name="Sam", accent="#A855F7", preview="Simple"),
            )
        with self.assertRaises(LibraryError):
            await self.send("alice", "customization_original", operation=operation)
        rows = (await self.send("controller", "computer_status"))["group_customizations"]
        self.assertEqual(rows[current["group"]], dict(name="Sam", accent="#A855F7"))
        rendered = await self.send("bob", "get", identity=historical["id"], presentation=True)
        self.assertEqual((rendered["author"], rendered["author_accent"]), ("Sam", "#A855F7"))
        for key in ("id", "revision", "captured_utc", "ownership", "message"):
            self.assertEqual(rendered[key], historical[key])
        profiles = (await self.send("bob", "customization_get"))["profiles"]
        self.assertEqual(profiles[source], profiles[current["group"]])
        reopened = await self.worker(lambda: ConnectedRoleStore(self.roles.path).read())
        self.assertEqual(reopened["customizations"][current["group"]]["preview"], "Simple")

    async def test_customization_requests_cannot_supply_authority_or_unvalidated_fields(self):
        for actor, op, values in (
            ("controller", "customization_get", {}),
            ("alice", "customization_get", {"group": str(uuid4())}),
            (
                "alice",
                "customization_initialize",
                {
                    "operation": str(uuid4()),
                    "profile": dict(name="Alex", accent="url(unsafe)", preview="Realistic"),
                },
            ),
            (
                "alice",
                "customization_update",
                {"operation": str(uuid4()), "field": "role", "value": "Admin"},
            ),
        ):
            with self.assertRaises(LibraryError):
                await self.send(actor, op, **values)

    async def test_presentation_commit_cannot_change_any_authority_field(self):
        before = await self.worker(self.roles.read)
        epoch = self.roles.execution_epoch

        def attempt():
            self.roles.change_presentation(
                before["revision"],
                lambda value: value["groups"].update(
                    {value["computers"]["alice"]["group"]: "Admin"}
                ),
                live,
            )

        with self.assertRaises(ApprovalError):
            await self.worker(attempt)
        self.assertEqual(before, await self.worker(self.roles.read))
        self.assertEqual(epoch, self.roles.execution_epoch)

    async def manage(self, kind, source, target, **values):
        review = await self.send(
            "controller", "computer_review", kind=kind, source=source, target=target, **values
        )
        operation = str(uuid4())
        result = await self.send(
            "controller", "computer_commit", operation=operation, review=review, confirmed=True
        )
        return review, operation, result

    async def test_controller_status_lists_roles_and_groups_without_security_or_content_data(self):
        await self.worker(partial(self.create, "alice", "Private name", True))
        await self.manage("link", "alice", "bob")
        value = await self.send("controller", "computer_status")
        self.assertEqual(set(value), {"revision", "auto_approve", "restore_pending", "computers"})
        self.assertFalse(value["auto_approve"])
        rows = {row["client"]: row for row in value["computers"]}
        self.assertEqual(rows["alice"]["group"], rows["bob"]["group"])
        self.assertEqual(rows["bob"]["role"], "User")
        for row in rows.values():
            self.assertEqual(set(row), {"client", "approved", "group", "role", "app_version"})
        for actor in ("alice", "owner", "admin"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.send(actor, "computer_status")

    async def test_version_report_is_bound_to_current_computer_and_survives_reopen(self):
        original_groups = (await self.worker(self.roles.read))["groups"]
        before = (await self.send("alice", "policy"))["policy_revision"]
        reply = await self.send("alice", "client_version", app_version="1.2.3")
        self.assertGreater(int(reply["policy_revision"]), int(before))
        repeated = await self.send("alice", "client_version", app_version="1.2.3")
        self.assertEqual(reply, repeated)
        rows = {
            row["client"]: row
            for row in (await self.send("controller", "computer_status"))["computers"]
        }
        self.assertEqual(rows["alice"]["app_version"], "1.2.3")
        self.assertIsNone(rows["bob"]["app_version"])
        reopened = ConnectedRoleStore(self.roles.path)
        self.assertEqual((await self.worker(reopened.read))["client_versions"], {"alice": "1.2.3"})
        labelled = await self.send(
            "alice", "client_version", app_version="1.2.3", label="Office PC"
        )
        self.assertGreater(int(labelled["policy_revision"]), int(reply["policy_revision"]))
        self.assertEqual(
            labelled,
            await self.send("alice", "client_version", app_version="1.2.3", label="Office PC"),
        )
        current = await self.worker(reopened.read)
        self.assertEqual(current["client_labels"], {"alice": "Office PC"})
        self.assertEqual(current["groups"], original_groups)
        rows = {
            row["client"]: row
            for row in (await self.send("controller", "computer_status"))["computers"]
        }
        self.assertEqual(rows["alice"]["label"], "Office PC")
        self.assertNotIn("label", rows["bob"])
        for actor, fields in (
            ("controller", {}),
            ("alice", {"client": "bob"}),
            ("alice", {"app_version": "<unsafe>"}),
            ("alice", {"label": " Office PC"}),
            ("alice", {"label": "\ud800"}),
        ):
            with self.assertRaises(LibraryError):
                await self.send(actor, "client_version", **({"app_version": "1.2.3"} | fields))

    async def test_controller_can_inspect_restore_hold_without_releasing_or_approving_it(self):
        def hold():
            value = self.roles.read()
            self.roles.change(value["revision"], lambda row: row.update(restore_pending=True), live)

        await self.worker(hold)
        before = self.roles.path.read_bytes()
        self.assertTrue((await self.send("controller", "computer_status"))["restore_pending"])
        self.assertEqual(before, self.roles.path.read_bytes())
        with self.assertRaises(LibraryError):
            await self.send("controller", "computer_status", role="Admin")

    def browser(self):
        hass = SimpleNamespace(data={"vestahome_library": self.library}, is_stopping=False)
        return hass, ReviewBrowser(hass)

    async def test_normal_computers_entry_uses_bound_browser_and_rejects_old_execution_changes(
        self,
    ):
        hass, browser = self.browser()
        message = dict(id=1, type="vestahome/computers", action="status")
        await async_status(hass, browser.connection, message, self.library, bind=browser.bind)
        self.assertEqual(browser.result["version"], 2)
        self.assertEqual(browser.result["result"], await self.send("controller", "computer_status"))
        self.assertEqual(browser.connection.subscriptions, {})
        before = self.roles.path.read_bytes()
        browser.result = None
        await async_status(
            hass,
            browser.connection,
            message | {"action": "edit", "publishing": True},
            self.library,
            bind=browser.bind,
        )
        self.assertIsNone(browser.result)
        self.assertEqual(browser.error, "computer_change_unconfirmed")
        self.assertEqual(before, self.roles.path.read_bytes())

    async def test_computer_status_denies_dedicated_tokens_and_retired_ha_library(self):
        for retired in (False, True):
            hass, browser = self.browser()
            if retired:
                hass.data["vestahome_library"] = object()
            else:
                browser.connection.user.refresh_tokens[
                    "synthetic-browser"
                ].token_type = "long_lived_access_token"
            await async_status(
                hass,
                browser.connection,
                dict(id=1, type="vestahome/computers", action="status"),
                self.library,
                bind=browser.bind,
            )
            self.assertIsNone(browser.result)
            self.assertEqual(browser.error, "computer_change_unconfirmed")

    async def test_connection_close_suppresses_computer_metadata_delivery_and_cleans_request_lease(
        self,
    ):
        hass, browser = self.browser()
        original = self.library.connected_library.request

        async def disconnect(*args):
            result = await original(*args)
            browser.connection.subscriptions["vestahome_connected_computer_status"]()
            return result

        with patch.object(self.library.connected_library, "request", disconnect):
            await async_status(
                hass,
                browser.connection,
                dict(id=1, type="vestahome/computers", action="status"),
                self.library,
                bind=browser.bind,
            )
        self.assertIsNone(browser.result)
        self.assertIsNone(browser.error)
        self.assertEqual(browser.connection.subscriptions, {})

    async def test_link_keeps_private_records_names_and_creators_with_one_common_role(self):
        first = await self.worker(partial(self.create, "alice", "Same name", True))
        second = await self.worker(partial(self.create, "bob", "Same name", True))
        first_id, second_id = first["id"], second["id"]
        before = self.repository.database._path.read_bytes()
        original = await self.send("alice", "get", identity=first_id)
        review, operation, result = await self.manage("link", "alice", "bob")
        self.assertTrue(review["shares_private_access"])
        self.assertEqual(review["role"], "User")
        self.assertEqual(self.repository.database._path.read_bytes(), before)
        policy = await self.send("alice", "policy")
        self.assertEqual(policy["group"], (await self.send("bob", "policy"))["group"])
        names = await self.send("alice", "find_name", name="Same name")
        self.assertEqual(set(names["ids"]), {first_id, second_id})
        self.assertEqual(await self.send("bob", "get", identity=first_id), original)
        self.assertEqual(
            await self.send("controller", "computer_original", operation=operation), result
        )
        # A fresh linked member may change privacy without changing creation identity.
        await self.worker(
            partial(
                self.execute,
                "bob",
                "set_privacy",
                dict(identity=first_id, revision="1", private=False),
            )
        )
        updated = await self.send("alice", "get", identity=first_id)
        self.assertEqual(updated["ownership"]["creator_computer"], "alice")

    async def test_role_changes_apply_to_all_aliases_and_old_context_is_stale(self):
        captured = await self.worker(partial(self.authority.capture, self.actors["alice"]))
        await self.manage("link", "alice", "admin")
        self.assertEqual((await self.send("admin", "policy"))["role"], "User")
        with self.assertRaises(LibraryError):
            await self.worker(captured.check)
        await self.manage("role", "alice", "alice", role="Owner")
        for actor in ("alice", "admin"):
            self.assertEqual((await self.send(actor, "policy"))["role"], "Owner")

    async def test_alias_chains_flatten_without_losing_archive_ownership_or_receipts(self):
        board = await self.worker(partial(self.create, "alice", "Original private", True))
        result = await self.worker(
            partial(
                self.execute,
                "alice",
                "overwrite",
                self.item_arguments(board) | {"message": self.message},
            )
        )
        archive = await self.send("alice", "get", identity=result["references"][1][0])
        await self.manage("link", "alice", "bob")
        await self.manage("link", "bob", "owner")
        value = await self.worker(self.roles.read)
        self.assertTrue(all(target not in value["aliases"] for target in value["aliases"].values()))
        same = await self.send("owner", "get", identity=archive["id"])
        self.assertEqual(same, archive)
        await self.worker(
            partial(
                self.execute,
                "owner",
                "set_privacy",
                self.item_arguments(archive) | {"private": False},
            )
        )
        self.assertFalse(
            (await self.send("alice", "get", identity=archive["id"]))["ownership"]["private"]
        )

    async def test_device_credential_write_rechecks_live_admin_role_before_commit(self):
        from custom_components.vestahome.board_provisioning_store import BoardProvisioningStore
        from custom_components.vestahome.connected_settings_policy import ConnectedCredentialGateway
        from custom_components.vestahome.domain.shared_settings import SharedSettingsError
        from custom_components.vestahome.gateway_commit_fence import CommitFence
        from tests.test_shared_settings import BOARD, Permit

        before, _host = await host_tests.ConnectedLibraryHostTests.seed_settings(self)
        private = BoardProvisioningStore(self.directory / "board-provisioning", before.context)
        await self.worker(partial(private.initialize, Permit()))
        await self.worker(
            partial(private.bind, BOARD, "native-a", frozenset({"native-a"}), Permit())
        )
        gate = ConnectedCredentialGateway(None, self.library.connected_library)
        user = await self.worker(partial(self.authority.capture, self.actors["alice"]))
        fence = CommitFence(live)
        try:
            with self.assertRaises(LibraryError):
                gate.protect_credential(user, fence)
            admin = await self.worker(partial(self.authority.capture, self.actors["admin"]))
            guarded = gate.protect_credential(admin, fence)
            await self.manage("role", "admin", "admin", role="User")
            with self.assertRaises(SharedSettingsError):
                await self.worker(
                    partial(
                        private.receive,
                        str(uuid4()),
                        "synthetic-admin",
                        BOARD,
                        "local_api_key",
                        "1",
                        "synthetic-key",
                        guarded,
                    )
                )
            self.assertEqual((await self.worker(private.read)).document()["entries"], [])
        finally:
            gate.release(fence)
            fence.retire()

    async def test_replacement_revokes_old_binding_without_replaying_or_rewriting_content(self):
        board = await self.worker(partial(self.create, "alice", "Retained", True))
        identity = board["id"]
        review, operation, result = await self.manage("replace", "alice", "bob")
        self.assertTrue(review["revokes_source"])
        with self.assertRaises(LibraryError):
            await self.send("alice", "policy")
        self.assertEqual(
            (await self.send("bob", "get", identity=identity))["ownership"]["creator_computer"],
            "alice",
        )
        # Lost management reply reconciles/repeats exactly once, by its real actor.
        repeated = await self.send(
            "controller", "computer_commit", operation=operation, review=review, confirmed=True
        )
        self.assertEqual(repeated, result)

    async def test_failed_revoked_replacement_keeps_policy_and_retires_the_worker(self):
        import errno
        from unittest.mock import patch

        from custom_components.vestahome.library_database import LibraryStorageError

        await self.manage("revoke", "alice", "alice")
        review = await self.send(
            "controller", "computer_review", kind="replace", source="alice", target="bob"
        )
        before = await self.worker(self.roles.path.read_bytes)
        with patch(
            "custom_components.vestahome.computer_policy.os.replace",
            side_effect=PermissionError(errno.EACCES, "PRIVATE"),
        ) as replace:
            with self.assertLogs(level="ERROR") as logs:
                with self.assertRaises(LibraryStorageError):
                    await self.send(
                        "controller",
                        "computer_commit",
                        operation=str(uuid4()),
                        review=review,
                        confirmed=True,
                    )
        self.assertEqual(replace.call_count, 1)
        self.assertEqual(before, await self.worker(self.roles.path.read_bytes))
        self.assertEqual(self.library.service.state, "failed")
        self.assertIn("stage=replace code=13", "".join(logs.output))
        self.assertNotIn("PRIVATE", "".join(logs.output))

    async def test_replacement_can_recover_records_of_an_already_revoked_lost_computer(self):
        board = await self.worker(partial(self.create, "alice", "Lost computer private", True))
        await self.manage("revoke", "alice", "alice")
        await self.manage("replace", "alice", "bob")
        updated = await self.send("bob", "get", identity=board["id"])
        self.assertEqual(updated["ownership"], board["ownership"])
        with self.assertRaises(LibraryError):
            await self.send("alice", "policy")

    async def test_stale_review_and_missing_confirmation_leave_authority_unchanged(self):
        review = await self.send(
            "controller", "computer_review", kind="link", source="alice", target="bob"
        )
        before = self.roles.path.read_bytes()
        with self.assertRaises(LibraryError):
            await self.send(
                "controller",
                "computer_commit",
                operation=str(uuid4()),
                review=review,
                confirmed=False,
            )
        self.assertEqual(before, self.roles.path.read_bytes())
        await self.manage("role", "admin", "admin", role="Owner")
        before = self.roles.path.read_bytes()
        with self.assertRaises(LibraryError):
            await self.send(
                "controller",
                "computer_commit",
                operation=str(uuid4()),
                review=review,
                confirmed=True,
            )
        self.assertEqual(before, self.roles.path.read_bytes())

    async def test_computer_even_admin_cannot_manage_roles_or_link(self):
        for actor in ("alice", "owner", "admin"):
            with self.assertRaises(LibraryError):
                await self.send(actor, "computer_review", kind="link", source="alice", target="bob")

    async def test_watch_wakes_on_commit_with_metadata_only_and_revocation_denies(self):
        revision = (await self.send("alice", "policy"))["policy_revision"]
        watch = asyncio.create_task(self.send("alice", "policy_watch", revision=revision))
        await self.manage("role", "alice", "alice", role="Owner")
        result = await asyncio.wait_for(watch, 3)
        self.assertEqual(set(result), {"policy_revision"})
        self.assertGreater(int(result["policy_revision"]), int(revision))
        await self.manage("revoke", "alice", "alice")
        with self.assertRaises(LibraryError):
            await self.send("alice", "policy_watch", revision=revision)

    async def test_coherent_restore_keeps_aliases_content_and_originals_but_no_approval(self):
        board = await self.worker(partial(self.create, "alice", "Private saved", True))
        await self.manage("link", "alice", "bob")
        before = await self.worker(self.roles.read)
        target, restored = self.directory / "bundle", self.directory / "restored"
        snapshot = await self.worker(partial(content_backup.backup, self.directory, target))
        self.assertIsNotNone(snapshot.roles)
        self.assertEqual(json.loads((target / content_backup.COMPLETE).read_bytes())["version"], 5)
        identity = await self.worker(partial(content_backup.restore_backup, target, restored))
        await self.worker(
            partial(content_backup.activate_restore, restored, identity, confirm=True)
        )
        roles = ConnectedRoleStore(restored / "roles.json")
        after = await self.worker(roles.read)
        self.assertEqual(after["aliases"], before["aliases"])
        self.assertEqual(after["operations"], before["operations"])
        self.assertTrue(after["restore_pending"])
        self.assertFalse(after["auto_approve"])
        self.assertTrue(all(not row["approved"] for row in after["computers"].values()))
        with self.assertRaises(ApprovalError):
            await self.worker(partial(roles.resolve, "bob", "user_bob", "token_bob"))
        # The current live installation's approval and source bytes were untouched.
        self.assertEqual(await self.worker(self.roles.read), before)
        self.assertIsNotNone(await self.send("bob", "get", identity=board["id"]))

    async def test_interrupted_restore_has_no_completion_and_missing_roles_fail_whole_bundle(self):
        target, restored = self.directory / "bundle", self.directory / "restored"
        await self.worker(partial(content_backup.backup, self.directory, target))

        def interrupted(_directory, name):
            if name == "roles.json":
                raise OSError()

        with (
            patch.object(content_backup, "_phase", interrupted),
            self.assertRaises(content_backup.BackupError),
        ):
            await self.worker(partial(content_backup.restore_backup, target, restored))
        self.assertFalse((restored / content_backup.COMPLETE).exists())
        self.assertTrue((restored / content_backup.PENDING).exists())
        (target / "roles.json").unlink()
        with self.assertRaises(content_backup.BackupError):
            await self.worker(partial(content_backup.validate_backup, target))

    async def test_restore_review_does_not_reapprove_computers(self):
        value = await self.worker(self.roles.read)
        await self.worker(
            partial(
                self.roles.change,
                value["revision"],
                lambda row: row.update(restore_pending=True),
                live,
            )
        )
        value = await self.worker(self.roles.read)
        with self.assertRaises(LibraryError):
            await self.send(
                "admin", "computer_restore_review", revision=str(value["revision"]), confirmed=True
            )
        result = await self.send(
            "controller", "computer_restore_review", revision=str(value["revision"]), confirmed=True
        )
        self.assertTrue(result["fresh_approval_required"])
        with self.assertRaises(LibraryError):
            await self.send("bob", "policy")
        await self.manage("approve", "bob", "bob")
        self.assertEqual((await self.send("bob", "policy"))["role"], "User")
