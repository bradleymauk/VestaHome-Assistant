"""Exact trusted management decisions with production principal and coordinator-lease seams."""

import asyncio
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace

from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.gateway_exchange import read_document
from custom_components.vestahome.gateway_identity import ExpectedCheckpoint
from custom_components.vestahome.gateway_trusted_review import PairingReviewOwner
from tests import test_gateway_authorization as authorization
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_gateway_exchange import REQUEST
from tests.test_gateway_identity import empty, identity


class TrustedReviewTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        await authorization.AuthorizationTests.asyncSetUp(self)
        self.principal = await authorization.AuthorizationTests.bind(self)
        self.generation = 0
        self.ledger = empty()
        self.checkpoint = ExpectedCheckpoint.capture(identity(), self.ledger)

        def capture(owner):
            self.assertIs(owner, self.owner)
            generation = self.generation

            def check():
                if self.generation != generation:
                    raise ApprovalError()

            return SimpleNamespace(identity=identity(), check=check)

        self.reviews = PairingReviewOwner(
            SimpleNamespace(capture_read=capture), self.owner, lambda: self.checkpoint
        )
        value = json.loads(json.dumps(REQUEST))
        value["coordinator"] = value["request"]["coordinator"] = identity().coordinator
        value["request"]["revision"] = "0"
        self.request = read_document(json.dumps(value).encode())
        self.assertIsNotNone(self.request)

    async def asyncTearDown(self):
        self.reviews.close()
        self.principal.close()
        await authorization.AuthorizationTests.asyncTearDown(self)

    def capture(self, **changes):
        return self.reviews.capture(
            self.principal,
            changes.get("request", self.request),
            scopes=changes.get("scopes", frozenset({"content"})),
            boards=changes.get("boards", frozenset({"board-a"})),
            ledger=changes.get("ledger", self.ledger),
        )

    async def test_only_exact_host_permission_decision_produces_a_consumable_snapshot(self):
        review = self.capture()
        self.assertEqual(review.review.kind, "review")
        self.assertEqual(review.checkpoint, self.checkpoint)
        self.assertNotIn(self.principal.token_id, repr(review))
        self.assertIs(self.reviews.consume(review, self.principal, self.request), review)
        with self.assertRaises(ApprovalError):
            self.reviews.consume(review, self.principal, self.request)
        self.assertEqual(self.registry._registrations, {})
        self.assertEqual(review.expected_ledger, self.ledger)
        self.assertEqual(review.proposed_ledger.revision, 1)

    async def test_copied_or_self_asserted_review_is_not_host_approval(self):
        review = self.capture()
        with self.assertRaises(ApprovalError):
            self.reviews.consume(replace(review), self.principal, self.request)
        with self.assertRaises(ApprovalError):
            self.reviews.consume(review, self.principal, self.request)

    async def test_added_removed_or_changed_permissions_are_denied(self):
        for changes in (
            {"scopes": frozenset()},
            {"scopes": frozenset({"content", "credential"})},
            {"boards": frozenset()},
            {"boards": frozenset({"board-b"})},
            {"boards": frozenset({1, "board-a"})},
        ):
            with self.assertRaises(ApprovalError):
                self.capture(**changes)

    async def test_outer_operation_history_and_inner_permissions_cannot_be_retargeted(self):
        for request in (
            replace(self.request, operation_id="other-operation"),
            replace(self.request, history="other-history"),
            replace(self.request, request=replace(self.request.request, boards=("board-b",))),
        ):
            review = self.capture()
            with self.assertRaises(ApprovalError):
                self.reviews.consume(review, self.principal, request)

    async def test_revoked_principal_changed_checkpoint_or_suspend_cycle_retires_review(self):
        review = self.capture()
        self.generation += 1
        with self.assertRaises(ApprovalError):
            self.reviews.consume(review, self.principal, self.request)
        self.checkpoint = ExpectedCheckpoint.capture(identity(), self.ledger)
        review = self.capture()
        self.checkpoint = replace(self.checkpoint, ledger_digest="a" * 64)
        with self.assertRaises(ApprovalError):
            self.reviews.consume(review, self.principal, self.request)
        self.checkpoint = ExpectedCheckpoint.capture(identity(), self.ledger)
        review = self.capture()
        self.auth.revoke()
        with self.assertRaises(GatewayAuthorizationError):
            self.reviews.consume(review, self.principal, self.request)

    async def test_malformed_manual_metadata_and_foreign_installation_are_denied(self):
        for request in (
            replace(self.request, operation_id="bad/identity"),
            replace(self.request, coordinator="other"),
            replace(self.request, request=replace(self.request.request, revision="01")),
            replace(self.request, request=replace(self.request.request, revision="4")),
            None,
        ):
            with self.assertRaises(ApprovalError):
                self.capture(request=request)

    async def test_missing_or_failing_expectation_never_exposes_private_details(self):
        review = self.capture()

        def broken():
            raise RuntimeError("synthetic-private-failure")

        self.reviews.expected = broken
        with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
            self.reviews.consume(review, self.principal, self.request)
        self.reviews.expected = lambda: None
        with self.assertRaises(ApprovalError):
            self.capture()

    async def test_reentrant_expectation_cannot_retire_a_lease_and_still_deliver_review(self):
        review = self.capture()

        def retiring():
            self.generation += 1
            return self.checkpoint

        self.reviews.expected = retiring
        with self.assertRaises(ApprovalError):
            self.reviews.consume(review, self.principal, self.request)

    async def test_cancelled_task_can_still_close_and_irreversibly_retire_a_review(self):
        review = self.capture()

        async def cancelled_cleanup():
            asyncio.current_task().cancel()
            self.reviews.close()
            await asyncio.sleep(0)

        work = asyncio.create_task(cancelled_cleanup())
        with self.assertRaises(asyncio.CancelledError):
            await work
        with self.assertRaises(ApprovalError):
            self.reviews.consume(review, self.principal, self.request)
        self.reviews.close()
