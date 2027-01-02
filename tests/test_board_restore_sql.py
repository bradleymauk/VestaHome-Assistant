"""Board restore namespace work, authorization and originals on disposable SQL."""

import unittest
from unittest.mock import patch

from custom_components.vestahome.connected_library_commands import ConnectedCommands
from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_names import comparison_key, recovery_name
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_records import LibraryRecords, _name_probe_keys
from tests import role_fixture
from tests.test_connected_library import ConnectedLibraryFixture


class BoardRestoreSqlTests(ConnectedLibraryFixture, unittest.TestCase):
    def deleted(self, name, private=False):
        board = self.create(name=name, private=private)
        self.execute("alice", "delete", self.item_arguments(board))
        return board

    def reservation(self, boards):
        arguments = dict(identities=[board["id"] for board in boards], generation=self.generation())
        prepared, generation = self.prepare("alice", "restore_selected", arguments)
        return dict(
            command="restore_selected",
            arguments=arguments,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )

    def test_free_names_skip_counts_keep_owner_privacy_and_exact_delta_original(self):
        boards = [self.deleted(f"Available {index}", bool(index % 2)) for index in range(4)]
        # A peer's namespace cannot force a suffix on this owner's restore.
        self.create("bob", name=boards[0]["name"])
        envelope = self.reservation(boards)
        with patch.object(
            ConnectedRecords, "namespace_count", side_effect=AssertionError("Count used")
        ):
            outcome = self.request("alice", "execute", **envelope, delta=1)
        self.assertEqual(outcome["affected"], len(boards))
        self.assertEqual(
            [row["id"] for row in outcome["delta"]["entries"]], envelope["arguments"]["identities"]
        )
        for board in boards:
            current = self.request("alice", "get", identity=board["id"])
            for field in ("name", "ownership", "message", "category_id"):
                self.assertEqual(current[field], board[field])
            self.assertFalse(current["trashed"])
        original = self.request("alice", "reconcile", token=envelope["token"])
        self.assertEqual(original, {key: value for key, value in outcome.items() if key != "delta"})
        self.assertEqual(self.request("alice", "execute", **envelope), original)

    def test_colliding_batch_uses_fresh_namespace_and_distinct_suffixes(self):
        boards = [self.deleted("Shared name", True) for _ in range(2)]
        self.create(name="Shared name")
        envelope = self.reservation(boards)
        with patch.object(
            LibraryRecords, "write_item", side_effect=AssertionError("Frame rewrite")
        ):
            outcome = self.request("alice", "execute", **envelope, delta=1)
        for suffix, board in enumerate(boards, 1):
            current = self.request("alice", "get", identity=board["id"])
            self.assertEqual(current["name"], f"Shared name (restored {suffix})")
            self.assertEqual(outcome["delta"]["entries"][suffix - 1]["name"], current["name"])
            for field in ("ownership", "message", "tags", "last_saver"):
                self.assertEqual(current.get(field), board.get(field))
        self.repository.validate_startup()

    def test_both_products_probe_only_their_own_restore_names(self):
        for product, other in (("Flagship", "Note"), ("Note", "Flagship")):
            scope = {"product": "Note"} if product == "Note" else {}
            name = f"{product} collision"
            board = self.create_product_board("alice", name, product)

            def change(command, arguments, scope=scope):
                fields = dict(
                    command=command, arguments=arguments, generation=self.generation(), **scope
                )
                token = self.request("alice", "prepare", **fields)["token"]
                return self.request(
                    "alice", "execute", **fields, token=token, confirmed=True, delta=1
                )

            change("delete", self.item_arguments(board))
            self.create_product_board("alice", name, product)
            self.create_product_board("alice", f"{name} (restored 1)", product)
            expected = f"{name} (restored 2)"
            peer = self.create_product_board("alice", expected, other)
            with patch.object(
                ConnectedRecords,
                "existing_name_keys",
                autospec=True,
                side_effect=ConnectedRecords.existing_name_keys,
            ) as probes:
                receipt = change(
                    "restore_selected", dict(identities=[board["id"]], generation=self.generation())
                )
            self.assertEqual([call.args[2] for call in probes.call_args_list], [product])
            self.assertEqual(receipt["delta"]["entries"][0]["name"], expected)
            current = self.request("alice", "get", identity=board["id"], **scope)
            self.assertEqual(current["name"], expected)
            with self.assertRaisesRegex(LibraryError, "item_missing"):
                self.request("alice", "get", identity=peer["id"], **scope)

    def test_late_collision_failure_rolls_back_free_name_then_recovers_same_original(self):
        boards = [self.deleted("Free first"), self.deleted("Collision later")]
        self.create(name="Collision later")
        envelope = self.reservation(boards)
        with patch.object(
            ConnectedRecords, "namespace_count", side_effect=LibraryError("synthetic_failure")
        ):
            with self.assertRaises(LibraryError):
                self.request("alice", "execute", **envelope)
        self.assertIsNone(self.request("alice", "reconcile", token=envelope["token"]))
        for board in boards:
            self.assertTrue(self.request("alice", "get", identity=board["id"])["trashed"])
        outcome = self.request("alice", "execute", **envelope)
        self.assertEqual(outcome["affected"], 2)
        self.assertEqual(self.request("alice", "reconcile", token=envelope["token"]), outcome)

    def test_lost_restore_reply_reopens_and_recovers_original_without_second_write(self):
        board = self.deleted("Lost reply", True)
        envelope = self.reservation([board])
        with patch.object(
            self.repository, "_after_commit", side_effect=OSError("synthetic lost reply")
        ):
            with self.assertRaises(LibraryStorageError):
                self.request("alice", "execute", **envelope)
        self.repository = ConnectedLibraryRepository(self.repository.database._path, self.text)
        self.repository.validate_startup()
        original = self.request("alice", "reconcile", token=envelope["token"])
        before = self.repository.database._path.read_bytes()
        self.assertEqual(self.request("alice", "execute", **envelope), original)
        self.assertEqual(self.repository.database._path.read_bytes(), before)
        self.assertFalse(self.request("alice", "get", identity=board["id"])["trashed"])

    def test_revoked_approval_after_prepare_cannot_restore(self):
        board = self.deleted("Revoked original", True)
        envelope = self.reservation([board])
        value = self.roles.read()
        role_fixture.set_approval(
            self.roles, value["revision"], "alice", False, before_commit=lambda: None
        )
        before = self.repository.database._path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("alice", "execute", **envelope)
        self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_collision_blocks_preserve_scalar_order_case_and_unicode(self):
        name = "😀" * 40
        boards = [self.deleted(name, True) for _ in range(12)]
        extra = self.deleted(name)
        self.create(name=name)
        occupied = {comparison_key(name)}
        expected = []
        for _ in boards:
            candidate = recovery_name(name, occupied.__contains__, len(occupied))
            occupied.add(comparison_key(candidate))
            expected.append(candidate)
        # Other ownership namespaces must not occupy the candidate block.
        self.create("bob", name=expected[0])
        envelope = self.reservation(boards)
        self.request("alice", "execute", **envelope)
        actual = [self.request("alice", "get", identity=board["id"])["name"] for board in boards]
        self.assertEqual(actual, expected)
        self.assertTrue(all(len(value.encode("utf-16-le")) // 2 <= 80 for value in actual))
        # A new command must freshly discover a gap freed after the previous batch.
        first = self.request("alice", "get", identity=boards[0]["id"])
        self.execute("alice", "delete", self.item_arguments(first))
        self.request("alice", "execute", **self.reservation([extra]))
        self.assertEqual(self.request("alice", "get", identity=extra["id"])["name"], expected[0])

    def test_late_batch_probe_failure_rolls_back_prefix_and_same_original_retries(self):
        boards = [self.deleted("Probe collision") for _ in range(3)]
        self.create(name="PROBE COLLISION")
        envelope = self.reservation(boards)
        original = ConnectedRecords.existing_name_keys
        calls = 0

        def probe(records, keys, product):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise LibraryError("synthetic_failure")
            return original(records, keys, product)

        with patch.object(ConnectedRecords, "existing_name_keys", probe):
            with self.assertRaisesRegex(LibraryError, "synthetic_failure"):
                self.request("alice", "execute", **envelope)
        self.assertIsNone(self.request("alice", "reconcile", token=envelope["token"]))
        for board in boards:
            self.assertTrue(self.request("alice", "get", identity=board["id"])["trashed"])
        result = self.request("alice", "execute", **envelope)
        for number, board in enumerate(boards, 1):
            self.assertEqual(
                self.request("alice", "get", identity=board["id"])["name"],
                f"Probe collision (restored {number})",
            )
        self.assertEqual(self.request("alice", "reconcile", token=envelope["token"]), result)

    def test_name_probe_keys_are_bounded_and_safe(self):
        for invalid in ([], ["x"] * 65, [None], "x"):
            with (
                self.subTest(invalid=type(invalid)),
                self.assertRaisesRegex(LibraryError, "invalid_operation"),
            ):
                _name_probe_keys(invalid)
        with self.assertRaisesRegex(LibraryError, "invalid_library_name"):
            _name_probe_keys(["\ud800"])
        self.assertEqual(_name_probe_keys(["A", "A"]), {b"A": "A"})

    def test_batch_admission_uses_metadata_and_clears_before_mutation(self):
        boards = [self.deleted(f"Admission {number}", True) for number in range(4)]
        original_item, original_execute = LibraryRecords.item, ConnectedCommands.execute
        reads, scopes = [], []

        def item(records, identity):
            reads.append(identity)
            return original_item(records, identity)

        def execute(commands, command, arguments):
            scopes.append(commands.records._detail_read_cache)
            self.assertEqual(reads, [], "Commit admission must also remain metadata-only")
            return original_execute(commands, command, arguments)

        with patch.object(LibraryRecords, "item", item):
            envelope = self.reservation(boards)
        self.assertEqual(reads, [], "Reservation must never decode a Board frame")
        reads.clear()
        with (
            patch.object(LibraryRecords, "item", item),
            patch.object(ConnectedCommands, "execute", execute),
        ):
            result = self.request("alice", "execute", **envelope)
        self.assertEqual(scopes, [None])
        self.assertTrue(all(board["id"] in reads for board in boards))
        self.assertEqual(result["affected"], 4)
        self.assertEqual(self.request("alice", "reconcile", token=envelope["token"]), result)

    def test_failed_admission_drops_read_scope_without_reservation_or_write(self):
        boards = [self.deleted(f"Denied {number}") for number in range(3)]
        original = ConnectedCommands.require
        captured = []

        def require(commands, action, resource):
            captured.append(commands.records)
            if len(captured) == 2:
                raise LibraryError("connected_unauthorized")
            return original(commands, action, resource)

        before = self.repository.database._path.read_bytes()
        with (
            patch.object(ConnectedCommands, "require", require),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            self.reservation(boards)
        self.assertEqual(len(captured), 2)
        self.assertTrue(all(records._detail_read_cache is None for records in captured))
        self.assertEqual(self.repository.database._path.read_bytes(), before)
