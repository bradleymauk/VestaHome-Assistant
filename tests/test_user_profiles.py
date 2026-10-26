"""Private actor metadata uses temporary files and never real HA/device state."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.user_profiles import ProfileError, UserProfiles, normalize_name


class UserProfilesTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "profiles.json"
        self.profiles = UserProfiles(self.path)

    def test_rename_resolves_old_actions_without_reattributing_other_actors(self):
        self.assertEqual(self.profiles.request("one", "read"), {"name": ""})
        self.assertFalse(self.path.exists())
        self.profiles.request("one", "save", "  Alex  ")
        self.profiles.record("one", "save", "board:1")
        self.profiles.request("two", "save", "Taylor")
        self.profiles.record("two", "save", "board:1")
        self.profiles.request("one", "save", "Sam")
        restarted = UserProfiles(self.path)
        self.assertEqual(restarted.resolve("save", "board:1"), "Sam")
        self.assertEqual(restarted.request("two", "read"), {"name": "Taylor"})
        self.assertEqual(restarted.resolve("save", "legacy"), "")

    def test_failed_replace_preserves_original_and_cleans_temporary(self):
        self.profiles.request("one", "save", "Alex")
        original = self.path.read_bytes()
        with patch(
            "custom_components.vestahome.user_profiles.os.replace", side_effect=OSError("private")
        ):
            with self.assertRaisesRegex(ProfileError, "^profile_unavailable$"):
                self.profiles.request("one", "save", "Sam")
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_invalid_names_are_rejected_without_creation(self):
        for value in (None, "", "  ", "Bad\nName", "a" * 101, "Bad\x7fName"):
            with self.subTest(value=repr(value)), self.assertRaises(ProfileError):
                normalize_name(value)
        self.assertFalse(self.path.exists())

    def test_corrupt_and_future_documents_are_preserved_and_never_reset(self):
        documents = [
            "not json",
            '{"version":1,"version":1,"names":{},"actions":{}}',
            json.dumps({"version": 2, "names": {}, "actions": {}}),
            json.dumps({"version": True, "names": {}, "actions": {}}),
            json.dumps({"version": 1, "names": {}, "actions": {"x": "missing"}}),
        ]
        for document in documents:
            self.path.write_text(document, encoding="utf-8")
            with self.assertRaises(ProfileError):
                self.profiles.request("one", "save", "Alex")
            self.assertEqual(self.path.read_text(encoding="utf-8"), document)
