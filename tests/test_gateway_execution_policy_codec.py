"""Execution-policy requests cannot borrow authority through the wire."""

import json
import unittest
from uuid import uuid4

from custom_components.vestahome.gateway_execution_policy import request


class ExecutionPolicyCodecTests(unittest.TestCase):
    def test_exact_request_rejects_duplicates_foreign_shape_and_noncanonical_uuid(self):
        identity = str(uuid4())
        value = dict(version=1, kind="execution-policy-request", request=identity)
        self.assertEqual(request(json.dumps(value).encode()), identity)
        for payload in (
            json.dumps(value | {"version": True}).encode(),
            json.dumps(value | {"extra": True}).encode(),
            json.dumps(value | {"request": identity.upper()}).encode(),
            json.dumps(value | {"request": str(uuid4()).replace("-", "")}).encode(),
            b'{"version":1,"version":1}',
            b"x" * 513,
        ):
            self.assertIsNone(request(payload))
