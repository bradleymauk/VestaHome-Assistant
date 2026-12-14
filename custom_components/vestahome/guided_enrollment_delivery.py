"""Approved guided credential issuance and exact encrypted receipt recovery."""

import asyncio
import hashlib
import json
import time
from datetime import timedelta

from homeassistant.auth.models import TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN

from .gateway_management import GatewayManagement
from .gateway_management_host import STATE_KEY as MANAGEMENT_KEY
from .guided_enrollment import CLAIM_WAIT_SECONDS, GUIDED_TOKEN_PREFIX, EnrollmentRequestError
from .guided_enrollment import STATE_KEY as ENROLLMENT_KEY
from .guided_enrollment_crypto import _public, seal_credential, verify_claim


class EnrollmentDelivery:
    """The HTTP owner serializes claims; the durable reservation fences retries."""

    def __init__(self, hass, installation):
        self._hass = hass
        self._installation = installation

    def _require(self, records, pending):
        hass = self._hass
        manager = hass.data.get(MANAGEMENT_KEY)
        computers = (
            manager.computers if type(manager) is GatewayManagement and not manager.closed else None
        )
        policy = computers.snapshot if computers is not None else None
        consent = pending.consent
        reviewer = hass.auth.async_get_refresh_token(consent.token)
        if (
            hass.is_stopping
            or hass.data.get(ENROLLMENT_KEY) is not records
            or not records.current(pending)
            or policy is None
            or policy["restore_pending"]
            or policy["revision"] != consent.policy_revision
            or reviewer is None
            or reviewer.token_type != "normal"
            or reviewer.expire_at is not None
            and reviewer.expire_at <= time.time()
            or reviewer.user.id != consent.user
            or not reviewer.user.is_active
            or not reviewer.user.is_admin
        ):
            raise EnrollmentRequestError("enrollment_not_approved")
        if consent.automatic:
            standing = policy.get("auto_approval", {})
            if (
                not policy["auto_approve"]
                or consent.user != standing.get("user")
                or consent.token != standing.get("token")
            ):
                raise EnrollmentRequestError("enrollment_not_approved")
        manager._pairing()
        return reviewer.user

    async def claim(self, records, payload, origin, delivery_lock):
        async with delivery_lock:
            records.delivery_request(payload)
            key = await self._hass.async_add_executor_job(self._installation.load_or_create)
            pending, recipient, signature = records.delivery_request(payload)
            public = _public(key.public_key())
            claim = verify_claim(origin, pending, public, recipient, signature)
            if pending.consent is not None:
                return await self._deliver(records, pending, recipient, claim, key)
        await records.wait_for_decision(pending, timeout=CLAIM_WAIT_SECONDS)
        async with delivery_lock:
            pending, _, _ = records.delivery_request(payload)
            if pending.consent is None:
                raise EnrollmentRequestError("enrollment_approval_pending")
            return await self._deliver(records, pending, recipient, claim, key)

    async def _deliver(self, records, pending, recipient, claim, key):
        user = self._require(records, pending)
        binding = hashlib.sha256(claim).hexdigest()
        operation = str(pending.request.operation)
        client_name = GUIDED_TOKEN_PREFIX + operation
        reservation = await records.reserve_delivery(pending, binding)
        self._require(records, pending)
        if reservation.state == "issued":
            if reservation.token_id != pending.delivered_token or not any(
                token.token_type == TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN
                and token.client_name == client_name
                and token.id == pending.delivered_token
                for token in user.refresh_tokens.values()
            ):
                raise EnrollmentRequestError("enrollment_delivery_uncertain")
            return reservation.envelope
        if reservation.state != "reserved" or any(
            token.token_type == TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN
            and token.client_name == client_name
            for token in user.refresh_tokens.values()
        ):
            raise EnrollmentRequestError("enrollment_delivery_uncertain")

        worker = asyncio.create_task(
            self._issue(records, pending, recipient, claim, key, binding, user, client_name)
        )
        try:
            return await asyncio.shield(worker)
        except asyncio.CancelledError:
            await worker
            raise

    async def _issue(self, records, pending, recipient, claim, key, binding, user, client_name):
        """Drain the reserved issuance through durable settlement before cancelling the caller."""
        hass = self._hass
        self._require(records, pending)
        refresh = None
        try:
            refresh = await hass.auth.async_create_refresh_token(
                user,
                client_name=client_name,
                token_type=TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN,
                access_token_expiration=timedelta(days=365),
            )
            self._require(records, pending)
            token = hass.auth.async_create_access_token(refresh)
            envelope = seal_credential(key, recipient, claim, token.encode("ascii"))
            body = json.dumps(envelope, separators=(",", ":")).encode("ascii")
            self._require(records, pending)
            delivered = await records.commit_delivery(pending, binding, body, refresh.id)
            self._require(records, delivered)
        except BaseException:
            if refresh is not None:
                hass.auth.async_remove_refresh_token(refresh)
            raise
        return body
