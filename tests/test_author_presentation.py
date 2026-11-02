"""Author display never treats content or the viewing administrator as attribution."""

import json
import unittest
from types import SimpleNamespace

from custom_components.vestahome.author_presentation import present
from custom_components.vestahome.publication_author import computer_actor, resolve


class AuthorPresentationTests(unittest.TestCase):
    def test_routed_publisher_uses_current_linked_name_accent_and_never_assistant_fallback(self):
        value = dict(
            computers={"alice": dict(group="old"), "laptop": dict(group="current")},
            aliases={"old": "current"},
            groups={"current": "User"},
            customizations={"current": dict(name="Alice", accent="#FF9900")},
        )
        store = SimpleNamespace(
            snapshot=lambda: (("history", "publish", "one", computer_actor("alice")),)
        )

        def read():
            return json.loads(
                present(
                    json.dumps(dict(store_id="history", entries=[dict(id="one")])),
                    store,
                    resolve_actor=lambda actor: resolve(actor, value),
                )
            )["entries"][0]

        self.assertEqual(read(), dict(id="one", author="Alice", author_accent="#FF9900"))
        value["customizations"]["current"].update(name="Alice Updated", accent="#00AAFF")
        self.assertEqual(read(), dict(id="one", author="Alice Updated", author_accent="#00AAFF"))
        self.assertEqual(resolve(computer_actor("laptop"), value)["name"], "Alice Updated")
        del value["computers"]["alice"]
        self.assertEqual(read(), dict(id="one", author=None, author_accent=None))
        self.assertEqual(resolve("ha_admin", value), dict(name="VestaHome Assistant", accent=None))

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
