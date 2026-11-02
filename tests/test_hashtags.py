"""Pure tag vectors and author-role decisions; no HA, devices or secrets."""

import json
import unittest
from dataclasses import replace
from pathlib import Path

from custom_components.vestahome.domain.connected_access import Principal, Resource, evaluate
from custom_components.vestahome.domain.connected_ownership import Ownership
from custom_components.vestahome.domain.hashtags import (
    HashtagError,
    HashtagSet,
    can_edit,
    can_view,
    edit_access,
    matches,
)

VECTORS = json.loads(
    (
        Path(__file__).resolve().parents[1] / "contracts/spec/test-vectors/library-hashtags-v1.json"
    ).read_text(encoding="utf-8")
)
GROUP = "11111111-1111-4111-8111-111111111111"


class HashtagTests(unittest.TestCase):
    def test_shared_normalization_and_key_vectors(self):
        for value in VECTORS["valid"]:
            with self.subTest(value=value):
                tags = HashtagSet(value["input"])
                self.assertEqual(list(tags.display), value["display"])
                self.assertEqual([tag.key for tag in tags.tags], value["keys"])
                self.assertEqual(tags, HashtagSet.from_json(tags.to_json()))
                self.assertNotIn("Straße", repr(tags))

    def test_exact_scalar_and_distinct_key_bounds(self):
        boundary = "𐐀" * 64
        self.assertEqual(len(HashtagSet([boundary]).tags), 1)
        with self.assertRaises(HashtagError):
            HashtagSet([boundary + "A"])
        self.assertEqual(len(HashtagSet(["A", "b", "c", "d", "e", "a"]).tags), 5)
        for value in VECTORS["invalid"]:
            with self.assertRaises(HashtagError):
                HashtagSet(value)
        for text in ("null", "{}", "[1]", "[null]", '["x",]', '[["x"]]'):
            with self.assertRaises(HashtagError):
                HashtagSet.from_json(text)

    def test_query_and_captured_values_are_independent(self):
        values = ["Food", "Drinks"]
        captured = HashtagSet(values)
        values[0] = "replaced"
        self.assertTrue(matches(captured, HashtagSet(["food", "other"]), False))
        self.assertFalse(matches(captured, HashtagSet(["food", "other"]), True))
        self.assertFalse(matches(captured, HashtagSet(["foo"]), False))
        self.assertTrue(matches(captured, HashtagSet(), True))
        self.assertTrue(matches(captured, HashtagSet(), False))

    def test_shared_permissions_reuse_content_edit_roles_and_confirmation(self):
        for value in VECTORS["permissions"]:
            source = Ownership(
                value["owner"],
                "synthetic" if value["owner"] else None,
                value["private"],
                "33333333-3333-4333-8333-333333333333",
            )
            for index, role in enumerate(("User", "Owner", "Admin")):
                principal = Principal(GROUP, role)
                self.assertEqual(
                    can_view(principal, source, bundled=value["bundled"], deleted=value["deleted"]),
                    value["view"][index],
                )
                self.assertEqual(
                    can_edit(principal, source, bundled=value["bundled"], deleted=value["deleted"]),
                    value["edit"][index],
                )
                self.assertFalse(can_edit(replace(principal, available=False), source))
                expected = (
                    "Denied"
                    if value["bundled"]
                    else evaluate(
                        principal,
                        "Overwrite",
                        Resource(
                            "LibraryItem", source.owner_group, source.private, value["deleted"]
                        ),
                    )
                )
                self.assertEqual(
                    edit_access(
                        principal, source, bundled=value["bundled"], deleted=value["deleted"]
                    ),
                    expected,
                )
