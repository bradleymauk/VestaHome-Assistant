"""Offline provenance and drift controls using synthetic data."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import import_contracts


class ContractDeliveryTests(unittest.TestCase):
    def test_checked_in_baseline_and_generated_values_match(self):
        import_contracts.import_or_check()

    def test_changed_and_missing_contract_bytes_fail_closed(self):
        lock = import_contracts.load_lock()
        contents = {
            path: (import_contracts.ROOT / "contracts" / path).read_bytes()
            for path in import_contracts.PATHS
        }
        first = sorted(contents)[0]
        contents[first] += b" "
        with self.assertRaises(ValueError):
            import_contracts.authenticate(contents, lock)
        del contents[first]
        with self.assertRaises(ValueError):
            import_contracts.authenticate(contents, lock)

    def test_invalid_revision_hash_source_and_path_fail_closed(self):
        original = import_contracts.load_lock()
        for mutation in (
            {"revision": "main"},
            {"repository": "https://example.invalid/repo"},
            {"schemaVersion": 2},
            {"files": {"../outside": "a" * 64}},
            {"files": dict.fromkeys(import_contracts.PATHS, "invalid")},
        ):
            with patch.object(Path, "read_text", return_value=json.dumps(original | mutation)):
                with self.assertRaises(ValueError):
                    import_contracts.load_lock()

    def test_failed_authentication_never_writes(self):
        result = type("Result", (), {"returncode": 0, "stdout": b"synthetic wrong source"})()
        with patch.object(import_contracts.subprocess, "run", return_value=result):
            with patch.object(Path, "write_bytes") as write:
                with self.assertRaises(ValueError):
                    import_contracts.import_or_check(Path("synthetic"))
                write.assert_not_called()

    def test_generation_is_deterministic_and_contains_no_native_mapping(self):
        contents = {
            "spec/message.schema.json": (
                import_contracts.ROOT / "contracts/spec/message.schema.json"
            ).read_bytes()
        }
        generated = import_contracts.generated_values(contents)
        self.assertEqual(generated, import_contracts.generated_values(contents))
        self.assertNotIn(b"nativeCode", generated)
        self.assertEqual(generated, import_contracts.VALUES.read_bytes())
