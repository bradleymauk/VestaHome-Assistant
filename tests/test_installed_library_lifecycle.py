"""Portable naming, recovery and category contracts through installed SQLite."""

import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_library_wire import dispatch, parse
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_records import LibraryRecords
from tests.test_connected_library import ROOT, ConnectedLibraryFixture, Fence


class InstalledLibraryLifecycleTests(ConnectedLibraryFixture, unittest.TestCase):
    def create_repository(self, path, _text):
        return self.reopen(path.parent / "initial" / path.name)

    @staticmethod
    def reopen(path):
        owner = InstallationRepository(path)
        owner.validate_startup()
        return owner.repository

    def fresh_case(self, number):
        path = self.directory / f"case-{number}" / "library.sqlite3"
        self.repository = self.reopen(path)
        return path

    @staticmethod
    def vectors(name):
        return json.loads(
            (ROOT / f"contracts/spec/test-vectors/library-{name}-v1.json").read_text(
                encoding="utf-8"
            )
        )

    def change(self, command, product=None, **arguments):
        fields = dict(command=command, generation=self.generation(), arguments=arguments)
        if product == "Note":
            fields["product"] = product
        approval = self.request("controller", "prepare", **fields)
        return self.request(
            "controller",
            "execute",
            **fields,
            token=approval["token"],
            confirmed=approval["confirmation_required"],
        )["references"]

    def board(self, product, name, category=SAVED_CATEGORY_ID):
        frame = (NoteMessage if product == "Note" else LogicalMessage).blank().to_data()
        return self.change("create", product, name=name, category_id=category, message=frame)[0][0]

    def item(self, product, identity):
        scope = {"product": product} if product == "Note" else {}
        return self.request("controller", "get", identity=identity, **scope)

    def test_invalid_v2_envelopes_do_not_change_sqlite(self):
        payloads = (
            "[]",
            '{"version":1,"op":"categories"}',
            '{"version":2,"op":"categories","limit":NaN}',
            '{"version":2,"op":"categories","limit":true}',
            '{"version":2,"op":"get","identity":{"value":1,"value":2}}',
            '{"version":2,"op":"prepare","unexpected":1}',
            '{"version":2,"op":"page_items"}',
        )
        before = self.repository.database._path.read_bytes()
        for payload in payloads:
            with self.subTest(payload=payload), self.assertRaises(LibraryError):
                dispatch(
                    self.repository, self.authority, self.actors["controller"], payload, Fence()
                )
        self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_v2_order_preserves_large_generation_and_enforces_order_limit(self):
        generation = str(2**53 + 1)
        identities = [str(uuid4()) for _ in range(5000)]
        payload = {
            "version": 2,
            "op": "prepare",
            "command": "reorder_categories",
            "collection": self.request("controller", "policy")["collection"],
            "generation": generation,
            "arguments": {"identities": identities, "generation": generation},
        }
        request = parse(json.dumps(payload))
        self.assertEqual(request["generation"], int(generation))
        self.assertEqual(tuple(request["arguments"]["identities"]), tuple(identities))
        identities.append(str(uuid4()))
        with self.assertRaisesRegex(LibraryError, "operation_too_large"):
            parse(json.dumps(payload))

    def test_competing_overwrites_archive_only_one_prior_version(self):
        def execute(request, ready):
            ready.wait(timeout=5)
            try:
                return self.request("controller", "execute", **request)
            except LibraryError as error:
                return str(error)

        for product in ("Flagship", "Note"):
            with self.subTest(product=product):
                path = self.fresh_case(product)
                item = self.item(product, self.board(product, "Concurrent overwrite"))
                fields = dict(
                    command="overwrite",
                    generation=self.generation(),
                    arguments=self.item_arguments(item) | {"message": item["message"]},
                )
                if product == "Note":
                    fields["product"] = product
                requests = []
                for _ in range(2):
                    prepared = self.request("controller", "prepare", **fields)
                    requests.append(fields | {"token": prepared["token"], "confirmed": True})
                ready = Barrier(len(requests))
                with ThreadPoolExecutor(max_workers=2) as pool:
                    pending = [pool.submit(execute, request, ready) for request in requests]
                    outcomes = [job.result() for job in pending]
                successful = [outcome for outcome in outcomes if isinstance(outcome, dict)]
                self.assertEqual(len(successful), 1, outcomes)
                rejected = next(outcome for outcome in outcomes if isinstance(outcome, str))
                self.assertIn(rejected, {"stale_generation", "stale_revision"})
                self.repository = self.reopen(path)
                self.assertEqual(self.item(product, item["id"])["revision"], "2")
                with closing(sqlite3.connect(path)) as db:
                    self.assertEqual(
                        db.execute("SELECT count(*) FROM items WHERE trashed=1").fetchone(), (1,)
                    )

    def test_shared_recovery_names_preserve_board_identity_and_frame(self):
        cases = self.vectors("recovery")["cases"]
        for product in ("Flagship", "Note"):
            for case in cases:
                with self.subTest(product=product, case=case["id"]):
                    path = self.fresh_case(f"{product}-{case['id']}")
                    name = "".join(text * count for text, count in case["name"])
                    identity = self.board(product, name)
                    frame = self.item(product, identity)["message"]
                    self.change("delete", product, identity=identity, revision="1")
                    category = self.change("add_category", name="Other")[0][0]
                    for parts in case["occupied"]:
                        self.board(
                            product, "".join(text * count for text, count in parts), category
                        )
                    self.repository = self.reopen(path)
                    self.change("restore", product, identity=identity, revision="2")
                    restored = self.item(product, identity)
                    self.assertEqual(
                        restored["name"], "".join(text * count for text, count in case["expected"])
                    )
                    self.assertEqual(restored["message"], frame)
                    self.assertEqual(restored["id"], identity)

    def test_shared_name_comparisons_use_the_sql_namespace(self):
        cases = self.vectors("naming")["comparisons"]
        for product in ("Flagship", "Note"):
            for case in cases:
                with self.subTest(product=product, case=case["id"]):
                    self.fresh_case(f"{product}-{case['id']}")
                    category = self.change("add_category", name="Other")[0][0]
                    original = self.board(product, case["left"])
                    if case["equal"]:
                        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
                            self.board(product, case["right"], category)
                    else:
                        other = self.board(product, case["right"], category)
                        self.assertEqual(self.item(product, other)["category_id"], category)
                    self.assertEqual(self.item(product, original)["category_id"], SAVED_CATEGORY_ID)

    def test_shared_category_lifecycle_vectors_reopen_with_expected_order(self):
        for product in ("Flagship", "Note"):
            for case in self.vectors("categories")["cases"]:
                with self.subTest(product=product, case=case["id"]):
                    path = self.fresh_case(f"{product}-{case['id']}")
                    baseline = self.request("controller", "categories")["entries"]
                    builtins = [row["id"] for row in baseline if row["id"] != SAVED_CATEGORY_ID]
                    aliases = self.apply_category_vector(product, case["steps"], builtins)
                    self.repository = self.reopen(path)
                    self.assertEqual(self.generation(), str(case["generation"]))
                    with closing(sqlite3.connect(path)) as db:
                        categories = db.execute(
                            "SELECT id,name FROM categories WHERE active=1 ORDER BY position"
                        ).fetchall()
                        self.assertEqual(
                            [row for row in categories if row[0] not in builtins],
                            [(aliases[alias], name) for alias, name in case["categories"]],
                        )
                        for field in ("active", "deleted"):
                            rows = db.execute(
                                "SELECT id,name,category_id FROM items WHERE trashed=? ORDER BY rank DESC,id",
                                (field == "deleted",),
                            ).fetchall()
                            self.assertEqual(
                                rows,
                                [
                                    (aliases[key], name, aliases[cat])
                                    for key, name, cat in case[field]
                                ],
                            )

    def apply_category_vector(self, product, steps, builtins):
        aliases = {"saved": SAVED_CATEGORY_ID}
        for action, alias, *args in steps:
            if action == "category":
                aliases[alias] = self.change("add_category", name=args[0])[0][0]
            elif action == "save":
                aliases[alias] = self.board(product, args[0], aliases[args[1]])
            elif action in {"renameCategory", "deleteCategory"}:
                identity = aliases[alias]
                row = self.request("controller", "get_category", identity=identity)
                if action == "renameCategory":
                    self.change(
                        "rename_category", identity=identity, revision=row["revision"], name=args[0]
                    )
                else:
                    self.change(
                        "delete_category",
                        identity=identity,
                        revision=row["revision"],
                        generation=self.generation(),
                        disposition=args[0],
                    )
            elif action in {"delete", "restore", "overwrite"}:
                item = self.item(product, aliases[alias])
                fields = self.item_arguments(item)
                if action == "overwrite":
                    fields["message"] = item["message"]
                result = self.change(action, product, **fields)
                if action == "overwrite":
                    aliases[args[0]] = result[1][0]
            elif action == "orderCategories":
                self.change(
                    "reorder_categories",
                    identities=[*builtins, *(aliases[key] for key in alias)],
                    generation=self.generation(),
                )
            elif action == "orderItems":
                self.change(
                    "reorder_items",
                    product,
                    category_id=aliases[alias],
                    identities=[aliases[key] for key in args[0]],
                    generation=self.generation(),
                )
            else:
                self.fail(f"Unsupported vector action {action}")
        return aliases

    def test_create_and_move_is_metadata_only_and_recovers_one_atomic_receipt(self):
        old = self.create(name="Move source")
        actor = "controller"
        command = "move_to_new_category"
        arguments = self.item_arguments(old) | {"name": "New destination"}
        prepared, generation = self.prepare(actor, command, arguments)
        original = prepared["token"]
        request = dict(
            command=command,
            arguments=arguments,
            generation=generation,
            token=original,
            confirmed=prepared["confirmation_required"],
        )
        before = self.repository.database._path.read_bytes()
        with (
            patch.object(LibraryRecords, "write_item_metadata", side_effect=OSError("fixture")),
            self.assertRaises(LibraryStorageError),
        ):
            self.request(actor, "execute", **request)
        self.assertEqual(self.repository.database._path.read_bytes(), before)
        self.assertIsNone(self.request(actor, "reconcile", token=original))
        with (
            patch.object(LibraryRecords, "item", side_effect=AssertionError("Frame read")),
            patch.object(self.repository, "_after_commit", side_effect=OSError("lost reply")),
            self.assertRaises(LibraryStorageError),
        ):
            self.request(actor, "execute", **request)
        self.repository = self.reopen(self.repository.database._path)
        before = self.repository.database._path.read_bytes()
        outcome = self.request(actor, "reconcile", token=original)
        self.assertEqual(self.request(actor, "execute", **request), outcome)
        self.assertEqual(self.repository.database._path.read_bytes(), before)
        category, board = outcome["references"]
        self.assertEqual(outcome["generation"], str(int(generation) + 1))
        self.assertEqual(
            self.request(actor, "get_category", identity=category[0])["name"], "New destination"
        )
        after = self.request(actor, "get", identity=board[0])
        self.assertEqual(after["category_id"], category[0])
        for field in ("id", "message", "captured_utc", "ownership"):
            self.assertEqual(after[field], old[field])
