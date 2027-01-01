"""Exercise owner deployment with only disposable code and filesystem fixtures."""

import errno
import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome import discovery
from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.target_roster import capture_roster
from tools import install_release_bundle as installer
from tools.build_release_bundle import PREFIX, bundle_bytes


class InstallReleaseBundleTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.target = self.root / "config/custom_components/vestahome"
        self.target.mkdir(parents=True)
        self.evidence = self.root / "evidence"
        self.manifest = self.root / "manifest.json"
        (self.target / "manifest.json").write_bytes(b"same")
        (self.target / "a.py").write_bytes(b"previous")
        self.write_bundle()

    def write_bundle(self, **additional):
        contents = {"manifest.json": b"same", "a.py": b"updated", "b.py": b"new"}
        contents.update(additional)
        payload, hashes = bundle_bytes({PREFIX + name: data for name, data in contents.items()})
        commit = "a" * 40
        archive = f"vestahome-{commit}.zip"
        (self.root / archive).write_bytes(payload)
        self.manifest.write_text(
            json.dumps(
                {
                    "sourceCommit": commit,
                    "validationRun": 1,
                    "channel": "development-code-only",
                    "archive": archive,
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "files": hashes,
                }
            ),
            encoding="utf-8",
        )

    def deploy(self, *, apply=False, reviewed=None):
        return installer.deployment(
            self.manifest, self.target, self.evidence, apply=apply, reviewed=reviewed
        )

    def test_dry_run_and_delta_install(self):
        plan = self.deploy()
        self.assertFalse(self.evidence.exists())
        self.assertEqual((self.target / "a.py").read_bytes(), b"previous")
        self.assertEqual(set(plan["changes"]), {"a.py", "b.py"})
        self.assertEqual(plan["transferBytes"], 10)
        self.assertEqual(plan["largestTemporaryBytes"], 7)
        self.deploy(apply=True)
        self.assertEqual((self.target / "a.py").read_bytes(), b"updated")
        self.assertEqual((self.target / "b.py").read_bytes(), b"new")
        self.assertEqual((self.evidence / "backup/a.py").read_bytes(), b"previous")
        self.assertEqual(list(self.target.glob(".vestahome-install-*")), [])
        self.assertEqual(self.deploy()["changes"], {})

    def test_share_full_preserves_original_and_rolls_back_prior_replacement(self):
        copy = installer.shutil.copyfileobj

        def fail_second_share_write(source, destination, length):
            if getattr(source, "name", "") == PREFIX + "b.py":
                destination.write(b"partial")
                raise OSError(errno.ENOSPC, "synthetic SMB limit")
            return copy(source, destination, length)

        with (
            patch.object(installer.shutil, "copyfileobj", side_effect=fail_second_share_write),
            self.assertRaisesRegex(RuntimeError, "synthetic SMB limit"),
        ):
            self.deploy(apply=True)
        self.assertEqual((self.target / "a.py").read_bytes(), b"previous")
        self.assertFalse((self.target / "b.py").exists())
        self.assertEqual(list(self.target.glob(".vestahome-install-*")), [])

    def test_invalid_bundle_does_not_touch_installation(self):
        self.write_bundle(**{"A.py": b"collision"})
        with self.assertRaisesRegex(ValueError, "collide"):
            self.deploy(apply=True)
        self.assertFalse(self.evidence.exists())
        self.assertEqual((self.target / "a.py").read_bytes(), b"previous")

    def test_review_catches_stale_baseline_pending_transfer_and_changed_bundle(self):
        reviewed = self.deploy()
        for name in ("retired.py", ".vestahome-install-123.tmp", "a.py", "b.py"):
            with self.subTest(name=name):
                path = self.target / name
                path.write_bytes(b"other")
                with self.assertRaises(ValueError):
                    self.deploy(apply=True, reviewed=reviewed)
                self.assertFalse(self.evidence.exists())
                self.assertEqual(path.read_bytes(), b"other")
                path.unlink()
                (self.target / "a.py").write_bytes(b"previous")
        self.write_bundle(**{"manifest.json": b"replacement"})
        with self.assertRaisesRegex(ValueError, "reviewed"):
            self.deploy(apply=True, reviewed=reviewed)
        self.assertFalse(self.evidence.exists())

    def test_extra_file_during_reviewed_apply_is_preserved_and_our_delta_reversed(self):
        replace = installer.os.replace
        extra = self.target / "retired.py"

        def concurrent_write(source, target):
            replace(source, target)
            if target.name == "b.py":
                extra.write_bytes(b"concurrent")

        reviewed = self.deploy()
        with (
            patch.object(installer.os, "replace", side_effect=concurrent_write),
            self.assertRaisesRegex(RuntimeError, "Unexpected runtime file"),
        ):
            self.deploy(apply=True, reviewed=reviewed)
        self.assertEqual(extra.read_bytes(), b"concurrent")
        self.assertFalse((self.target / "b.py").exists())
        self.assertEqual((self.target / "a.py").read_bytes(), b"previous")

    def test_lost_rename_reply_and_first_readback_restore_new_and_changed_files(self):
        replace = installer.os.replace
        digest = installer.file_hash
        uncertain = False

        def lose_reply(source, target):
            nonlocal uncertain
            replace(source, target)
            if target.name == "b.py":
                uncertain = True
                raise OSError("lost rename reply")

        def lose_readback(path):
            nonlocal uncertain
            if uncertain and path.name == "b.py":
                uncertain = False
                raise OSError("lost readback")
            return digest(path)

        with (
            patch.object(installer.os, "replace", side_effect=lose_reply),
            patch.object(installer, "file_hash", side_effect=lose_readback),
            self.assertRaisesRegex(RuntimeError, r"lost readback.*Rollback failures: \[\]"),
        ):
            self.deploy(apply=True)
        self.assertFalse((self.target / "b.py").exists())
        self.assertEqual((self.target / "a.py").read_bytes(), b"previous")

    def test_disposable_rehearsal_stops_at_incompatible_snapshot_or_failed_health(self):
        # Exercise the operator boundaries offline. The file installer itself
        # must never open a live database, call Core or retry a restart.
        path = self.root / "publication.sqlite3"
        state = HistoryRepository(path).create()
        reviewed = self.deploy()
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute(f"PRAGMA user_version={state.schema_version - 1}")
        before = installer.file_hash(path)
        with self.assertRaisesRegex(HistoryError, "unsupported_history_schema"):
            HistoryRepository(path).validate_startup()
            self.deploy(apply=True, reviewed=reviewed)
        self.assertFalse(self.evidence.exists())
        self.assertEqual(installer.file_hash(path), before)

        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute(f"PRAGMA user_version={state.schema_version}")
        self.assertEqual(HistoryRepository(path).validate_startup(), state)
        before = installer.file_hash(path)
        (self.target / "__pycache__").mkdir()
        self.deploy(apply=True, reviewed=reviewed)
        self.assertFalse(self.deploy()["changes"])
        # A valid marker is insufficient when one of the expected boards is missing.
        self.assertTrue(discovery.matches(discovery.RESPONSE))
        binding = SimpleNamespace(native={"a": "first", "b": "second"}, available={"a"})
        roster = capture_roster(None, binding, profiles={"a": {}, "b": {"device_type": "Note"}})
        self.assertEqual(roster.target("a").product, "Flagship")
        with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
            roster.target("b")
        plan = json.loads((self.evidence / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual(plan["archiveSha256"], reviewed["archiveSha256"])
        self.assertEqual(installer.restore_files(self.target, self.evidence, plan["changes"]), [])
        self.assertEqual(self.deploy(reviewed=reviewed)["changes"], reviewed["changes"])
        self.assertEqual(installer.file_hash(path), before)
        self.assertEqual(HistoryRepository(path).validate_startup(), state)

    def test_rollback_refuses_concurrent_update_and_corrupt_backup(self):
        changes = self.deploy(apply=True)["changes"]
        (self.target / "b.py").write_bytes(b"concurrent")
        (self.evidence / "backup/a.py").write_bytes(b"wrong")
        failures = installer.restore_files(self.target, self.evidence, changes)
        self.assertCountEqual(failures, ["a.py", "b.py"])
        self.assertEqual((self.target / "a.py").read_bytes(), b"updated")
        self.assertEqual((self.target / "b.py").read_bytes(), b"concurrent")
