"""Both schedule envelopes and run evidence enforce executable occurrence limits."""

import unittest
from datetime import UTC, datetime
from uuid import uuid4

from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication_content import PublicationContentError, encode
from custom_components.vestahome.domain.rotation_execution import RunError, RunRecord
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry


class RotationContentLimitsTests(unittest.TestCase):
    def test_unreachable_extra_occurrences_are_refused_before_schedule_or_run_admission(self):
        definition = BoardRotation(
            tuple(RotationEntry(uuid4(), uuid4(), LogicalMessage.blank()) for _ in range(121))
        )
        with self.assertRaises(PublicationContentError):
            encode(definition)
        with self.assertRaises(RunError):
            RunRecord(uuid4(), uuid4(), None, uuid4(), "Synthetic", definition, datetime.now(UTC))
