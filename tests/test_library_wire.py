"""Private request admission against disposable SQLite, never HA or a board."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID, uuid4

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_names import LibraryNameError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_receipts import REQUEST_BYTES
from custom_components.vestahome.library_records import LibraryRecords
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_wire import arguments, counter, dispatch, parse


class LibraryWireTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "library.sqlite3"
        LibraryDatabase(self.path).create()
        self.store = SqliteLibrary(self.path)
        self.blank = json.loads(LogicalMessage.blank().to_json())

    def call(self, op, **values):
        return json.loads(dispatch(self.store, json.dumps({"op": op, **values})))

    def mutate(self, command, **values):
        token = self.call("prepare", command=command, arguments=values)
        result = self.call("execute", command=command, arguments=values, token=token)
        self.assertEqual(self.call("reconcile", token=token), result)
        self.assertEqual(
            self.call("execute", command=command, arguments=values, token=token), result
        )
        return result

    def create(self, name="Candle", category_id=SAVED_CATEGORY_ID):
        result = self.mutate("create", name=name, category_id=category_id, message=self.blank)
        return self.call("get", identity=result["references"][0]["id"])

    def test_move_to_new_category_is_one_replayable_atomic_command(self):
        original = self.create()
        generation = self.store.generation
        result = self.mutate(
            "move_to_new_category",
            identity=original["id"],
            revision=original["revision"],
            name="  Birthday  ",
        )
        category, moved = result["references"]
        self.assertEqual(result["generation"], str(generation + 1))
        self.assertEqual(self.call("get_category", identity=category["id"])["name"], "Birthday")
        actual = self.call("get", identity=original["id"])
        self.assertEqual(actual["category_id"], category["id"])
        self.assertEqual(actual["revision"], moved["revision"])
        for field in ("message", "captured_utc", "name", "id"):
            self.assertEqual(actual[field], original[field])
        self.assertEqual(
            [entry["name"] for entry in self.call("page_categories")["entries"]],
            ["Birthday", "Saved"],
        )
        self.store.validate_startup()

    def test_move_to_new_category_rolls_back_and_stale_or_duplicate_requests_create_nothing(self):
        original = self.create()
        args = {"identity": original["id"], "revision": original["revision"], "name": "Birthday"}
        token = self.call("prepare", command="move_to_new_category", arguments=args)
        with patch.object(LibraryRecords, "write_item", side_effect=OSError("synthetic failure")):
            with self.assertRaises(LibraryStorageError):
                self.call("execute", command="move_to_new_category", arguments=args, token=token)
        self.assertEqual(self.call("reconcile", token=token), {"status": "pending"})
        self.assertEqual(len(self.call("page_categories")["entries"]), 1)
        self.assertEqual(self.call("get", identity=original["id"]), original)
        for changed in ({"revision": "99"}, {"name": "saved"}, {"name": " "}):
            request = args | changed
            pending = self.call("prepare", command="move_to_new_category", arguments=request)
            with self.assertRaises((LibraryError, LibraryNameError)):
                self.call(
                    "execute", command="move_to_new_category", arguments=request, token=pending
                )
            self.assertEqual(len(self.call("page_categories")["entries"]), 1)
        result = self.call("execute", command="move_to_new_category", arguments=args, token=token)
        self.assertEqual(len(result["references"]), 2)
        self.assertEqual(len(self.call("page_categories")["entries"]), 2)

    def test_move_to_new_category_lost_commit_reply_reconciles_without_duplicate_category(self):
        original = self.create()
        args = {"identity": original["id"], "revision": original["revision"], "name": "Birthday"}
        token = self.call("prepare", command="move_to_new_category", arguments=args)
        with patch.object(self.store, "_after_commit", side_effect=OSError("lost reply")):
            with self.assertRaises(LibraryStorageError):
                self.call("execute", command="move_to_new_category", arguments=args, token=token)
        result = self.call("reconcile", token=token)
        self.assertEqual(result["status"], "committed")
        self.assertEqual(
            self.call("execute", command="move_to_new_category", arguments=args, token=token),
            result,
        )
        self.assertEqual(len(self.call("page_categories")["entries"]), 2)

    def test_prepare_commit_replay_and_cross_category_collision_preview(self):
        category = self.mutate("add_category", name="Birthday")["references"][0]["id"]
        original = self.create("  Candle  ", category)
        self.assertEqual(original["name"], "Candle")
        self.assertEqual(self.call("find_name", name=" candle "), original)
        self.assertIsNone(self.call("find_name", name="Unknown"))
        self.assertEqual(self.call("get_category", identity=category)["name"], "Birthday")
        generation = self.store.generation
        request = {"name": "CANDLE", "category_id": SAVED_CATEGORY_ID, "message": self.blank}
        token = self.call("prepare", command="create", arguments=request)
        self.assertEqual(self.call("reconcile", token=token), {"status": "pending"})
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.call("execute", command="create", arguments=request, token=token)
        self.assertEqual(self.store.generation, generation)
        replacement = {"identity": original["id"], "revision": "1", "message": self.blank}
        overwrite = self.mutate("overwrite", **replacement)
        self.assertEqual(len(overwrite["references"]), 2)
        current = self.call("get", identity=original["id"])
        self.assertEqual(current["category_id"], category)
        self.assertEqual(current["revision"], "2")
        archived = self.call("get", identity=overwrite["references"][1]["id"])
        self.assertTrue(archived["trashed"])
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.mutate("overwrite", **replacement)
        self.assertEqual(self.store.generation, generation + 1)

    def test_lifecycle_recovery_never_overwrites_a_reused_name(self):
        original = self.create()
        deleted = self.mutate("delete", identity=original["id"], revision="1")["references"][0]
        newer = self.create()
        restored = self.mutate("restore", identity=deleted["id"], revision=deleted["revision"])[
            "references"
        ][0]
        recovered = self.call("get", identity=restored["id"])
        self.assertEqual(recovered["name"], "Candle (restored 1)")
        self.assertEqual(self.call("find_name", name="Candle")["id"], newer["id"])
        renamed = self.mutate(
            "rename", identity=restored["id"], revision=restored["revision"], name="Recovered"
        )["references"][0]
        deleted = self.mutate("delete", identity=renamed["id"], revision=renamed["revision"])[
            "references"
        ][0]
        self.mutate("purge", identity=deleted["id"], revision=deleted["revision"])
        with self.assertRaisesRegex(LibraryError, "item_gone"):
            self.call("get", identity=original["id"])

    def test_categories_moves_and_exact_order_commands_retain_fences(self):
        category = self.mutate("add_category", name="Birthday")["references"][0]
        category = self.mutate(
            "rename_category",
            identity=category["id"],
            revision=category["revision"],
            name="Holidays",
        )["references"][0]
        first, second = self.create("First"), self.create("Second")
        self.mutate("move", identity=first["id"], revision="1", category_id=category["id"])
        self.mutate("move", identity=second["id"], revision="1", category_id=category["id"])
        self.mutate(
            "reorder_items",
            category_id=category["id"],
            identities=[first["id"], second["id"]],
            generation=str(self.store.generation),
        )
        ordered = self.call("page_items", category_id=category["id"])
        self.assertEqual([entry["id"] for entry in ordered["entries"]], [first["id"], second["id"]])
        self.mutate(
            "reorder_categories",
            identities=[category["id"], SAVED_CATEGORY_ID],
            generation=ordered["generation"],
        )
        self.mutate(
            "delete_category",
            identity=category["id"],
            revision=category["revision"],
            generation=str(self.store.generation),
            disposition="keep",
        )
        self.assertEqual(self.call("get", identity=first["id"])["category_id"], SAVED_CATEGORY_ID)

    def test_metadata_pages_have_no_payload_and_reject_stale_cross_scope(self):
        for index in range(3):
            self.create(f"Item {index}")
        first = self.call("page_items", limit=2)
        self.assertEqual(len(first["entries"]), 2)
        self.assertNotIn("message", json.dumps(first))
        self.assertEqual(
            len(self.call("page_items", limit=2, cursor=first["next_cursor"])["entries"]), 1
        )
        with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
            self.call("page_items", cursor=first["next_cursor"], trashed=True)
        self.create("Changed")
        with self.assertRaisesRegex(LibraryError, "stale_page"):
            self.call("page_items", cursor=first["next_cursor"])
        for limit in (True, 0, 65, "32", None):
            with self.subTest(limit=limit), self.assertRaises(LibraryError):
                self.call("page_items", limit=limit)

    def test_optional_category_counts_are_payload_free_decimal_strings(self):
        first = self.create()
        self.mutate("delete", identity=first["id"], revision=first["revision"])
        self.create("Active")
        result = self.call("page_categories", include_counts=True)
        self.assertEqual(
            result["counts"],
            {"active": "1", "deleted": "1", "saved_active": "1", "saved_deleted": "1"},
        )
        self.assertEqual(result["entries"][0]["active_count"], "1")
        self.assertEqual(result["entries"][0]["deleted_count"], "1")
        self.assertNotIn("message", json.dumps(result))
        self.assertNotIn("counts", self.call("page_categories"))
        for value in (None, 1, "true"):
            with self.assertRaises(LibraryError):
                self.call("page_categories", include_counts=value)
        with self.assertRaises(LibraryError):
            self.call("page_items", include_counts=True)

    def test_invalid_envelopes_and_duplicate_nested_members_never_mutate(self):
        invalid = [
            "",
            "null",
            "[]",
            "{",
            '{"op":"get","op":"page_items"}',
            '{"op":NaN}',
            '{"op":Infinity}',
            '{"op":"prepare","command":"create","arguments":{"name":"a","name":"b"}}',
            json.dumps({"op": "get", "identity": str(uuid4()), "path": "private"}),
            json.dumps({"op": "prepare", "command": "__getattribute__", "arguments": {}}),
            json.dumps({"op": "page_categories", "trashed": True}),
            json.dumps({"op": "get", "identity": 1}),
            json.dumps(
                {
                    "op": "execute",
                    "token": {},
                    "command": "delete",
                    "arguments": {"identity": str(uuid4()), "revision": 1},
                }
            ),
            "[" * 1500 + "]" * 1500,
        ]
        for payload in invalid:
            with self.subTest(payload=payload[:60]), self.assertRaises(LibraryError):
                dispatch(self.store, payload)
        self.assertEqual(self.store.generation, 0)
        with self.assertRaises(LibraryError):
            parse(" " * (REQUEST_BYTES + 1))
        with self.assertRaisesRegex(LibraryError, "operation_too_large"):
            parse('"' + "é" * (REQUEST_BYTES // 2) + '"')
        for value in (True, 1, "01", "-1", "1e2", "9223372036854775808", "١"):
            with self.subTest(value=value), self.assertRaises(LibraryError):
                counter(value)
        self.assertEqual(counter("9223372036854775807"), 2**63 - 1)

    def test_wire_admits_exact_5000_uuid_order_but_not_silent_chunking(self):
        identities = [str(UUID(int=index + 1)) for index in range(5000)]
        request = {
            "op": "prepare",
            "command": "reorder_categories",
            "arguments": {"identities": identities, "generation": "9007199254740993"},
        }
        encoded = json.dumps(request)
        self.assertLess(len(encoded), REQUEST_BYTES)
        admitted = arguments("reorder_categories", parse(encoded)["arguments"])
        self.assertEqual(len(admitted["identities"]), 5000)
        self.assertEqual(admitted["generation"], 9007199254740993)
        with self.assertRaisesRegex(LibraryError, "operation_too_large"):
            arguments(
                "reorder_categories", {"identities": identities + [str(uuid4())], "generation": "0"}
            )
