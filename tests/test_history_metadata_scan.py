"""Bounded projection tests; real lifecycle/receipt tests remain separate."""

import unittest

from custom_components.vestahome.rotation_mixed_history import _visible_runs
from tools.history_rotation_projection_probe import prior, seed


class HistoryMetadataScanTests(unittest.TestCase):
    def test_visible_projection_matches_prior_algorithm_across_chunk_boundaries(self):
        for count, hidden in [(0, 0), (1, 0), (129, 127), (256, 240), (256, 256)]:
            records = seed(count, hidden)
            self.addCleanup(records.connection.close)
            expected = sorted(prior(records))
            statements = []
            records.connection.set_trace_callback(statements.append)
            self.assertEqual(sorted(_visible_runs(records)), expected)
            self.assertFalse(any("rotation_run_definitions" in row for row in statements))
            metadata = [row for row in statements if "SELECT r.id,r.target,r.revision" in row]
            if count and count == hidden:
                self.assertEqual(metadata, [])
            for statement in metadata:
                if not hidden:
                    self.assertLessEqual(len(metadata), 1)
                    continue
                self.assertIn("WHERE r.id IN (", statement)
                self.assertLessEqual(statement.split("WHERE r.id IN (")[1].count(",") + 1, 128)
