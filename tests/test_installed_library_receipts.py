"""Role-bound Library receipt races, expiry and backup on disposable schema 17."""

import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_receipts import RECEIPT_WINDOW
from tests.test_connected_library import ConnectedLibraryFixture


class InstalledLibraryReceiptTests(ConnectedLibraryFixture, unittest.TestCase):
    def create_repository(self, path, _text):
        self.path = path.parent / "content" / path.name
        return self.open(self.path)

    @staticmethod
    def open(path):
        owner = InstallationRepository(path)
        owner.validate_startup()
        return owner.repository

    def reserve(self, product, name):
        frame = (NoteMessage if product else LogicalMessage).blank().to_data()
        request = dict(
            **product,
            command="create",
            generation=self.generation(),
            arguments=dict(name=name, category_id=SAVED_CATEGORY_ID, message=frame, private=True),
        )
        reservation = self.request("alice", "prepare", **request)
        return dict(
            **request, token=reservation["token"], confirmed=reservation["confirmation_required"]
        )

    def original(self, product, request, actor="alice"):
        return self.request(actor, "reconcile", **product, token=request["token"])

    def test_same_reservation_from_two_connections_commits_one_private_board(self):
        for product in ({}, {"product": "Note"}):
            with self.subTest(product=product):
                request = self.reserve(product, "Concurrent")
                barrier = Barrier(2)

                def execute(reservation, ready):
                    ready.wait(timeout=15)
                    return self.request("alice", "execute", **reservation)

                with ThreadPoolExecutor(max_workers=2) as pool:
                    first = pool.submit(execute, request, barrier)
                    second = pool.submit(execute, request, barrier)
                    result = first.result(timeout=30)
                    self.assertEqual(second.result(timeout=30), result)
                self.assertEqual(result["generation"], str(int(request["generation"]) + 1))
                self.assertEqual(self.original(product, request), result)
                before = self.path.read_bytes()
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.original(product, request, "bob")
                identity = result["references"][0][0]
                with closing(sqlite3.connect(self.path)) as db:
                    self.assertEqual(
                        db.execute(
                            "SELECT id FROM items WHERE device_type=?",
                            (product.get("product", "Flagship"),),
                        ).fetchall(),
                        [(identity,)],
                    )
                self.assertEqual(self.path.read_bytes(), before)

    def test_restart_and_backup_preserve_pending_and_committed_outcomes(self):
        for product in ({}, {"product": "Note"}):
            with self.subTest(product=product):
                pending = self.reserve(product, "Pending")
                committed = self.reserve(product, "Committed")
                with (
                    patch.object(self.repository, "_before_commit", side_effect=OSError("fault")),
                    self.assertRaises(LibraryStorageError),
                ):
                    self.request("alice", "execute", **pending)
                self.assertIsNone(self.original(product, pending))
                self.assertEqual(self.generation(), pending["generation"])
                expected = self.request("alice", "execute", **committed)
                copy = self.path.with_name(f"backup-{bool(product)}.sqlite3")
                self.repository.backup(copy)
                source = self.repository
                for path in (copy, self.path):
                    with self.subTest(path=path.name):
                        self.repository = self.open(path)
                        before = path.read_bytes()
                        self.assertEqual(self.original(product, committed), expected)
                        self.assertIsNone(self.original(product, pending))
                        with self.assertRaisesRegex(LibraryError, "stale_generation"):
                            self.request("alice", "execute", **pending)
                        self.assertEqual(path.read_bytes(), before)
                self.repository = source

    def test_pruned_receipts_refuse_lookup_and_reexecution_for_both_products(self):
        expired = []
        for product in ({}, {"product": "Note"}):
            pending = self.reserve(product, "Never executed")
            committed = self.reserve(product, "Already executed")
            self.request("alice", "execute", **committed)
            expired.extend((product, request) for request in (pending, committed))
        for _ in range(RECEIPT_WINDOW):
            self.reserve({}, "Window")
        with closing(sqlite3.connect(self.path)) as db:
            for table in ("receipts", "connected_operations"):
                self.assertEqual(
                    db.execute(f"SELECT count(*) FROM {table}").fetchone(), (RECEIPT_WINDOW,)
                )
        self.repository = self.open(self.path)
        before = self.path.read_bytes()
        for product, request in expired:
            with self.subTest(product=product, sequence=request["token"]["sequence"]):
                with self.assertRaisesRegex(LibraryError, "operation_expired"):
                    self.original(product, request)
                with self.assertRaisesRegex(LibraryError, "operation_expired"):
                    self.request("alice", "execute", **request)
                self.assertEqual(self.path.read_bytes(), before)

    def test_token_mismatch_and_bad_shapes_are_read_only(self):
        for product in ({}, {"product": "Note"}):
            pending = self.reserve(product, "Reviewed")
            before = self.path.read_bytes()
            with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                self.request(
                    "alice",
                    "execute",
                    **(pending | {"arguments": pending["arguments"] | {"name": "Changed"}}),
                )
            for invalid in (
                {"nonce": str(uuid4())},
                {"sequence": True},
                {"sequence": str(2**80)},
                {"collection_id": str(uuid4())},
            ):
                with self.assertRaises(LibraryError):
                    self.original(product, pending | {"token": pending["token"] | invalid})
            self.assertIsNone(self.original(product, pending))
            self.assertEqual(self.path.read_bytes(), before)
