"""Offline release proof, archive boundaries and exhaustive shard regressions."""

import copy
import io
import unittest
import zipfile

from tools.build_release_bundle import bundle_bytes, verify_validation
from tools.validate import partition_suite
from tools.verify_foundation_shards import verify


class DeliveryAutomationTests(unittest.TestCase):
    def test_release_requires_full_successful_same_repository_main_push(self):
        commit = "a" * 40
        run = {
            "id": 123,
            "head_sha": commit,
            "head_branch": "main",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            "path": ".github/workflows/validation.yml",
            "repository": {"full_name": "bradleymauk/VestaHome-Assistant"},
            "head_repository": {"full_name": "bradleymauk/VestaHome-Assistant"},
        }
        verify_validation(run, commit)
        with self.assertRaises(ValueError):
            verify_validation(None, commit)
        for key, value in (
            ("head_sha", "b" * 40),
            ("conclusion", "failure"),
            ("status", "in_progress"),
            ("event", "pull_request"),
            ("event", "workflow_dispatch"),
            ("head_branch", "feature"),
            ("path", ".github/workflows/focused.yml"),
            ("head_repository", {"full_name": "other/fork"}),
        ):
            with self.subTest(field=key, value=value), self.assertRaises(ValueError):
                verify_validation({**run, key: value}, commit)

    def test_code_archive_is_deterministic_and_rejects_data_or_traversal(self):
        files = {"custom_components/vestahome/manifest.json": b"{}"}
        first, hashes = bundle_bytes(files)
        self.assertEqual(bundle_bytes(files), (first, hashes))
        with zipfile.ZipFile(io.BytesIO(first)) as archive:
            self.assertEqual(archive.read(next(iter(files))), b"{}")
        for name in (
            "custom_components/vestahome/../secrets.yaml",
            "custom_components/vestahome/.storage/private",
            "custom_components/vestahome/__pycache__/private.pyc",
            "secrets.yaml",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                bundle_bytes({**files, name: b"private"})

    def test_module_shards_are_disjoint_and_complete(self):
        cases = [
            type(f"Case{index}", (unittest.TestCase,), {"__module__": f"m{index}"})
            for index in range(20)
        ]
        selected = []
        for index in (1, 2):
            suite = unittest.TestSuite(case() for case in cases)
            _, inventory, part = partition_suite(suite, index, 2)
            selected.extend(part)
        self.assertEqual(sorted(selected), inventory)
        self.assertEqual(len(selected), len(set(selected)))
        with self.assertRaises(ValueError):
            partition_suite(unittest.TestSuite(), 0, 2)

    def test_shard_verification_rejects_partial_duplicate_and_failed_evidence(self):
        reports = [
            {
                "platform": system,
                "index": index,
                "count": 2,
                "inventory": ["a", "b"],
                "selected": [name],
                "executed": 1,
                "passed": True,
            }
            for system in ("Linux", "Windows")
            for index, name in ((1, "a"), (2, "b"))
        ]
        verify(reports)
        for field, value in (
            ("selected", ["a"]),
            ("passed", False),
            ("executed", 0),
            ("inventory", ["a", "b", "c"]),
        ):
            changed = copy.deepcopy(reports)
            changed[1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify(changed)
        with self.assertRaises(ValueError):
            verify(reports[:-1])
