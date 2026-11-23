"""Restore projections retain ordinary authorized order and bounded read lifetimes."""

import unittest
from unittest.mock import patch

from custom_components.vestahome import connected_library_delta as delta
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_records import LibraryRecords
from tests.test_connected_library import CANDLE, ConnectedLibraryFixture


class BoardRestorePositionTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_single_restore_retains_scalar_position_path(self):
        board = self.create()
        self.execute("alice", "delete", self.item_arguments(board))
        args = dict(identities=[board["id"]], generation=self.generation())
        with (
            patch.object(
                delta,
                "_board_positions",
                side_effect=AssertionError("Single row sorted collection"),
            ),
            patch.object(delta, "_position", wraps=delta._position) as scalar,
        ):
            outcome = self.execute_with_delta("alice", "restore_selected", args)
        self.assertEqual(scalar.call_count, 1)
        self.assertEqual(outcome["delta"]["entries"][0]["id"], board["id"])

    def test_batched_positions_equal_scalar_oracle_for_roles_aliases_and_ties(self):
        own = self.create("alice", "Own private", True)
        peer = self.create("bob", "Peer public")
        secret = self.create("bob", "Peer private", True)
        controller = self.authority.capture(self.actors["controller"])

        def tie(catalog):
            catalog.connection.execute(
                "UPDATE items SET rank=1000 WHERE id IN (?,?)", (own["id"], peer["id"])
            )
            catalog.records.changed = True

        self.repository._transaction(tie, access=controller, write=True, before_commit=lambda: None)
        original = self.request("admin", "get", identity=CANDLE)
        self.execute(
            "admin",
            "hide_original",
            dict(identity=CANDLE, revision=original["revision"], generation=self.generation()),
            confirmed=True,
        )
        for actor in ("alice", "bob", "owner", "admin", "controller"):
            access = self.authority.capture(self.actors[actor])
            targets = [peer["id"]]
            if actor in ("alice", "controller"):
                targets.append(own["id"])
            if actor in ("bob", "controller"):
                targets.append(secret["id"])

            def compare(catalog, access=access, targets=tuple(targets), actor=actor):
                actual = delta._board_positions(catalog, access, targets)
                expected = {
                    identity: delta._position(catalog, access, identity, False, False)
                    for identity in targets
                }
                self.assertEqual(actual, expected)
                if actor not in ("bob", "controller"):
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        delta._board_positions(catalog, access, [secret["id"]])

            self.repository._transaction(compare, access=access)
        value = self.roles.read()
        source = value["computers"]["bob"]["group"]
        target = value["computers"]["alice"]["group"]
        self.roles.change(
            value["revision"],
            lambda document: document["aliases"].update({source: target}),
            lambda: None,
        )
        access = self.authority.capture(self.actors["alice"])

        def linked(catalog):
            actual = delta._board_positions(catalog, access, [secret["id"]])
            self.assertEqual(
                actual[secret["id"]], delta._position(catalog, access, secret["id"], False, False)
            )

        self.repository._transaction(linked, access=access)

    def test_restore_uses_one_rank_query_and_matches_real_visible_pages(self):
        targets = [
            self.create(name=f"Restore {index}", private=bool(index % 2)) for index in range(5)
        ]
        self.create("bob", "Invisible private", True)
        self.create("bob", "Visible peer")
        self.execute(
            "alice",
            "delete_selected",
            dict(identities=[row["id"] for row in targets], generation=self.generation()),
        )
        args = dict(
            identities=[row["id"] for row in reversed(targets)], generation=self.generation()
        )
        with (
            patch.object(delta, "_position", side_effect=AssertionError("Scalar position used")),
            patch.object(delta, "_board_positions", wraps=delta._board_positions) as rank,
        ):
            outcome = self.execute_with_delta("alice", "restore_selected", args)
        self.assertEqual(rank.call_count, 1)
        visible, cursor = [], None
        while True:
            page = self.request("alice", "items", presentation=True, limit=3, cursor=cursor)
            visible.extend(row["id"] for row in page["entries"])
            cursor = page["next_cursor"]
            if cursor is None:
                break
        self.assertEqual([row["id"] for row in outcome["delta"]["entries"]], args["identities"])
        for row in outcome["delta"]["entries"]:
            self.assertEqual(row["position"], visible.index(row["id"]))

    def test_detail_reuse_has_separate_admission_and_projection_scopes(self):
        boards = [self.create(name=f"Detail {index}") for index in range(4)]
        ids = [row["id"] for row in boards]
        self.execute("alice", "delete_selected", dict(identities=ids, generation=self.generation()))
        item, category = LibraryRecords.item, LibraryRecords.category_state
        misses, categories, states, scopes = [], [], [], []

        def read(records, identity):
            if records._detail_read_cache is not None:
                misses.append(identity)
                states.append(records)
                if not any(scope is records._detail_read_cache for scope in scopes):
                    scopes.append(records._detail_read_cache)
            return item(records, identity)

        def read_category(records, identity):
            if records._detail_read_cache is not None:
                categories.append(identity)
            return category(records, identity)

        with (
            patch.object(LibraryRecords, "item", read),
            patch.object(LibraryRecords, "category_state", read_category),
        ):
            result = self.execute_with_delta(
                "alice", "restore_selected", dict(identities=ids, generation=self.generation())
            )
        # Prepare admission, Execute admission and post-mutation projection
        # decode independently. No decoded value crosses these phase boundaries.
        self.assertEqual(misses, ids * 3)
        self.assertEqual(len(scopes), 3)
        self.assertEqual([list(scope[0]) for scope in scopes], [ids] * 3)
        self.assertEqual(len(categories), 3)
        self.assertTrue(states)
        self.assertTrue(all(records._detail_read_cache is None for records in states))
        self.assertTrue(all(not row["trashed"] for row in result["delta"]["entries"]))

    def test_failed_projection_releases_read_scope_and_retains_committed_original(self):
        board = self.create()
        self.execute("alice", "delete", self.item_arguments(board))
        args = dict(identities=[board["id"]], generation=self.generation())
        prepared, generation = self.prepare("alice", "restore_selected", args)
        scopes = []

        def fail(repository, catalog, *arguments, **options):
            self.assertIsNotNone(catalog.records._detail_read_cache)
            scopes.append(catalog.records)
            raise LibraryStorageError("invalid_library_store")

        with patch.object(delta, "_entry", side_effect=fail):
            outcome = self.request(
                "alice",
                "execute",
                command="restore_selected",
                arguments=args,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
                delta=1,
            )
        self.assertNotIn("delta", outcome)
        self.assertEqual(outcome["affected"], 1)
        self.assertTrue(scopes)
        self.assertTrue(all(records._detail_read_cache is None for records in scopes))
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), outcome)
        self.assertFalse(self.request("alice", "get", identity=board["id"])["trashed"])

    def test_linked_original_selection_keeps_refresh_fallback(self):
        review = self.request("admin", "review_original", identity=CANDLE)
        saved = self.execute(
            "admin", "replace_original", dict(review=review, message=self.message), confirmed=True
        )
        replacement = self.request("admin", "get", identity=saved["references"][0][0])
        self.execute("admin", "delete", self.item_arguments(replacement), confirmed=True)
        args = dict(identities=[replacement["id"], CANDLE], generation=self.generation())
        with patch.object(
            delta, "_board_positions", side_effect=AssertionError("Linked selection ranked")
        ):
            outcome = self.execute_with_delta("admin", "restore_selected", args, confirmed=True)
        self.assertNotIn("delta", outcome)
        self.assertEqual(outcome["affected"], 2)

    def test_invalid_position_batches_fail_closed(self):
        access = self.authority.capture(self.actors["alice"])

        def check(catalog):
            for identities in ([], [CANDLE, CANDLE], [str(index) for index in range(65)]):
                with self.assertRaisesRegex(LibraryError, "invalid_recovery_selection"):
                    delta._board_positions(catalog, access, identities)

        self.repository._transaction(check, access=access)

    def test_authority_change_after_projection_rolls_back_restore(self):
        board = self.create(private=True)
        self.execute("alice", "delete", self.item_arguments(board))
        args = dict(identities=[board["id"]], generation=self.generation())
        prepared, generation = self.prepare("alice", "restore_selected", args)
        before = self.repository.database._path.read_bytes()
        entry = delta._entry

        def revoke(*arguments, **options):
            result = entry(*arguments, **options)
            value = self.roles.read()
            self.roles.set_approval(value["revision"], "alice", False, before_commit=lambda: None)
            return result

        with patch.object(delta, "_entry", side_effect=revoke):
            with self.assertRaises(LibraryError):
                self.request(
                    "alice",
                    "execute",
                    command="restore_selected",
                    arguments=args,
                    generation=generation,
                    token=prepared["token"],
                    confirmed=False,
                    delta=1,
                )
        self.assertEqual(self.repository.database._path.read_bytes(), before)
