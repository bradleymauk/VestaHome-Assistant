"""Exercise the offline promotion boundary without changing any real snapshot."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

from tools import import_reviewed_contracts as importer


class ReviewedContractsTests(unittest.TestCase):
    def setUp(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(temporary)
        self.files = {}
        pins = importer.check_snapshots()
        self.assertEqual(
            {"owned-merge-contracts.lock.json": 4, "rotation-contracts.lock.json": 5},
            {lock.name: len(pin["files"]) for lock, pin in pins.items()},
        )
        self.names = [name for pin in pins.values() for name in pin["files"]]
        for lock, pin in pins.items():
            for path in [lock, *(importer.ROOT / "contracts" / name for name in pin["files"])]:
                copy = self.root / path.relative_to(importer.ROOT)
                copy.parent.mkdir(parents=True, exist_ok=True)
                self.files[copy] = path.read_bytes()
                copy.write_bytes(self.files[copy])
        self.enterContext(patch.object(importer, "ROOT", self.root))

    def test_missing_last_blob_and_invalid_source_leave_all_files_unchanged(self):
        with self.assertRaises(ValueError):
            importer.refresh(self.root, "HEAD")
        with (
            patch.object(importer, "require_commit"),
            patch.object(
                importer,
                "git_blob",
                side_effect=[b"changed"] * (len(self.names) - 1) + [ValueError()],
            ),
            self.assertRaises(ValueError),
        ):
            importer.refresh(self.root, "a" * 40)
        self.assertEqual(self.files, {path: path.read_bytes() for path in self.files})

    def test_both_groups_use_one_commit_and_reject_partial_or_damaged_evidence(self):
        revision = "a" * 40
        changed = {"spec/owned-merge-v1.json", "spec/connected-rotation-execution-v1.md"}
        self.assertTrue(changed.issubset(self.names))

        def blob(_source, _commit, name):
            if name in changed:
                return f"reviewed {name}\r\n".encode()
            return self.files[self.root / "contracts" / name]

        with (
            patch.object(importer, "require_commit") as verify,
            patch.object(importer, "git_blob", side_effect=blob) as read,
            patch("builtins.print") as reported,
        ):
            importer.refresh(self.root, revision)
            pins = importer.check_snapshots()
            verify.assert_called_once_with(self.root, revision)
            self.assertCountEqual(
                read.call_args_list, [call(self.root, revision, name) for name in self.names]
            )
            self.assertCountEqual(
                reported.call_args_list,
                [call(f"contracts/{name}") for name in changed]
                + [call(f"contracts/locks/{lock.name}") for lock in pins],
            )
            with patch.object(Path, "write_bytes", side_effect=AssertionError("Redundant write")):
                importer.refresh(self.root, revision)
        for name in changed:
            self.assertEqual(
                (self.root / "contracts" / name).read_bytes(), f"reviewed {name}\n".encode()
            )
        self.assertEqual([revision, revision], [pin["revision"] for pin in pins.values()])
        lock, pin = next(iter(pins.items()))
        lock.write_text(json.dumps(pin | {"revision": "b" * 40}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            importer.check_snapshots()
        pin["files"].popitem()
        lock.write_text(json.dumps(pin), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid"):
            importer.check_snapshots()
        lock.write_bytes(self.files[lock])
        with self.assertRaisesRegex(ValueError, "Contract mismatch"):
            importer.check_snapshots()
