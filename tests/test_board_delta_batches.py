"""Batched capture/ranking retain full boundary checks and scalar visibility."""

import unittest
from unittest.mock import patch

from custom_components.vestahome import connected_library_delta as delta
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_records import LibraryRecords
from tests.test_connected_library import CANDLE, ConnectedLibraryFixture


class BoardDeltaBatchTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_capture_uses_metadata_only_and_retains_requested_order(self):
        boards = [self.create(name=f"Capture {index}") for index in range(4)]
        identities = [row["id"] for row in reversed(boards)]
        access = self.authority.capture(self.actors["alice"])

        def check(catalog):
            with patch.object(LibraryRecords, "item", side_effect=AssertionError("Payload read")):
                deleted, rotations, reason = delta.capture_saved_board_deletes(catalog, identities)
                restored = delta.capture_board_restores(catalog, identities)
            self.assertIsNone(reason)
            self.assertEqual(rotations, [])
            self.assertEqual(deleted, restored)
            self.assertEqual([row[0] for row in deleted], identities)
            self.assertEqual([row[1] for row in deleted], [2] * 4)

        self.repository._transaction(check, access=access)
        self.execute(
            "alice", "delete_selected", dict(identities=identities, generation=self.generation())
        )

        def check_purge(catalog):
            queries = []
            catalog.connection.set_trace_callback(queries.append)
            try:
                with patch.object(
                    LibraryRecords, "item", side_effect=AssertionError("Payload read")
                ):
                    proof = delta.capture_board_purges(catalog, identities)
            finally:
                catalog.connection.set_trace_callback(None)
            self.assertEqual(sum("FROM rotation_sources WHERE" in sql for sql in queries), 1)
            self.assertEqual(
                proof, tuple(dict(identity=identity, revision=2) for identity in identities)
            )

        self.repository._transaction(check_purge, access=access)

    def test_batch_delete_ranks_once_and_single_delete_keeps_scalar_path(self):
        boards = [self.create(name=f"Rank {index}") for index in range(4)]
        args = dict(identities=[row["id"] for row in boards[:3]], generation=self.generation())
        with (
            patch.object(delta, "_position", side_effect=AssertionError("Scalar rank used")),
            patch.object(delta, "_board_positions", wraps=delta._board_positions) as rank,
        ):
            result = self.execute_with_delta("alice", "delete_selected", args)
        self.assertEqual(rank.call_count, 1)
        self.assertTrue(rank.call_args.kwargs["deleted"])
        self.assertEqual(len(result["delta"]["entries"]), 3)
        args = dict(identities=[boards[-1]["id"]], generation=self.generation())
        with (
            patch.object(
                delta, "_board_positions", side_effect=AssertionError("Collection sorted")
            ),
            patch.object(delta, "_position", wraps=delta._position) as scalar,
        ):
            self.execute_with_delta("alice", "delete_selected", args)
        self.assertEqual(scalar.call_count, 1)

    def test_deleted_positions_match_scalar_pages_for_roles_aliases_and_ties(self):
        own = {}
        for actor in ("alice", "bob", "owner", "admin"):
            own[actor] = self.create(actor, f"Private {actor}", True)
            self.execute(actor, "delete", self.item_arguments(own[actor]))
        public = {}
        for actor in ("alice", "bob"):
            public[actor] = self.create(actor, f"Public {actor}")
            self.execute(actor, "delete", self.item_arguments(public[actor]))
        original = self.request("admin", "get", identity=CANDLE)
        self.execute(
            "admin",
            "hide_original",
            dict(identity=CANDLE, revision=original["revision"], generation=self.generation()),
            confirmed=True,
        )
        controller = self.authority.capture(self.actors["controller"])

        def tie(catalog):
            catalog.connection.execute(
                "UPDATE main.items SET rank=1000 WHERE device_type='Flagship'"
            )
            catalog.connection.execute(
                "UPDATE catalog_overlays SET rank=1000 WHERE id=?", (CANDLE,)
            )
            catalog.records.changed = True

        self.repository._transaction(tie, access=controller, write=True, before_commit=lambda: None)
        for actor in ("alice", "bob", "owner", "admin", "controller"):
            access = self.authority.capture(self.actors[actor])
            targets = (
                [row["id"] for row in own.values()] if actor == "controller" else [own[actor]["id"]]
            )
            page = self.request(actor, "items", presentation=True, trashed=True, limit=64)
            visible = [row["id"] for row in page["entries"]]
            if actor == "admin":
                self.assertIn(public["bob"]["id"], visible)
            elif actor == "alice":
                self.assertNotIn(public["bob"]["id"], visible)

            def compare(catalog, access=access, targets=targets, visible=visible):
                positions = delta._board_positions(catalog, access, targets, deleted=True)
                for identity in targets:
                    self.assertEqual(
                        positions[identity], delta._position(catalog, access, identity, False, True)
                    )
                    self.assertEqual(positions[identity], visible.index(identity))
                if access.principal.controller is False:
                    denied = own["bob" if targets[0] != own["bob"]["id"] else "alice"]["id"]
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        delta._board_positions(catalog, access, [denied], deleted=True)

            self.repository._transaction(compare, access=access)
        document = self.roles.read()
        source = document["computers"]["bob"]["group"]
        target = document["computers"]["alice"]["group"]
        self.roles.change(
            document["revision"],
            lambda value: value["aliases"].update({source: target}),
            lambda: None,
        )
        access = self.authority.capture(self.actors["alice"])
        self.repository._transaction(
            lambda catalog: self.assertEqual(
                delta._board_positions(catalog, access, [own["bob"]["id"]], deleted=True)[
                    own["bob"]["id"]
                ],
                delta._position(catalog, access, own["bob"]["id"], False, True),
            ),
            access=access,
        )

    def test_bad_capture_metadata_rolls_back_and_never_advances_receipts(self):
        board = self.create()
        access = self.authority.capture(self.actors["controller"])
        for sql, value in (
            ("UPDATE items SET captured_utc=? WHERE id=?", "bad time"),
            ("UPDATE items SET name_key=? WHERE id=?", b"wrong"),
            ("UPDATE categories SET name_key=? WHERE id=?", b"wrong"),
        ):

            def corrupt(catalog, sql=sql, value=value):
                identity = board["category_id"] if "categories" in sql else board["id"]
                catalog.connection.execute(sql, (value, identity))
                delta._capture_board_metadata(catalog, [board["id"]])

            with self.assertRaises(LibraryStorageError):
                self.repository._transaction(
                    corrupt, access=access, write=True, before_commit=lambda: None
                )
        self.assertEqual(self.request("alice", "get", identity=board["id"]), board)

    def test_payload_corruption_after_capture_is_refused_by_fresh_mutation_read(self):
        for command in ("delete_selected", "restore_selected"):
            board = self.create(name=command)
            if command == "restore_selected":
                self.execute("alice", "delete", self.item_arguments(board))
            before = self.request("alice", "get", identity=board["id"])
            capture = delta._capture_board_metadata

            def corrupt(catalog, identities, capture=capture, board=board):
                result = capture(catalog, identities)
                catalog.connection.execute(
                    "UPDATE items SET payload=? WHERE id=?", ("bad json", board["id"])
                )
                return result

            with (
                patch.object(delta, "_capture_board_metadata", corrupt),
                self.assertRaises(LibraryStorageError),
            ):
                self.execute_with_delta(
                    "alice", command, dict(identities=[board["id"]], generation=self.generation())
                )
            self.assertEqual(self.request("alice", "get", identity=board["id"]), before)

    def test_failed_deleted_ranking_keeps_committed_receipt_and_refresh_fallback(self):
        boards = [self.create(name=f"Fallback {index}") for index in range(2)]
        args = dict(identities=[row["id"] for row in boards], generation=self.generation())
        prepared, generation = self.prepare("alice", "delete_selected", args)
        with patch.object(
            delta, "_board_positions", side_effect=LibraryError("connected_unauthorized")
        ):
            result = self.request(
                "alice",
                "execute",
                command="delete_selected",
                arguments=args,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
                delta=1,
            )
        self.assertNotIn("delta", result)
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), result)
        for row in boards:
            self.assertTrue(self.request("alice", "get", identity=row["id"])["trashed"])
