"""Real delivery orchestration with fake HA issuance and isolated encrypted receipts."""

import ast
import hashlib
import json
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

from custom_components.vestahome.guided_enrollment import (
    EnrollmentConsent,
    EnrollmentRequestError,
    PendingEnrollments,
)
from custom_components.vestahome.guided_enrollment_delivery_store import EnrollmentDeliveryStore
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_guided_enrollment import payload


class Manager:
    closed = False

    def _pairing(self):
        pass


def delivery_type():
    # Exercise the production class without importing HA or cryptography.
    # Signature/ciphertext contracts have separate deterministic Gateway tests.
    source = (
        Path(__file__).resolve().parents[1]
        / "custom_components/vestahome/guided_enrollment_delivery.py"
    )
    parsed = ast.parse(source.read_text(encoding="utf-8"))
    body = [node for node in parsed.body if isinstance(node, ast.ClassDef)]
    namespace = dict(
        time=time,
        hashlib=hashlib,
        json=json,
        timedelta=timedelta,
        GatewayManagement=Manager,
        MANAGEMENT_KEY="manager",
        ENROLLMENT_KEY="enrollment",
        EnrollmentRequestError=EnrollmentRequestError,
        EnrollmentDeliveryStore=EnrollmentDeliveryStore,
        GUIDED_TOKEN_PREFIX="VestaHome guided ",
        TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN="long_lived_access_token",
        seal_credential=lambda *_: dict(encrypted="synthetic encrypted delivery"),
    )
    exec(compile(ast.Module(body=body, type_ignores=[]), str(source), "exec"), namespace)
    return namespace["EnrollmentDelivery"]


class DeliveryRecoveryTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_late_claim_and_restart_return_the_same_envelope_without_minting_again(self):
        class Store:
            rows = None

            async def async_load(self):
                return self.rows

            async def async_save(self, rows):
                self.rows = rows

        now = 0
        store = Store()
        records = PendingEnrollments(lambda: now, store=store)
        pending = records.begin(payload())
        proof = json.dumps(
            dict(
                version=1,
                operation=str(pending.request.operation),
                request=str(pending.request_id),
                signature="c3ludGhldGlj",
            )
        ).encode()
        records.prove(proof, lambda *_: True)
        approved = records.approve(
            str(pending.request_id), EnrollmentConsent("admin", "reviewer", 1)
        )
        await records.flush()
        user = SimpleNamespace(id="admin", is_active=True, is_admin=True, refresh_tokens={})
        reviewer = SimpleNamespace(id="reviewer", user=user, token_type="normal", expire_at=None)
        tokens, minted = {"reviewer": reviewer}, []

        async def mint(_user, **values):
            minted.append(values)
            token = SimpleNamespace(
                id="issued",
                user=user,
                token_type=values["token_type"],
                client_name=values["client_name"],
            )
            tokens[token.id] = user.refresh_tokens[token.id] = token
            return token

        def revoke(token):
            tokens.pop(token.id, None)
            user.refresh_tokens.pop(token.id, None)

        async def worker(call, *args):
            return call(*args)

        manager = Manager()
        manager.computers = SimpleNamespace(snapshot={"revision": 1, "restore_pending": False})
        hass = SimpleNamespace(
            is_stopping=False,
            data={"manager": manager, "enrollment": records},
            async_add_executor_job=worker,
            auth=SimpleNamespace(
                async_get_refresh_token=tokens.get,
                async_create_refresh_token=mint,
                async_create_access_token=lambda _: "synthetic-only",
                async_remove_refresh_token=revoke,
            ),
        )
        with tempfile.TemporaryDirectory() as temporary:
            installation = SimpleNamespace(directory=Path(temporary))
            delivery = delivery_type()(hass, installation)
            now = 30 * 24 * 60 * 60
            first = await delivery._deliver(
                records, approved, b"synthetic public key", b"exact claim", object()
            )
            restarted = PendingEnrollments(lambda: now, store=store)
            await restarted.restore()
            hass.data["enrollment"] = restarted
            original = restarted.pairing_delivery(
                pending.request.operation.hex, pending.request_id.hex, "issued", "admin"
            )
            second = await delivery._deliver(
                restarted, original, b"synthetic public key", b"exact claim", object()
            )
            self.assertEqual(first, second)
            self.assertEqual(len(minted), 1)
            manager.computers.snapshot["revision"] = 2
            with self.assertRaises(EnrollmentRequestError):
                await delivery._deliver(
                    restarted, original, b"synthetic public key", b"exact claim", object()
                )
            manager.computers.snapshot["revision"] = 1
            tokens.pop("reviewer")
            with self.assertRaises(EnrollmentRequestError):
                await delivery._deliver(
                    restarted, original, b"synthetic public key", b"exact claim", object()
                )
            self.assertEqual(len(minted), 1)
