"""The active name namespace must match at review, prepare, commit and readback."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from uuid import uuid4

from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from custom_components.vestahome.rotation_records import ActiveRotationNames
from tests.test_connected_library import ConnectedLibraryFixture, live


class RotationNameScopeTests(ConnectedLibraryFixture, unittest.TestCase):
    def prepare_rotation(self, product, arguments, actor="alice", command="rotation_save"):
        scope = {"product": product} if product == "Note" else {}
        request = dict(
            **scope,
            generation=self.generation(),
            command=command,
            arguments=arguments,
            collection=self.request(actor, "policy")["collection"],
        )
        prepared = self.request(actor, "prepare", **request)
        return dict(**request, token=prepared["token"], confirmed=True)

    @staticmethod
    def draft(product, name):
        frame = NoteMessage.blank() if product == "Note" else LogicalMessage.blank()
        definition = BoardRotation(
            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2)),
            product=product,
        )
        return dict(
            identity=str(uuid4()),
            revision="0",
            name=name,
            category_id=ROOT_ID,
            definition=rotation_json.to_data(definition),
            private=True,
        )

    def save(self, product, arguments, actor="alice"):
        return self.request(actor, "execute", **self.prepare_rotation(product, arguments, actor))

    def lookup(self, product, name, actor="alice"):
        policy = self.request(actor, "policy")
        return self.request(
            actor,
            "rotation_find_name",
            collection=policy["collection"],
            generation=policy["generation"],
            policy_revision=policy["policy_revision"],
            name=name,
            editing=None,
            revision=None,
            product=product,
        )

    def reopen(self):
        self.repository = ConnectedLibraryRepository(self.directory / "library.sqlite3", self.text)
        self.repository.validate_startup()

    def test_per_product_rename_copy_overwrite_restore_and_restart(self):
        originals = []
        for product in ("Note", "Flagship"):
            first = self.draft(product, "Original")
            self.save(product, first)
            self.save(product, first | {"name": "Renamed", "revision": "1"})
            copy = first | {"identity": str(uuid4()), "name": "Copy"}
            self.save(product, copy)
            with self.assertRaisesRegex(LibraryError, "duplicate_name"):
                self.prepare_rotation(product, copy | {"name": "RENAMED", "revision": "1"})
            overwrite = self.draft(product, "Renamed") | dict(
                identity=first["identity"], revision="2"
            )
            saved = self.save(product, overwrite)
            self.assertEqual(len(saved["references"]), 2)
            archived, revision = saved["references"][1]
            for identity, version, expected in (
                (copy["identity"], "1", "Copy"),
                (archived, revision, "Renamed (restored 1)"),
            ):
                target = dict(identity=identity, revision=version)
                if identity == copy["identity"]:
                    delete = self.prepare_rotation(product, target, command="rotation_delete")
                    self.request("alice", "execute", **delete)
                    target = target | {"revision": "2"}
                    self.assertIsNone(self.lookup(product, expected)["entry"])
                restore = self.prepare_rotation(product, target, command="rotation_restore")
                receipt = self.request("alice", "execute", **restore)
                originals.append((product, restore["token"], receipt, identity, expected))

        self.reopen()
        before = self.generation()
        for product, token, original, identity, name in originals:
            scope = {"product": product} if product == "Note" else {}
            self.assertEqual(self.request("alice", "reconcile", token=token, **scope), original)
            self.assertEqual(self.lookup(product, name)["entry"]["id"], identity)
            self.assertIsNone(self.lookup(product, name, "bob")["entry"])
        self.assertEqual(self.generation(), before)

    def test_linked_owners_block_ambiguous_names_only_in_the_colliding_product(self):
        for actor in ("alice", "bob"):
            self.save("Note", self.draft("Note", "Private"), actor)
        flagship = self.draft("Flagship", "Private")
        self.save("Flagship", flagship)

        def link_groups(value):
            computers = value["computers"]
            value["aliases"][computers["alice"]["group"]] = computers["bob"]["group"]

        self.roles.change(self.roles.read()["revision"], link_groups, live)
        ambiguous = self.lookup("Note", "Private", "bob")
        self.assertTrue(ambiguous["blocked"])
        self.assertIsNone(ambiguous["entry"])
        linked = self.lookup("Flagship", "Private", "bob")
        self.assertEqual(linked["entry"]["id"], flagship["identity"])
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.prepare_rotation("Flagship", self.draft("Flagship", "PRIVATE"), "bob")

    def test_concurrent_preparations_have_one_winner_per_product(self):
        winners = {}
        start = Barrier(2, timeout=10)

        def execute(request):
            start.wait()
            try:
                return self.request("alice", "execute", **request)
            except LibraryError as error:
                if error.code != "stale_generation":
                    raise
                return None

        for product in ("Flagship", "Note"):
            requests = [
                self.prepare_rotation(product, self.draft(product, name))
                for name in ("Café", "CAFÉ")
            ]
            with ThreadPoolExecutor(max_workers=2) as pool:
                receipts = list(pool.map(execute, requests))
            (winner,) = [receipt for receipt in receipts if receipt is not None]
            winners[product] = winner["references"][0][0]
            with self.assertRaisesRegex(LibraryError, "duplicate_name"):
                self.prepare_rotation(product, self.draft(product, "café"))
        self.reopen()
        for product, identity in winners.items():
            self.assertEqual(self.lookup(product, "café")["entry"]["id"], identity)

    def test_active_lookup_uses_the_partial_unique_index(self):
        with closing(self.repository.database._connect(readonly=True)) as connection:
            indexes = connection.execute("PRAGMA index_list('rotations')").fetchall()
            self.assertIn(("rotation_names", 1, 1), [(r[1], r[2], r[4]) for r in indexes])
            statements = []
            connection.set_trace_callback(statements.append)
            names = ActiveRotationNames(connection, "Note", (None,))
            names.matches("café")
            plan = connection.execute("EXPLAIN QUERY PLAN " + statements[0]).fetchall()
            self.assertTrue(
                any("rotation_names" in row[3] and "name_key=?" in row[3] for row in plan), plan
            )
