"""Private preview packaging uses synthetic sources and no HA/network access."""

import hashlib
import io
import json
import re
import unittest
import zipfile
from unittest.mock import patch

from tools import build_private_preview as builder


def synthetic_sources():
    sources = {
        "custom_components/vestahome/manifest.json": b'{"version":"0.0.1"}',
        "custom_components/vestahome/__init__.py": b"# Synthetic product source.\n",
        "docs/PRIVATE_PREVIEW.md": b"Synthetic private-preview instructions.\n",
        "tests_frontend/workspace-review.html": b"__PREVIEW_VERSION__ <script>const data=__TYPING_METADATA__;</script>",
        "secrets.yaml": b"must-not-be-packaged",
        "artifacts/private.txt": b"must-not-be-packaged",
    }
    sources.update(
        {builder.review_module_path(name): b"// Synthetic module\n" for name in builder.MODULES}
    )
    return sources


class PublishActionPackageTests(unittest.TestCase):
    def test_only_the_fixed_service_description_is_added_to_package_admission(self):
        sources = synthetic_sources()
        sources["custom_components/vestahome/services.yaml"] = b"publish_from_action: {}\n"
        artifact = builder.package_bytes(sources, "a" * 40, {})
        self.assertTrue(artifact)
        sources["custom_components/vestahome/unrelated.yaml"] = b"private: excluded\n"
        with self.assertRaises(ValueError):
            builder.package_bytes(sources, "a" * 40, {})


