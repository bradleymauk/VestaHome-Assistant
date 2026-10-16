"""Private translation checked against the pinned contract, never a board."""

import json
import unittest
from pathlib import Path

from custom_components.vestahome._protocol import decode_message, encode_message
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import (
    BoardTypeMismatch,
    InvalidPublishMessage,
    InvalidTransition,
    LocalApiError,
)
from tools import import_contracts


def matrix(code=0, rows=6, columns=22):
    return [[code] * columns for _ in range(rows)]


class ProtocolTests(unittest.TestCase):
    def test_all_supported_logical_values_encode_against_authenticated_contract(self):
        contract = json.loads(
            (import_contracts.ROOT / "contracts/spec/bit-values.json").read_bytes()
        )
        for value in contract["values"]:
            if value["localApiSupported"]:
                with self.subTest(value=value["name"]):
                    message = LogicalMessage(tuple((value["name"],) * 22 for _ in range(6)))
                    payload = encode_message(message)
                    self.assertEqual(json.loads(payload), matrix(value["nativeCode"]))
                    self.assertEqual(decode_message(payload), message)
                    self.assertLess(len(payload), 1024)

    def test_publish_rejects_unsupported_logical_values_and_non_messages(self):
        for value in ("Heart", "Filled"):
            with self.subTest(value=value), self.assertRaises(InvalidPublishMessage):
                encode_message(LogicalMessage(tuple((value,) * 22 for _ in range(6))))
        for value in (None, [], [[0] * 22 for _ in range(6)], "private-message"):
            with self.subTest(value=value), self.assertRaises(InvalidPublishMessage) as caught:
                encode_message(value)
            self.assertEqual(str(caught.exception), "invalid_publish_message")

    def test_transition_payloads_and_zero_interval_omission(self):
        message = LogicalMessage.blank()
        for strategy in (
            "column",
            "reverse-column",
            "edges-to-center",
            "row",
            "diagonal",
            "random",
        ):
            with self.subTest(strategy=strategy):
                self.assertEqual(
                    json.loads(
                        encode_message(message, strategy=strategy, step_interval_ms=20, step_size=2)
                    ),
                    {
                        "characters": matrix(),
                        "strategy": strategy,
                        "step_interval_ms": 20,
                        "step_size": 2,
                    },
                )
        self.assertEqual(
            json.loads(encode_message(message, strategy="row", step_interval_ms=0)),
            {"characters": matrix(), "strategy": "row"},
        )
        self.assertEqual(json.loads(encode_message(message)), matrix())

    def test_transition_input_limits_fail_without_echoing_payload(self):
        invalid = [
            {"strategy": "PRIVATE"},
            {"strategy": []},
            {"step_size": 1},
            {"step_interval_ms": 0},
            {"strategy": "row", "step_size": 0},
        ]
        for key in ("step_interval_ms", "step_size"):
            invalid.extend({"strategy": "row", key: value} for value in (-1, True, 1.5, "2", 2**31))
        for options in invalid:
            with self.subTest(options=options), self.assertRaises(InvalidTransition) as caught:
                encode_message(LogicalMessage.blank(), **options)
            self.assertEqual(str(caught.exception), "invalid_transition")

    def test_every_supported_contract_value_decodes_to_logical_name(self):
        contract = json.loads(
            (import_contracts.ROOT / "contracts/spec/bit-values.json").read_bytes()
        )
        for value in contract["values"]:
            if value["localApiSupported"]:
                with self.subTest(value=value["name"]):
                    result = decode_message(json.dumps(matrix(value["nativeCode"])).encode())
                    self.assertEqual(
                        result, LogicalMessage(tuple((value["name"],) * 22 for _ in range(6)))
                    )

    def test_private_mapping_is_generated_and_not_mutable(self):
        contents = {
            path: (import_contracts.ROOT / "contracts" / path).read_bytes()
            for path in import_contracts.PATHS
        }
        self.assertEqual(
            import_contracts.generated_native_values(contents),
            import_contracts.NATIVE_VALUES.read_bytes(),
        )
        from custom_components.vestahome._native_values import NATIVE_VALUES

        with self.assertRaises(TypeError):
            NATIVE_VALUES[0] = "A"

    def test_invalid_values_and_geometry_fail_without_echoing_content(self):
        bad = [
            None,
            {},
            [],
            matrix(rows=3),
            matrix(columns=23),
            matrix(71),
            matrix(43),
            matrix(-1),
            matrix(True),
            matrix(0.0),
            matrix("0"),
            matrix(999),
            matrix(rows=3, columns=15, code=71),
        ]
        for value in bad:
            with self.subTest(value=value):
                with self.assertRaises(LocalApiError) as caught:
                    decode_message(json.dumps(value).encode())
                self.assertNotIn("synthetic-private", str(caught.exception))
                self.assertEqual(caught.exception.code, "invalid_response")
        for payload in (b"synthetic-private", b"\xff", b"[[NaN]]", b"[" * 2000, b" " * 16385):
            with self.assertRaises(LocalApiError):
                decode_message(payload)

    def test_complete_note_is_actionable_mismatch_not_flagship(self):
        with self.assertRaises(BoardTypeMismatch):
            decode_message(json.dumps(matrix(rows=3, columns=15)).encode())

    def test_manifest_and_english_errors_cover_flow_codes(self):
        root = Path(__file__).resolve().parents[1] / "custom_components/vestahome"
        strings = json.loads((root / "strings.json").read_bytes())
        self.assertEqual(strings, json.loads((root / "translations/en.json").read_bytes()))
        manifest = json.loads((root / "manifest.json").read_bytes())
        self.assertEqual(manifest["domain"], "vestahome")
        self.assertTrue(manifest["config_flow"])
        self.assertEqual(manifest["requirements"], [])
        self.assertEqual(
            set(strings["config"]["error"]),
            {
                "invalid_origin",
                "invalid_key",
                "invalid_auth",
                "cannot_connect",
                "invalid_response",
                "board_type_mismatch",
            },
        )
