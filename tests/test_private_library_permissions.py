"""Verify private Board and Rotation commands through the shared SQL authority."""

import unittest
from uuid import uuid4

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.rotation_json import to_data
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from tests.test_connected_library import ConnectedLibraryFixture


class PrivateLibraryPermissionsTests(ConnectedLibraryFixture, unittest.TestCase):
    def private_request(self, product, command, fields):
        product_scope = {"product": "Note"} if product == "Note" else {}
        return dict(
            generation=self.generation(), command=command, arguments=fields, **product_scope
        )

    def commit_private(self, actor, product, command, fields):
        request = self.private_request(product, command, fields)
        approval = self.request(actor, "prepare", **request)
        result = self.request(
            actor,
            "execute",
            **request,
            token=approval["token"],
            confirmed=approval["confirmation_required"],
        )
        scope = {"product": "Note"} if product == "Note" else {}
        self.assertEqual(self.request(actor, "reconcile", token=approval["token"], **scope), result)
        for other in ("bob", "owner", "admin"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.request(other, "reconcile", token=approval["token"], **scope)
        return result

    def check_private_command(self, actor, product, command, fields):
        generation = self.generation()
        for other in ("bob", "owner", "admin"):
            with self.subTest(denied=other, command=command):
                request = self.private_request(product, command, fields)
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.request(other, "prepare", **request)
                self.assertEqual(self.generation(), generation)
        result = self.commit_private(actor, product, command, fields)
        self.assertEqual(int(self.generation()), int(generation) + 1)
        return result

    def test_private_board_commands_for_both_products_and_authorized_actors(self):
        category = self.execute("admin", "add_category", {"name": "Destination"})
        destination = category["references"][0][0]
        for product, frame in (("Flagship", self.message), ("Note", NoteMessage.blank().to_data())):
            for actor in ("alice", "controller"):
                with self.subTest(product=product, actor=actor):
                    result = self.commit_private(
                        "alice",
                        product,
                        "create",
                        dict(
                            name=f"{actor} {product}",
                            category_id=SAVED_CATEGORY_ID,
                            message=frame,
                            private=True,
                        ),
                    )
                    identity, revision = result["references"][0]
                    if actor == "controller":
                        privacy = self.private_request(
                            product,
                            "set_privacy",
                            dict(identity=identity, revision=revision, private=False),
                        )
                        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                            self.request(actor, "prepare", **privacy)
                    result = self.check_private_command(
                        "alice",
                        product,
                        "set_privacy",
                        dict(identity=identity, revision=revision, private=False),
                    )
                    result = self.commit_private(
                        "alice",
                        product,
                        "set_privacy",
                        dict(identity=identity, revision=result["references"][0][1], private=True),
                    )
                    revision = result["references"][0][1]
                    for command, extras in (
                        ("rename", {"name": f"Renamed {actor} {product}"}),
                        ("move", {"category_id": destination}),
                        ("overwrite", {"message": frame}),
                        ("delete", {}),
                        ("restore", {}),
                        ("delete", {}),
                        ("purge_selected", {}),
                    ):
                        fields = dict(identity=identity, revision=revision, **extras)
                        if command == "purge_selected":
                            fields = dict(
                                identities=[identity],
                                generation=self.generation(),
                                revisions=[revision],
                            )
                        result = self.check_private_command(actor, product, command, fields)
                        if command != "purge_selected":
                            revision = next(
                                rev for key, rev in result["references"] if key == identity
                            )

    def test_board_batch_rejects_a_changed_revision_and_binds_original_for_both_products(self):
        for product, frame in (("Flagship", self.message), ("Note", NoteMessage.blank().to_data())):
            with self.subTest(product=product):
                rows = [
                    self.commit_private(
                        "alice",
                        product,
                        "create",
                        dict(
                            name=f"{product} reviewed {index}",
                            category_id=SAVED_CATEGORY_ID,
                            message=frame,
                            private=True,
                        ),
                    )["references"][0]
                    for index in range(2)
                ]
                generation = self.generation()
                fields = dict(
                    identities=[row[0] for row in rows],
                    generation=generation,
                    revisions=[row[1] for row in rows],
                )
                changed = fields | {"revisions": [rows[0][1], str(int(rows[1][1]) + 1)]}
                rejected = self.private_request(product, "delete_selected", changed)
                with self.assertRaisesRegex(LibraryError, "stale_revision"):
                    self.request("alice", "prepare", **rejected)
                self.assertEqual(self.generation(), generation)
                request = self.private_request(product, "delete_selected", fields)
                approval = self.request("alice", "prepare", **request)
                token = approval["token"]
                with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                    self.request("alice", "execute", **rejected, token=token, confirmed=False)
                self.assertEqual(self.generation(), generation)
                result = self.request("alice", "execute", **request, token=token, confirmed=False)
                self.assertEqual(result["affected"], 2)
                scope = {"product": "Note"} if product == "Note" else {}
                self.assertEqual(self.request("alice", "reconcile", token=token, **scope), result)

    def test_private_rotation_commands_for_both_products_and_authorized_actors(self):
        destination = str(uuid4())
        self.execute(
            "alice",
            "rotation_add_category",
            dict(identity=destination, parent=ROOT_ID, name="Destination"),
        )
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            definition = to_data(
                BoardRotation(
                    tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2))
                )
            )
            for actor in ("alice", "controller"):
                with self.subTest(product=product, actor=actor):
                    saved = dict(
                        identity=str(uuid4()),
                        revision="0",
                        name=f"{actor} {product}",
                        category_id=ROOT_ID,
                        definition=definition,
                        private=True,
                    )
                    result = self.commit_private("alice", product, "rotation_save", saved)
                    identity, revision = result["references"][0]
                    for command, fields in (
                        ("rotation_save", saved | {"name": f"Changed {actor} {product}"}),
                        ("rotation_set_tags", {"tags": ["Private"]}),
                        ("rotation_move", {"category_id": destination}),
                        ("rotation_delete", {}),
                        ("rotation_restore", {}),
                        ("rotation_delete", {}),
                        ("rotation_purge", {}),
                    ):
                        result = self.check_private_command(
                            actor,
                            product,
                            command,
                            fields | dict(identity=identity, revision=revision),
                        )
                        if command != "rotation_purge":
                            revision = result["references"][0][1]

    def test_rotation_save_refuses_mixed_frames_stale_overwrite_and_foreign_private_source(self):
        for product, frame, other in (
            ("Flagship", LogicalMessage.blank(), NoteMessage.blank()),
            ("Note", NoteMessage.blank(), LogicalMessage.blank()),
        ):
            with self.subTest(product=product):
                private = self.commit_private(
                    "alice",
                    product,
                    "create",
                    dict(
                        name="Private source",
                        category_id=SAVED_CATEGORY_ID,
                        message=frame.to_data(),
                        private=True,
                    ),
                )
                definition = to_data(
                    BoardRotation(
                        tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2))
                    )
                )
                draft = dict(
                    identity=str(uuid4()),
                    revision="0",
                    name=f"Original {product} rotation",
                    category_id=ROOT_ID,
                    definition=definition,
                    private=False,
                )
                original = self.commit_private("alice", product, "rotation_save", draft)
                revision = original["references"][0][1]
                mixed = dict(
                    definition,
                    entries=[
                        definition["entries"][0],
                        dict(definition["entries"][1], message=other.to_data()),
                    ],
                )
                foreign_source = dict(
                    definition,
                    entries=[
                        definition["entries"][0],
                        dict(definition["entries"][1], board=private["references"][0][0]),
                    ],
                )
                generation = self.generation()
                for actor, changes, error in (
                    ("alice", {"definition": mixed}, "invalid_rotation"),
                    ("alice", {"revision": "0"}, "stale_revision"),
                    (
                        "bob",
                        {"identity": str(uuid4()), "revision": "0", "definition": foreign_source},
                        "connected_unauthorized",
                    ),
                ):
                    request = self.private_request(
                        product, "rotation_save", draft | {"revision": revision} | changes
                    )
                    with self.assertRaisesRegex(LibraryError, error):
                        self.request(actor, "prepare", **request)
                    self.assertEqual(self.generation(), generation)
