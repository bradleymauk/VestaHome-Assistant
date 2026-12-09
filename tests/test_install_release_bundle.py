"""Exercise owner deployment with only disposable code and filesystem fixtures."""

import errno
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def deploy(self, *, apply=False):
        return installer.deployment(self.manifest, self.target, self.evidence, apply=apply)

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
