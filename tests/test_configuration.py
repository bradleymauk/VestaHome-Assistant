"""Pure configuration admission checks; no DNS, HTTP, keys or persistence."""

import unittest
from dataclasses import FrozenInstanceError

from custom_components.vestahome.domain.configuration import (
    ConnectionDraft,
    InvalidCredential,
    InvalidOrigin,
    normalize_origin,
)


class ConfigurationTests(unittest.TestCase):
    def test_valid_explicit_origins_are_normalized_without_changing_ports(self):
        for original, expected in (
            (" HTTP://Vestaboard.local:7000/ ", "http://vestaboard.local:7000"),
            ("http://vestaboard-2.local:7000", "http://vestaboard-2.local:7000"),
            ("http://192.0.2.10:7000/", "http://192.0.2.10:7000"),
            ("http://board:80", "http://board:80"),
            ("http://board", "http://board"),
            ("http://board.local.", "http://board.local."),
        ):
            with self.subTest(origin=original):
                self.assertEqual(normalize_origin(original), expected)

    def test_unsafe_or_unsupported_origins_fail_closed(self):
        for origin in (
            None,
            "",
            " ",
            "board.local:7000",
            "https://board",
            "ftp://board",
            "http://user:synthetic@board",
            "http://@board",
            "http://board/path",
            "http://board?",
            "http://board#",
            "http://board?key=synthetic",
            "http://[::1]:7000",
            "http://[broken",
            "http://board:0",
            "http://board:65536",
            "http://board:",
            "http://board:abc",
            "http://999.0.0.1",
            "http://127.1",
            "http://-board",
            "http://board..local",
            "http://board_1",
            "http://böard.local",
            "http://board\\path",
            "http://board\n",
            "http://bo\tard",
            "http://bo ard",
            "http://" + "a" * 64 + ".local",
            "http://" + "a" * 2048,
        ):
            with self.subTest(origin=origin):
                with self.assertRaises(InvalidOrigin):
                    normalize_origin(origin)

    def test_key_is_opaque_but_cannot_inject_header_content(self):
        for key in (None, "", " ", "a b", "key\r\nInjected: value", "key\t", "clé", "x" * 4097):
            with self.assertRaises(InvalidCredential):
                ConnectionDraft("http://board.local:7000", key)
        # No speculative fixed length, hex or UUID restriction.
        for key in ("synthetic", "synthetic+/=-_."):
            draft = ConnectionDraft("http://board.local:7000", key)
            self.assertEqual(draft.api_key, key)

    def test_draft_is_immutable_and_does_not_advertise_verification(self):
        draft = ConnectionDraft("http://BOARD.local:7000/", "synthetic-key")
        self.assertEqual(draft.origin, "http://board.local:7000")
        with self.assertRaises(FrozenInstanceError):
            draft.origin = "http://other.local"
        self.assertFalse(hasattr(draft, "verified"))

    def test_representations_and_errors_do_not_echo_secrets_or_origins(self):
        draft = ConnectionDraft("http://private-board.local:7000", "synthetic-secret")
        self.assertEqual(str(draft), "ConnectionDraft(<redacted>)")
        self.assertEqual(repr(draft), str(draft))
        for error in (InvalidOrigin(), InvalidCredential()):
            self.assertNotIn("private-board", str(error))
            self.assertNotIn("synthetic-secret", str(error))
            self.assertEqual(error.category, "validation")
