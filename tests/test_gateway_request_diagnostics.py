"""Request failure classification is closed and does not disclose payloads."""

import json
import unittest

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_request_diagnostics import failure


class GatewayRequestDiagnosticsTests(unittest.TestCase):
    def test_known_move_failure_has_no_request_or_exception_values(self):
        payload = json.dumps(
            dict(op="prepare", command="rotation_move", arguments=dict(name="private-payload"))
        )
        with self.assertLogs(
            "custom_components.vestahome.gateway_request_diagnostics", "WARNING"
        ) as logs:
            failure(payload, LibraryError("unavailable_rotation_source"), "dispatch")
        self.assertEqual(len(logs.output), 1)
        self.assertIn(
            "phase=dispatch operation=prepare command=rotation_move reason=unavailable_rotation_source",
            logs.output[0],
        )
        self.assertNotIn("private", logs.output[0])

    def test_untrusted_codes_labels_and_malformed_input_remain_closed(self):
        for payload, error in (
            (b"private-parser-input", ValueError("private-error")),
            (json.dumps(dict(op=["private"], command="private")), LibraryError([])),
            (b"{}", LibraryError("private-error")),
        ):
            with self.subTest(payload=payload):
                with self.assertLogs(
                    "custom_components.vestahome.gateway_request_diagnostics", "WARNING"
                ) as logs:
                    failure(payload, error, "private-phase")
                self.assertIn(
                    "phase=other operation=other command=other reason=other", logs.output[0]
                )
                self.assertNotIn("private", logs.output[0])
