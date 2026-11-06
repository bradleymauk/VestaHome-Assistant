"""Shared metadata import checks use synthetic bytes and no HA/native services."""

import json
import unittest

from tools.import_transition_catalog import generated


class TransitionCatalogTests(unittest.TestCase):
    def test_pinned_catalog_is_the_backend_strategy_source(self):
        from custom_components.vestahome._transition_catalog import STRATEGIES
        from custom_components.vestahome.transition_options import STRATEGIES as admitted
        from tools.import_transition_catalog import ROOT, SOURCE, import_or_check

        import_or_check()
        rows = json.loads((ROOT / "contracts" / SOURCE).read_bytes())["transitions"]
        self.assertIs(STRATEGIES, admitted)
        self.assertEqual(tuple(row["apiCode"] for row in rows[1:]), admitted)

    def test_invalid_strategy_or_classic_override_is_rejected(self):
        from tools.import_transition_catalog import ROOT, SOURCE

        document = json.loads((ROOT / "contracts" / SOURCE).read_bytes())
        for field, value in (("strategy", "Column"), ("apiCode", "column")):
            invalid = json.loads(json.dumps(document))
            invalid["transitions"][0][field] = value
            with self.assertRaises(ValueError):
                generated(json.dumps(invalid))
        document["transitions"][1]["apiCode"] = "invented-code"
        with self.assertRaises(ValueError):
            generated(json.dumps(document))
