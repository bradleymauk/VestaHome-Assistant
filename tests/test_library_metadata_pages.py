"""Real shared response budget; no private projection is truncated to fit a transport frame."""

import json
import unittest

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_metadata_pages import PAGE_BYTES, bounded_page


class MetadataPageTests(unittest.TestCase):
    def test_unicode_projection_stops_before_budget_with_complete_items_and_continuation(self):
        entries, more = bounded_page(
            range(10), lambda identity: dict(id=str(identity), display="𐐀" * 2000), 10
        )
        self.assertTrue(more)
        self.assertGreater(len(entries), 0)
        self.assertLess(len(entries), 10)
        self.assertLessEqual(
            sum(len(json.dumps(item, separators=(",", ":")).encode()) for item in entries),
            PAGE_BYTES,
        )
        self.assertTrue(all(len(item["display"]) == 2000 for item in entries))
        self.assertEqual(
            [item["id"] for item in entries], [str(identity) for identity in range(len(entries))]
        )

    def test_oversized_single_projection_fails_without_an_empty_cursor_loop(self):
        with self.assertRaisesRegex(LibraryError, "metadata_response_too_large"):
            bounded_page([0], lambda _identity: dict(display="𐐀" * 20000), 10)

    def test_limit_is_enforced_without_projecting_a_spurious_extra_item(self):
        called = []

        def project(value):
            called.append(value)
            return dict(id=value)

        self.assertEqual(bounded_page(range(5), project, 2), ([dict(id=0), dict(id=1)], True))
        self.assertEqual(called, [0, 1])
