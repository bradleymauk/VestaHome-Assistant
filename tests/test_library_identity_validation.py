"""Canonical identities remain fresh validation, with no duplicate parse or cache."""

import unittest
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.domain import library


class LibraryIdentityValidationTests(unittest.TestCase):
    def test_each_valid_identity_is_parsed_once_and_not_cached(self):
        value = str(UUID(int=0xABCDEF))
        with patch.object(library, "UUID", wraps=UUID) as parse:
            self.assertEqual(library._identity(value), value)
            self.assertEqual(library._identity(value), value)
            self.assertEqual(parse.call_count, 2)

    def test_rejection_matches_original_canonical_nonempty_uuid_contract(self):
        canonical = str(UUID(int=0xABCDEF))

        class StringSubclass(str):
            pass

        values = (
            None,
            True,
            0,
            1.0,
            {},
            [],
            UUID(int=1),
            "",
            "invalid",
            str(UUID(int=0)),
            canonical.upper(),
            canonical.replace("-", ""),
            "{" + canonical + "}",
            " " + canonical,
            canonical + " ",
            StringSubclass(canonical),
        )
        for value in values:
            with self.subTest(kind=type(value).__name__):
                with self.assertRaisesRegex(library.LibraryError, "^invalid_identity$"):
                    library._identity(value)
