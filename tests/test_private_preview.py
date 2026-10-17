"""Private preview packaging uses synthetic sources and no HA/network access."""

import hashlib
import io
import json
import unittest
import zipfile
from unittest.mock import patch

from tools import build_private_preview as builder


def synthetic_sources():
    sources = {
        "custom_components/vestahome/manifest.json": b'{"version":"0.0.1"}',
        "custom_components/vestahome/__init__.py": b"# Synthetic product source.\n",
        "docs/PRIVATE_PREVIEW.md": b"Synthetic private-preview instructions.\n",
        "tests_frontend/review.html": b"__PREVIEW_VERSION__ <script>const data=__TYPING_METADATA__;</script>",
        "secrets.yaml": b"must-not-be-packaged",
        "artifacts/private.txt": b"must-not-be-packaged",
    }
    sources.update(
        {
            "custom_components/vestahome/frontend/" + name: b"// Synthetic module\n"
            for name in builder.MODULES
        }
    )
    return sources


class PrivatePreviewTests(unittest.TestCase):
    def test_real_demo_stays_relative_labeled_and_without_api_connections(self):
        template = (builder.ROOT / "tests_frontend/review.html").read_text(encoding="utf-8")
        for required in (
            "DEMO ONLY",
            "connect-src 'none'",
            "import './index.js'",
            "simulated sends · nothing delivered",
            "event.preventDefault()",
        ):
            self.assertIn(required, template)
        self.assertNotIn("import '/index.js'", template)

    def test_deterministic_identity_hashes_and_only_explicit_package_content(self):
        sources = synthetic_sources()
        payload = builder.package_bytes(sources, "a" * 40, {"glyph": "<"})
        self.assertEqual(payload, builder.package_bytes(sources, "a" * 40, {"glyph": "<"}))
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            self.assertNotIn("secrets.yaml", archive.namelist())
            self.assertNotIn("artifacts/private.txt", archive.namelist())
            manifest = json.loads(archive.read("PRIVATE_PREVIEW.json"))
            self.assertEqual(manifest["sourceCommit"], "a" * 40)
            self.assertFalse(manifest["demoUsesRealHA"])
            self.assertEqual(
                set(manifest["files"]), set(archive.namelist()) - {"PRIVATE_PREVIEW.json"}
            )
            for name, digest in manifest["files"].items():
                self.assertEqual(digest, hashlib.sha256(archive.read(name)).hexdigest())
            page = archive.read("www/vestahome-preview/index.html").decode()
            self.assertNotIn("__TYPING_METADATA__", page)
            self.assertIn("a" * 12, page)
            self.assertIn("\\u003c", page)

    def test_bad_identity_traversal_and_unexpected_runtime_files_fail(self):
        with self.assertRaises(ValueError):
            builder.package_bytes(synthetic_sources(), "main", {})
        for name in (
            "../outside.py",
            "/outside.py",
            "bad\\path.py",
            "custom_components/vestahome/.env",
        ):
            sources = synthetic_sources() | {name: b"not admissible"}
            with self.subTest(name=name), self.assertRaises(ValueError):
                builder.package_bytes(sources, "a" * 40, {})

    def test_demo_versions_the_entire_module_graph_without_changing_installed_assets(self):
        sources = synthetic_sources()
        sources["tests_frontend/review.html"] = (
            b"__PREVIEW_VERSION__ __TYPING_METADATA__ <script type='module'>import './index.js';</script>"
        )
        product = b"import { Draft } from './editor.js';\nimport './styles.js';\nimport './shared-labels.js';\n"
        sources["custom_components/vestahome/frontend/index.js"] = product
        sources["custom_components/vestahome/frontend/schedule-review.js"] = (
            b'import "./editor.js";\n'
        )
        revision = "b" * 40
        with zipfile.ZipFile(io.BytesIO(builder.package_bytes(sources, revision, {}))) as archive:
            self.assertEqual(archive.read("custom_components/vestahome/frontend/index.js"), product)
            self.assertIn(
                ("./index.js?v=" + revision).encode(),
                archive.read("www/vestahome-preview/index.html"),
            )
            for name in ("index.js", "schedule-review.js"):
                self.assertIn(
                    ("./editor.js?v=" + revision).encode(),
                    archive.read("www/vestahome-preview/" + name),
                )
            self.assertIn(
                ("./styles.js?v=" + revision).encode(),
                archive.read("www/vestahome-preview/index.js"),
            )
            self.assertIn(
                ("./shared-labels.js?v=" + revision).encode(),
                archive.read("www/vestahome-preview/index.js"),
            )

    def test_missing_module_or_unversioned_template_fails(self):
        sources = synthetic_sources()
        del sources["custom_components/vestahome/frontend/index.js"]
        with self.assertRaises(KeyError):
            builder.package_bytes(sources, "a" * 40, {})
        sources = synthetic_sources()
        sources["tests_frontend/review.html"] = b"Unversioned review"
        with self.assertRaises(ValueError):
            builder.package_bytes(sources, "a" * 40, {})

    def test_pending_tracked_changes_fail_before_package_or_metadata_work(self):
        with (
            patch.object(builder, "git_output", return_value=b" M synthetic.py\n") as git,
            patch.object(builder, "package_bytes") as package,
            patch.object(builder, "typing_metadata") as metadata,
        ):
            with self.assertRaises(ValueError):
                builder.main()
            git.assert_called_once_with("status", "--porcelain", "--untracked-files=no")
            package.assert_not_called()
            metadata.assert_not_called()
