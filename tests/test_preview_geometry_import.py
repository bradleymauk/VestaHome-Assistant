"""Inert geometry import checks use disposable paths and no HA/native services."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import import_preview_geometry as geometry


class PreviewGeometryImportTests(unittest.TestCase):
    def test_authenticated_profile_and_generated_module_match(self):
        geometry.import_or_check()
        profile = json.loads((geometry.ROOT / "contracts" / geometry.SOURCE).read_bytes())
        self.assertEqual(profile["width"], 888)
        self.assertEqual(profile["height"], 329)

    def test_invalid_geometry_shape_and_numeric_types_are_rejected(self):
        profile = json.loads((geometry.ROOT / "contracts" / geometry.SOURCE).read_bytes())
        for field, value in (
            ("version", True),
            ("width", False),
            ("height", 0),
            ("rowPitch", 1),
            ("extra", 1),
        ):
            with self.subTest(field=field, value=value):
                invalid = profile | {field: value}
                with self.assertRaises(ValueError):
                    geometry.generated(json.dumps(invalid))

    def test_changed_source_hash_is_rejected_before_any_output_write(self):
        lock = (geometry.ROOT / "contracts/locks/preview-geometry-contracts.lock.json").read_bytes()
        with tempfile.TemporaryDirectory(prefix="vh-preview-geometry-") as temporary:
            root = Path(temporary) / "destination"
            source = Path(temporary) / "source"
            root.mkdir()
            (root / "contracts/locks").mkdir(parents=True)
            (root / "contracts/locks/preview-geometry-contracts.lock.json").write_bytes(lock)
            candidate = source / geometry.SOURCE
            candidate.parent.mkdir(parents=True)
            candidate.write_bytes(b'{"version":1}')
            with patch.object(geometry, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "hash mismatch"):
                    geometry.import_or_check(source)
            self.assertFalse((root / geometry.JAVASCRIPT).exists())
            self.assertFalse((root / "contracts" / geometry.SOURCE).exists())
