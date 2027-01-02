"""Synthetic role authority, presentation and durable group policy; no HA/device."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from custom_components.vestahome.connected_role_store import ConnectedRoleStore, open_role_rows
from custom_components.vestahome.domain.connected_access import (
    ACTIONS,
    COLOR_FIELD,
    Principal,
    Resource,
    evaluate,
)
from custom_components.vestahome.gateway_approvals import ApprovalError
from tests import role_fixture

GROUP = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"


def live():
    """Synthetic trusted host fence; production callers check current authority."""


class RoleDecisionTests(unittest.TestCase):
    def test_privacy_is_presentation_and_never_grants_foreign_mutation(self):
        resource = Resource("LibraryItem", OTHER, private=True)
        for role in ("User", "Owner", "Admin"):
            principal = Principal(GROUP, role)
            for action in ACTIONS:
                self.assertEqual(evaluate(principal, action, resource), "Denied")
            job = replace(resource, kind="Schedule")
            self.assertEqual(evaluate(principal, "View", job), "Redacted")
            self.assertEqual(
                evaluate(principal, "CancelSchedule", job),
                "Allowed" if role == "Admin" else "Denied",
            )
        controller = Principal(None, controller=True)
        self.assertEqual(evaluate(controller, "View", resource), "Allowed")
        self.assertEqual(evaluate(controller, "Delete", resource), "Allowed")
        self.assertEqual(evaluate(controller, "SetPrivacy", resource), "Denied")
        self.assertEqual(evaluate(controller, "Publish", resource), "Denied")
        self.assertEqual(
            evaluate(controller, "View", replace(resource, kind="Schedule")), "Redacted"
        )

    def test_color_field_overrides_all_computer_roles_and_controller(self):
        resource = Resource("CatalogOriginal", catalog_asset=COLOR_FIELD)
        principals = [Principal(GROUP, role) for role in ("User", "Owner", "Admin")]
        principals.append(Principal(None, controller=True))
        for principal in principals:
            for action in ACTIONS:
                expected = "Allowed" if action in {"View", "Publish", "Schedule"} else "Denied"
                self.assertEqual(evaluate(principal, action, resource), expected)

    def test_display_changes_are_not_policy_inputs_and_unknown_authority_denies(self):
        resource = Resource("LibraryItem", GROUP)
        principal = Principal(GROUP, "User")
        self.assertEqual(evaluate(principal, "Delete", resource), "Allowed")
        self.assertNotIn(GROUP, repr(principal))
        for invalid in (
            None,
            {},
            Principal(None),
            Principal(GROUP, "Superuser"),
            Principal(GROUP, available=False),
            Principal(GROUP, controller=True),
            Principal(GROUP, available=1),
            Principal([], "Admin"),
        ):
            self.assertEqual(evaluate(invalid, "Publish", resource), "Denied")
        self.assertEqual(evaluate(principal, [], resource), "Denied")
        self.assertEqual(evaluate(principal, "View", Resource("Unknown")), "Denied")
        self.assertEqual(
            evaluate(principal, "View", Resource("LibraryItem", private=True)), "Denied"
        )

    def test_warned_overwrite_never_grants_ownership_or_privacy_change(self):
        peer = Resource("LibraryItem", OTHER)
        owner = Principal(GROUP, "Owner")
        self.assertEqual(evaluate(owner, "Overwrite", peer), "ConfirmationRequired")
        for action in ("Rename", "Recategorize", "Delete", "SetPrivacy", "Restore", "Purge"):
            self.assertEqual(evaluate(owner, action, peer), "Denied")
        for role in ("User", "Owner", "Admin"):
            principal = Principal(GROUP, role)
            self.assertEqual(evaluate(principal, "Publish", peer), "Allowed")
            self.assertEqual(evaluate(principal, "Schedule", peer), "Allowed")
            self.assertEqual(
                evaluate(principal, "ManageComputers", Resource("SharedSettings")), "Denied"
            )

    def test_archived_privacy_release_requires_creating_group_even_for_admin(self):
        archived = Resource("LibraryItem", GROUP, private=True, deleted=True)
        self.assertEqual(evaluate(Principal(GROUP), "SetPrivacy", archived), "Allowed")
        self.assertEqual(evaluate(Principal(OTHER, "Admin"), "SetPrivacy", archived), "Denied")
        self.assertEqual(
            evaluate(Principal(None, controller=True), "SetPrivacy", archived), "Denied"
        )


class ConnectedRoleStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "roles.sqlite3"
        self.store = ConnectedRoleStore(self.path)

    def enroll(self, client="desktop", user="user", token="token"):
        return role_fixture.enroll(
            self.store, self.store.read()["revision"], client, user, token, before_commit=live
        )

    def approve(self, client="desktop"):
        return role_fixture.set_approval(
            self.store, self.store.read()["revision"], client, True, before_commit=live
        )

    def test_fresh_enrollment_is_pending_user_with_no_execution_switches(self):
        self.assertFalse(self.store.read()["auto_approve"])
        self.assertFalse(self.path.exists())
        value = self.enroll()
        group = value["computers"]["desktop"]["group"]
        self.assertEqual(value["groups"], {group: "User"})
        self.assertEqual(set(value["computers"]["desktop"]), {"user", "token", "approved", "group"})
        with self.assertRaises(ApprovalError):
            self.store.resolve("desktop", "user", "token")
        self.approve()
        self.assertEqual(self.store.resolve("desktop", "user", "token"), Principal(group))

    def test_reopen_role_change_and_revocation_preserve_identity(self):
        value = self.enroll()
        group = value["computers"]["desktop"]["group"]
        value = self.approve()
        role_fixture.set_role(self.store, value["revision"], group, "Admin", before_commit=live)
        self.store = ConnectedRoleStore(self.path)
        self.assertEqual(self.store.resolve("desktop", "user", "token"), Principal(group, "Admin"))
        value = self.store.read()
        role_fixture.set_approval(
            self.store, value["revision"], "desktop", False, before_commit=live
        )
        with self.assertRaises(ApprovalError):
            self.store.resolve("desktop", "user", "token")
        self.assertEqual(self.store.read()["groups"][group], "Admin")

    def test_schedule_fence_survives_repair_but_not_rolled_back_revocation(self):
        self.enroll()
        value = self.approve()
        revision = value["revision"]
        desktop = value["computers"]["desktop"]

        def cancelled():
            raise ApprovalError()

        with self.assertRaises(ApprovalError):
            role_fixture.set_approval(
                self.store, revision, "desktop", False, before_commit=cancelled
            )
        self.assertEqual(ConnectedRoleStore(self.path).read(), value)
        self.store.change(revision, lambda data: data["computers"].pop("desktop"), live)
        self.store.change(
            revision + 1, lambda data: data["computers"].update(desktop=desktop), live
        )
        reopened = ConnectedRoleStore(self.path).read()
        self.assertEqual(reopened["schedule_revocations"], {"desktop": revision + 1})
        with self.assertRaises(ApprovalError):
            self.store.change_presentation(
                reopened["revision"], lambda data: data.pop("schedule_revocations"), live
            )
        self.assertEqual(ConnectedRoleStore(self.path).read(), reopened)

    def test_group_role_is_shared_by_members_without_per_computer_override(self):
        self.enroll()
        self.approve()
        self.enroll("laptop", "second_user", "second_token")
        self.approve("laptop")
        value = self.store.read()
        group = value["computers"]["desktop"]["group"]
        # A fixture establishes already-linked membership. The reviewed production
        # link/migration flow, record lineage and warnings remain a separate slice.
        self.store.change(
            value["revision"], lambda data: data["computers"]["laptop"].update(group=group), live
        )
        value = self.store.read()
        role_fixture.set_role(self.store, value["revision"], group, "Owner", before_commit=live)
        self.assertEqual(self.store.resolve("desktop", "user", "token").role, "Owner")
        self.assertEqual(self.store.resolve("laptop", "second_user", "second_token").role, "Owner")

    def test_competing_writers_claim_one_revision_and_only_the_winner_reaches_the_fence(self):
        revision = self.enroll()["revision"]
        start = Barrier(2)
        claims = []

        def approve(client):
            owner = ConnectedRoleStore(self.path)
            start.wait(timeout=5)
            try:
                role_fixture.set_approval(
                    owner, revision, "desktop", True, before_commit=lambda: claims.append(client)
                )
            except ApprovalError:
                return False
            return True

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(approve, ("first", "second")))
        self.assertEqual(sum(results), 1)
        self.assertEqual(len(claims), 1)
        reopened = ConnectedRoleStore(self.path).read()
        self.assertEqual(reopened["revision"], revision + 1)
        self.assertTrue(reopened["computers"]["desktop"]["approved"])

    def test_mutation_touches_only_changed_role_rows(self):
        self.enroll()
        self.enroll("laptop", "other_user", "other_token")
        statements = []

        @contextmanager
        def observe(*args, **kwargs):
            with open_role_rows(*args, **kwargs) as connection:
                if kwargs.get("write"):
                    connection.set_trace_callback(statements.append)
                yield connection

        with patch("custom_components.vestahome.connected_role_store.open_role_rows", observe):
            self.approve()
        writes = [sql for sql in statements if sql.startswith(("DELETE ", "INSERT ", "UPDATE "))]
        self.assertEqual(len(writes), 2)
        self.assertTrue(writes[0].startswith("INSERT INTO role_state "))
        self.assertTrue(writes[1].startswith("INSERT INTO role_computers "))
        self.assertIn("'desktop'", writes[1])
        self.assertNotIn("'laptop'", writes[1])

    def test_stale_review_spoofed_binding_restore_and_missing_file_fail_closed(self):
        self.enroll()
        value = self.approve()
        before = self.path.read_bytes()
        with self.assertRaises(ApprovalError):
            role_fixture.set_role(
                self.store, 0, value["computers"]["desktop"]["group"], "Admin", before_commit=live
            )
        self.assertEqual(self.path.read_bytes(), before)
        for user, token in (("wrong", "token"), ("user", "wrong")):
            with self.assertRaises(ApprovalError):
                self.store.resolve("desktop", user, token)
        self.store.change(value["revision"], lambda data: data.update(restore_pending=True), live)
        with self.assertRaises(ApprovalError):
            self.store.resolve("desktop", "user", "token")
        self.path.unlink()
        with self.assertRaises(ApprovalError):
            ConnectedRoleStore(self.path).read()

    def test_revoked_management_fence_and_invalid_policy_leave_original_unchanged(self):
        value = self.enroll()
        before = self.path.read_bytes()

        def revoked():
            raise ApprovalError()

        with self.assertRaises(ApprovalError):
            role_fixture.set_approval(
                self.store, value["revision"], "desktop", True, before_commit=revoked
            )
        for mutate in (
            lambda data: data["computers"]["desktop"].update(publishing=False),
            lambda data: data["groups"].update(
                {data["computers"]["desktop"]["group"]: "Superuser"}
            ),
        ):
            with self.assertRaises(ApprovalError):
                self.store.change(value["revision"], mutate, live)
        with self.assertRaises(ApprovalError):
            self.store.change(True, lambda data: None, live)
        with self.assertRaises(ApprovalError):
            self.store.change(value["revision"], lambda data: None)
        self.assertEqual(self.path.read_bytes(), before)

    def test_v1_or_damaged_registered_files_are_not_migrated_or_reset(self):
        before = b'{"version":1,"revision":1,"computers":{}}'
        self.path.write_bytes(before)
        self.store.marker.write_bytes(b"computers-v1\n")
        with self.assertRaises(ApprovalError):
            self.store.read()
        self.assertEqual(self.path.read_bytes(), before)
        self.path.with_suffix(".registered").write_bytes(b"computers-v2\n")
        self.path.write_text(json.dumps({"version": 2}))
        with self.assertRaises(ApprovalError):
            self.store.read()