class PrivatePreviewTests(unittest.TestCase):
    def test_review_allowlist_contains_the_complete_product_module_graph(self):
        admitted = set(builder.MODULES)
        self.assertEqual(len(admitted), len(builder.MODULES))
        for name in admitted:
            source = (builder.ROOT / builder.review_module_path(name)).read_text(encoding="utf-8")
            for child in re.findall(r"(?:from\s*|import\s*)['\"]\./([^'\"]+\.js)['\"]", source):
                with self.subTest(parent=name, child=child):
                    self.assertIn(child, admitted)

    def test_management_and_checkpoint_modules_are_in_the_versioned_product_graph(self):
        sources = synthetic_sources()
        prefix = "custom_components/vestahome/frontend/"
        sources[prefix + "settings-panel.js"] = (
            b"import {GatewayManagementPanel} from './gateway-management-panel.js';\n"
        )
        sources[prefix + "gateway-management-panel.js"] = (
            b"import {GatewayCheckpointPanel} from './gateway-checkpoint-panel.js';\n"
        )
        revision = "c" * 40
        with zipfile.ZipFile(io.BytesIO(builder.package_bytes(sources, revision, {}))) as archive:
            for parent, child in (
                ("settings-panel.js", "gateway-management-panel.js"),
                ("gateway-management-panel.js", "gateway-checkpoint-panel.js"),
            ):
                self.assertEqual(archive.read(prefix + parent), sources[prefix + parent])
                self.assertIn(
                    (child + "?v=" + revision).encode(),
                    archive.read("www/vestahome-preview/" + parent),
                )
                self.assertIn("www/vestahome-preview/" + child, archive.namelist())

    def test_content_maintenance_and_all_four_store_owners_are_package_owned(self):
        names = (
            "content_admin.py",
            "content_backup.py",
            "library_installation.py",
            "history_installation.py",
            "template_store.py",
            "schedule_store.py",
        )
        sources = synthetic_sources() | {
            "custom_components/vestahome/" + name: b"# Synthetic maintenance source.\n"
            for name in names
        }
        with zipfile.ZipFile(io.BytesIO(builder.package_bytes(sources, "a" * 40, {}))) as archive:
            evidence = json.loads(archive.read("PRIVATE_PREVIEW.json"))
            for name in names:
                path = "custom_components/vestahome/" + name
                self.assertEqual(archive.read(path), sources[path])
                self.assertEqual(evidence["files"][path], hashlib.sha256(sources[path]).hexdigest())

    def test_review_uses_product_ui_and_admits_only_a_loopback_synthetic_library(self):
        template = (builder.ROOT / "tests_frontend/workspace-review.html").read_text(
            encoding="utf-8"
        )
        for required in (
            "SYNTHETIC DATA ONLY",
            "connect-src 'self'",
            "import './index.js'",
            "simulated sends · nothing delivered",
            "event.preventDefault()",
        ):
            self.assertIn(required, template)
        self.assertNotIn("import '/index.js'", template)
        self.assertNotIn("ReviewSchedulePanel", template)
        self.assertNotIn("mountReviewLibrary", template)
        self.assertNotIn("libraryMode", template)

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
            self.assertTrue(manifest["reviewUsesProductUI"])
            self.assertFalse(manifest["staticLibraryBackend"])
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
        sources["tests_frontend/workspace-review.html"] = (
            b"__PREVIEW_VERSION__ __TYPING_METADATA__ <script type='module'>import './index.js';</script>"
        )
        product = b"import { Draft } from './editor.js';\nimport './styles.js';\nimport './shared-labels.js';\n"
        sources["custom_components/vestahome/frontend/index.js"] = product
        sources["tests_frontend/library-review.js"] = b'import "./editor.js";\n'
        revision = "b" * 40
        with zipfile.ZipFile(io.BytesIO(builder.package_bytes(sources, revision, {}))) as archive:
            self.assertEqual(archive.read("custom_components/vestahome/frontend/index.js"), product)
            self.assertNotIn(
                "custom_components/vestahome/frontend/library-review.js", archive.namelist()
            )
            self.assertIn(
                ("./index.js?v=" + revision).encode(),
                archive.read("www/vestahome-preview/index.html"),
            )
            for name in ("index.js", "library-review.js"):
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
        sources["tests_frontend/workspace-review.html"] = b"Unversioned review"
        with self.assertRaises(ValueError):
            builder.package_bytes(sources, "a" * 40, {})

    def test_pending_tracked_changes_fail_before_package_or_metadata_work(self):
        with (
            patch.object(builder, "git_output", return_value=b" M synthetic.py\n") as git,
            patch.object(builder, "package_bytes") as package,
            patch.object(builder, "typing_metadata") as metadata,
        ):
            with self.assertRaises(ValueError):
                builder.main([])
            git.assert_called_once_with("status", "--porcelain", "--untracked-files=no")
            package.assert_not_called()
            metadata.assert_not_called()

    def test_reviewed_icons_and_license_are_preserved_and_unknown_binary_bytes_fail(self):
        sources = synthetic_sources()
        for name in builder.PUBLIC_BINARY_ASSETS:
            sources[name] = (builder.ROOT / name).read_bytes()
        sources["custom_components/vestahome/UNICODE-LICENSE.txt"] = (
            b"Synthetic license evidence.\n"
        )
        with zipfile.ZipFile(io.BytesIO(builder.package_bytes(sources, "a" * 40, {}))) as archive:
            for name in builder.PUBLIC_BINARY_ASSETS:
                self.assertEqual(archive.read(name), sources[name])
            self.assertEqual(
                archive.read("www/vestahome-preview/icon.png"),
                sources["custom_components/vestahome/frontend/icon.png"],
            )
            self.assertIn("custom_components/vestahome/UNICODE-LICENSE.txt", archive.namelist())
        sources["custom_components/vestahome/frontend/icon.png"] += b"tampered"
        with self.assertRaisesRegex(ValueError, "Public asset"):
            builder.package_bytes(sources, "a" * 40, {})

    def test_working_tree_candidate_uses_snapshot_identity_and_never_claims_a_commit_or_release(
        self,
    ):
        sources = synthetic_sources()
        identity = builder.snapshot_identity(sources)
        payload = builder.package_bytes(
            sources, identity, {}, working_tree=True, base_revision="b" * 40
        )
        self.assertEqual(
            payload,
            builder.package_bytes(sources, identity, {}, working_tree=True, base_revision="b" * 40),
        )
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            evidence = json.loads(archive.read("PRIVATE_PREVIEW.json"))
            self.assertIsNone(evidence["sourceCommit"])
            self.assertEqual(evidence["baseCommit"], "b" * 40)
            self.assertEqual(evidence["sourceSnapshot"], identity)
            self.assertEqual(evidence["purpose"], "working-tree-review-candidate-not-a-release")
            self.assertTrue(evidence["workingTree"])
            self.assertFalse(evidence["installAcceptance"])
            self.assertNotIn("secrets.yaml", archive.namelist())
        for base, revision in ((None, identity), ("main", identity), ("b" * 40, "c" * 40)):
            with self.assertRaises(ValueError):
                builder.package_bytes(sources, revision, {}, working_tree=True, base_revision=base)
        sources["custom_components/vestahome/__init__.py"] += b"# Changed input.\n"
        self.assertNotEqual(identity, builder.snapshot_identity(sources))
