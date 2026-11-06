"""The entire public module graph must get a new URL after a frontend update."""

import tempfile
import unittest
from pathlib import Path

from custom_components.vestahome.frontend_revision import asset_revision


class FrontendRevisionTests(unittest.TestCase):
    def test_rendered_header_icon_changes_refresh_the_public_asset_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "index.js").write_text("export const value = 1;")
            original = asset_revision(root)
            (root / "icon.png").write_bytes(b"synthetic icon")
            with_icon = asset_revision(root)
            self.assertNotEqual(original, with_icon)
            (root / "icon.png").write_bytes(b"updated synthetic icon")
            self.assertNotEqual(with_icon, asset_revision(root))

    def test_relative_dependency_changes_refresh_the_entrypoint_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "index.js").write_text("import './child.js';")
            (root / "child.js").write_text("export const value = 1;")
            original = asset_revision(root)
            self.assertEqual(original, asset_revision(root))
            (root / "child.js").write_text("export const value = 2;")
            self.assertNotEqual(original, asset_revision(root))
