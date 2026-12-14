"""Public bundled marks derive exactly from the existing admitted package."""

import json
import unittest
from pathlib import Path

from custom_components.vestahome.domain.graphic_catalog import parse_catalog


class BundledSourcePresentationTests(unittest.TestCase):
    def test_frontend_identity_projection_matches_every_packaged_asset(self):
        root = Path(__file__).resolve().parents[1] / "custom_components/vestahome"
        catalog = parse_catalog(
            (root.parents[1] / "contracts/spec/graphic-catalog-v1.json").read_text(encoding="utf-8")
        )
        source = (root / "frontend/bundled-source-identities.js").read_text(encoding="utf-8")
        identities = json.loads(source.split("const identities = ", 1)[1].split(";", 1)[0])
        self.assertEqual(identities, [asset.identity for asset in catalog.assets])
        self.assertEqual(len(identities), len(set(identities)))
        self.assertEqual(len(identities), 30)
