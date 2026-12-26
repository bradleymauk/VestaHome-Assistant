"""Role-bound Board lifecycle, compact deltas and durable receipts on schema 17."""

import unittest

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.connected_access import COLOR_FIELD
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_installation import InstallationRepository
from tests.test_connected_library import ConnectedLibraryFixture


class BoardBulkLifecycleTests(ConnectedLibraryFixture, unittest.TestCase):
    def create_repository(self, path, _text):
        self.path = path.parent / "content" / path.name
        return self.reopen()

    def reopen(self):
        owner = InstallationRepository(self.path)
        owner.validate_startup()
        return owner.repository

    def prepare_change(self, scope, command, arguments):
        return dict(command=command, arguments=arguments, generation=self.generation(), **scope)

    def commit(self, command, *, actor="alice", scope, **arguments):
        request = self.prepare_change(scope, command, arguments)
        approval = self.request(actor, "prepare", **request)
        original = approval["token"]
        result = self.request(
            actor,
            "execute",
            **request,
            token=original,
            confirmed=approval["confirmation_required"],
            **({"delta": 1} if command.endswith("_selected") else {}),
        )
        return result, original

    def board(self, scope, name):
        frame = (NoteMessage if scope else LogicalMessage).blank().to_data()
        result, _ = self.commit(
            "create", scope=scope, name=name, category_id=SAVED_CATEGORY_ID, message=frame
        )
        return result["references"][0][0]

    def detail(self, scope, identity):
        return self.request("alice", "get", **scope, identity=identity)

    def batch(self, scope, identities):
        return dict(
            identities=identities,
            generation=self.generation(),
            revisions=[self.detail(scope, identity)["revision"] for identity in identities],
        )

    def assert_original(self, scope, token, result):
        receipt = {key: value for key, value in result.items() if key != "delta"}
        before = self.path.read_bytes()
        self.assertEqual(self.request("controller", "reconcile", **scope, token=token), receipt)
        self.assertEqual(self.path.read_bytes(), before)

    def test_bulk_restore_preserves_identity_and_allocates_names_in_one_commit(self):
        for scope in ({}, {"product": "Note"}):
            with self.subTest(scope=scope):
                ids = []
                for _ in range(2):
                    identity = self.board(scope, "Same name")
                    ids.append(identity)
                    self.commit(
                        "delete", scope=scope, **self.item_arguments(self.detail(scope, identity))
                    )
                kept = self.board(scope, "Same name")
                frames = [self.detail(scope, identity)["message"] for identity in ids]
                args = self.batch(scope, ids)
                result, original = self.commit(
                    "restore_selected", actor="controller", scope=scope, **args
                )
                self.assertEqual(result["generation"], str(int(args["generation"]) + 1))
                self.assertEqual((result["affected"], result["references"]), (2, []))
                self.assertEqual({row["id"] for row in result["delta"]["entries"]}, set(ids))
                self.repository = self.reopen()
                self.assert_original(scope, original, result)
                self.assertEqual(self.detail(scope, kept)["name"], "Same name")
                for suffix, (identity, frame) in enumerate(zip(ids, frames, strict=True), start=1):
                    row = self.detail(scope, identity)
                    self.assertEqual(row["name"], f"Same name (restored {suffix})")
                    self.assertEqual(row["message"], frame)
                    self.assertFalse(row["trashed"])

    def test_invalid_batches_leave_database_and_valid_members_untouched(self):
        for scope in ({}, {"product": "Note"}):
            active = self.board(scope, "Active guard")
            deleted = self.board(scope, "Deleted guard")
            self.commit("delete", scope=scope, **self.item_arguments(self.detail(scope, deleted)))
            for command in ("delete_selected", "restore_selected", "purge_selected"):
                target, other = (
                    (active, deleted) if command == "delete_selected" else (deleted, active)
                )
                args = self.batch(scope, [target])
                mixed = self.batch(scope, [target, other])
                for rejected in (
                    args | {"identities": [], "revisions": []},
                    args | {"identities": [target] * 2, "revisions": args["revisions"] * 2},
                    args | {"identities": [target] * 65, "revisions": args["revisions"] * 65},
                    args | {"generation": str(int(args["generation"]) - 1)},
                    args | {"revisions": [str(int(args["revisions"][0]) + 1)]},
                    args
                    | {"identities": [target, COLOR_FIELD], "revisions": args["revisions"] * 2},
                    mixed,
                ):
                    with self.subTest(scope=scope, command=command, rejected=rejected):
                        request = self.prepare_change(scope, command, rejected)
                        before = self.path.read_bytes()
                        with self.assertRaises(LibraryError):
                            self.request("controller", "prepare", **request)
                        self.assertEqual(self.path.read_bytes(), before)
            self.assertTrue(self.detail(scope, deleted)["trashed"])
            self.assertFalse(self.detail(scope, active)["trashed"])

    def test_full_purge_batch_projects_exact_revisions_and_preserves_unselected_board(self):
        for scope in ({}, {"product": "Note"}):
            with self.subTest(scope=scope):
                ids = [self.board(scope, f"Purge part {index}") for index in range(65)]
                first, survivor = (self.detail(scope, identity) for identity in (ids[0], ids[-1]))
                delete = self.batch(scope, ids[:64])
                archived, archived_token = self.commit(
                    "delete_selected", actor="controller", scope=scope, **delete
                )
                self.assertEqual((archived["affected"], archived["references"]), (64, []))
                self.assertEqual(archived["generation"], str(int(delete["generation"]) + 1))
                self.assertEqual({row["id"] for row in archived["delta"]["entries"]}, set(ids[:64]))
                self.assertEqual(self.detail(scope, ids[-1]), survivor)
                deleted = self.detail(scope, ids[0])
                self.assertTrue(deleted["trashed"])
                self.assertEqual(deleted["revision"], str(int(first["revision"]) + 1))
                self.assertEqual(deleted["message"], first["message"])
                self.commit("delete_selected", scope=scope, **self.batch(scope, ids[64:]))
                args = self.batch(scope, ids[:64])
                result, original = self.confirm_purge(scope, args)
                self.assertEqual((result["affected"], result["references"]), (64, []))
                self.assertEqual(
                    result["delta"]["removed"],
                    [list(pair) for pair in zip(ids[:64], args["revisions"], strict=True)],
                )
                self.repository = self.reopen()
                self.assert_original(scope, archived_token, archived)
                self.assert_original(scope, original, result)
                options = scope or {"presentation": True, "users_only": True}
                remaining = self.request("alice", "items", **options, trashed=True, limit=64)
                self.assertIn(ids[-1], [row["id"] for row in remaining["entries"]])
                self.assertTrue(set(ids[:64]).isdisjoint(row["id"] for row in remaining["entries"]))

    def confirm_purge(self, scope, arguments):
        request = self.prepare_change(scope, "purge_selected", arguments)
        approval = self.request("controller", "prepare", **request)
        self.assertTrue(approval["confirmation_required"])
        original = approval["token"]
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
            self.request("controller", "execute", **request, token=original, confirmed=False)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIsNone(self.request("controller", "reconcile", **scope, token=original))
        result = self.request(
            "controller", "execute", **request, token=original, confirmed=True, delta=1
        )
        return result, original
