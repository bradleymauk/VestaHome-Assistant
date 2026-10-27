"""Author display never treats content or the viewing administrator as attribution."""

import json
import unittest
from types import SimpleNamespace

from custom_components.vestahome.author_presentation import present


class AuthorPresentationTests(unittest.TestCase):
    def test_known_creator_fixed_name_unknown_keeps_no_name(self):
        store = SimpleNamespace(snapshot=lambda: (("library", "create", "record:one:1", "admin"),))
        response = json.loads(
            present(
                json.dumps(dict(collection_id="library", entries=[dict(id="one"), dict(id="two")])),
                store,
            )
        )
        self.assertEqual(response["entries"][0]["author"], "VestaHome Assistant")
        self.assertIsNone(response["entries"][1]["author"])

    def test_rename_does_not_invent_creator_and_foreign_scope_is_ignored(self):
        store = SimpleNamespace(
            snapshot=lambda: (
                ("library", "rename", "record:one:2", "admin"),
                ("other", "create", "record:one:1", "admin"),
            )
        )
        value = json.loads(
            present(json.dumps(dict(collection_id="library", entries=[dict(id="one")])), store)
        )
        self.assertIsNone(value["entries"][0]["author"])

    def test_scheduled_and_published_authors_use_retained_reference(self):
        for action in ("publish", "schedule_creator"):
            with self.subTest(action=action):
                store = SimpleNamespace(
                    snapshot=lambda action=action: (("store", action, "one", "admin"),)
                )
                value = json.loads(
                    present(json.dumps(dict(store_id="store", entry=dict(id="one"))), store)
                )
                self.assertEqual(value["entry"]["author"], "VestaHome Assistant")
