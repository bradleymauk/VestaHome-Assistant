"""Empty read optimization retains the real History integrity owner."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.library_service import _history_request
from tests.test_history_repository import capture


class EmptyHistoryProjectionTests(unittest.TestCase):
    def test_empty_projection_admits_once_and_does_not_read_attribution(self):
        with TemporaryDirectory() as directory:
            owner = HistoryRepository(Path(directory) / "publication.sqlite3")
            owner.create()
            with (
                patch.object(owner, "_run", wraps=owner._run) as reads,
                patch("custom_components.vestahome.owned_merge_history.authors") as authors,
            ):
                result = json.loads(_history_request(owner, '{"op":"list"}'))
            self.assertEqual(result["entries"], [])
            self.assertEqual(reads.call_count, 1)
            authors.assert_not_called()
            owner._path.write_bytes(b"invalid disposable History")
            with self.assertRaises(HistoryError):
                _history_request(owner, '{"op":"list"}')

    def test_nonempty_projection_still_resolves_imported_authors(self):
        with TemporaryDirectory() as directory:
            owner = HistoryRepository(Path(directory) / "publication.sqlite3")
            state = owner.create()
            record = capture()
            owner.append(record, PublishStatus.ACKNOWLEDGED, state.revision)
            with patch(
                "custom_components.vestahome.owned_merge_history.authors", return_value={}
            ) as authors:
                result = json.loads(_history_request(owner, '{"op":"list"}'))
            self.assertEqual(len(result["entries"]), 1)
            authors.assert_called_once_with(owner)
