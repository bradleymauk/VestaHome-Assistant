"""Exact commands exercise production managed stores with synthetic HA identity."""

import json
import unittest
from uuid import uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_execution_policy import request
from tools.review_library import ReviewLibrary


class ComputerCommandTests(unittest.TestCase):
    def setUp(self):
        self.review = self.enterContext(ReviewLibrary())

    def call(self, action="status", **fields):
        return self.review.request(dict(type="vestahome/computers", action=action, **fields))

    def test_independent_permissions_revoke_and_explicit_reapprove_survive_reload(self):
        state = self.call()
        self.assertTrue(state["ready"])
        self.assertFalse(state["auto_approve"])
        client = state["computers"][0]["client"]
        state = self.call(
            "edit", revision=state["revision"], client=client, publishing=False, scheduling=True
        )
        self.assertFalse(state["computers"][0]["publishing"])
        self.assertTrue(state["computers"][0]["scheduling"])
        state = self.call("revoke", revision=state["revision"], client=client)
        self.assertFalse(state["computers"][0]["approved"])
        state = self.call("approve", revision=state["revision"], client=client, confirmed=True)
        self.assertTrue(state["computers"][0]["approved"])
        self.assertFalse(state["computers"][0]["publishing"])
        self.assertEqual(self.call(), state)
        self.assertNotIn("token", json.dumps(state))

    def test_no_shared_toggle_no_forged_actor_and_no_noncanonical_or_stale_revision(self):
        state = self.call()
        for extra in ({"shared_library": False}, {"user": "forged"}, {"revision": "01"}):
            fields = dict(revision=state["revision"], enabled=True)
            fields.update(extra)
            with self.assertRaises(ValueError):
                self.call("auto", **fields)
        state = self.call("auto", revision=state["revision"], enabled=True)
        self.assertTrue(state["auto_approve"])
        with self.assertRaises(LibraryError):
            self.call("auto", revision="0", enabled=False)
        self.assertEqual(self.call(), state)

    def test_restored_review_disables_every_computer_and_standing_auto_approval(self):
        runtime = self.review._runtime
        runtime.loop.run_until_complete(
            runtime.computers.change(
                1, lambda value: value.update(restore_pending=True, auto_approve=True)
            )
        )
        state = self.call()
        runtime.computers.retry_setup = runtime.computers.load
        state = self.call("restore-review", revision=state["revision"], confirmed=True)
        self.assertFalse(state["auto_approve"])
        self.assertFalse(state["restore_pending"])
        self.assertTrue(all(not row["approved"] for row in state["computers"]))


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
