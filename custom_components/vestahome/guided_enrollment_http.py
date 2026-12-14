"""LAN-only intake for the bounded, pre-credential enrollment queue."""

import asyncio
import ipaddress

from aiohttp import web
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from homeassistant.components.http import HomeAssistantView

from .gateway_approvals import ApprovalError
from .gateway_management_host import capture_guided_standing_consent
from .guided_enrollment import MAX_REQUEST_BYTES, EnrollmentRequestError
from .guided_enrollment_delivery import EnrollmentDelivery
from .guided_enrollment_identity import InstallationKey, sign_installation

PATH = "/api/vestahome/enrollment/pending"
_MAX_READERS = 8
_HEADERS = {"Cache-Control": "no-store"}
_LOCAL_NETWORKS = tuple(
    ipaddress.IPv4Network(value)
    for value in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "127.0.0.0/8")
)
_ERRORS = {
    "invalid_enrollment_request": 400,
    "enrollment_operation_conflict": 409,
    "enrollment_expired": 410,
    "enrollment_denied": 409,
    "enrollment_capacity": 429,
    "invalid_enrollment_proof": 403,
    "enrollment_claim_unproved": 400,
    "enrollment_approval_pending": 403,
    "enrollment_not_approved": 409,
    "enrollment_delivery_uncertain": 409,
}


def _local(value):
    if type(value) is not str:
        return False
    try:
        address = ipaddress.IPv4Address(value)
    except ipaddress.AddressValueError:
        return False
    return any(address in network for network in _LOCAL_NETWORKS)


def loopback_http_port(hass):
    """Use only Home Assistant's configured same-host HTTP API port."""
    api = getattr(getattr(hass, "config", None), "api", None)
    if api is None or api.use_ssl or type(api.port) is not int or not 1 <= api.port <= 65535:
        return None
    return api.port


def _error(status, code):
    return web.json_response({"error": code}, status=status, headers=_HEADERS)


class PendingEnrollmentView(HomeAssistantView):
    """Create a pending request only. There is no approval or credential here."""

    url = PATH
    name = "api:vestahome:enrollment:pending"
    requires_auth = False

    def __init__(self, hass, records):
        self._hass = hass
        self._records = records
        self._readers = 0

    async def post(self, request):
        records = self._records()
        if self._hass.is_stopping or records is None:
            return _error(503, "enrollment_unavailable")
        transport = request.transport
        peer = transport.get_extra_info("peername") if transport is not None else None
        if (
            not isinstance(peer, tuple)
            or not peer
            or not _local(peer[0])
            or not _local(request.remote)
        ):
            return _error(403, "enrollment_unavailable")
        if (
            request.content_type != "application/json"
            or request.headers.get("Content-Encoding", "identity") != "identity"
        ):
            return _error(415, "invalid_enrollment_request")
        if request.content_length is not None and request.content_length > MAX_REQUEST_BYTES:
            return _error(413, "invalid_enrollment_request")
        if self._readers >= _MAX_READERS:
            return _error(429, "enrollment_capacity")

        self._readers += 1
        try:
            payload = bytearray()
            try:
                async with asyncio.timeout(2):
                    async for chunk in request.content.iter_chunked(MAX_REQUEST_BYTES + 1):
                        if len(payload) + len(chunk) > MAX_REQUEST_BYTES:
                            return _error(413, "invalid_enrollment_request")
                        payload.extend(chunk)
            except TimeoutError:
                return _error(408, "enrollment_read_timeout")
            except ConnectionError, web.HTTPBadRequest:
                return _error(400, "invalid_enrollment_request")
            if self._hass.is_stopping or self._records() is not records:
                return _error(503, "enrollment_unavailable")
            try:
                return await self._admit(records, bytes(payload), request)
            except EnrollmentRequestError as error:
                return _error(_ERRORS[error.code], error.code)
            except OSError:
                return _error(503, "enrollment_unavailable")
        finally:
            self._readers -= 1

    @staticmethod
    async def _admit(records, payload, _request):
        return _response(records.begin(payload), "pending", 202)


def _response(record, state, status):
    return web.json_response(
        {"version": 1, "request": str(record.request_id), "state": state},
        status=status,
        headers=_HEADERS,
    )


def _verify_client(key, transcript, signature):
    try:
        public = serialization.load_der_public_key(key)
        if not isinstance(public, ec.EllipticCurvePublicKey) or not isinstance(
            public.curve, ec.SECP256R1
        ):
            return False
        if (
            public.public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
            )
            != key
        ):
            return False
        public.verify(signature, transcript, ec.ECDSA(hashes.SHA256()))
        return True
    except ValueError, InvalidSignature, UnsupportedAlgorithm:
        return False


class EnrollmentProofView(PendingEnrollmentView):
    """Prove client key ownership without granting approval or credentials."""

    url = "/api/vestahome/enrollment/proof"
    name = "api:vestahome:enrollment:proof"

    @staticmethod
    async def _admit(records, payload, _request):
        pending = records.prove(payload, _verify_client)
        await records.flush()
        return _response(pending, "proved", 200)


class EnrollmentIdentityView(PendingEnrollmentView):
    """Return installation proof for one client-proved request."""

    url = "/api/vestahome/enrollment/identity"
    name = "api:vestahome:enrollment:identity"

    def __init__(self, hass, records):
        super().__init__(hass, records)
        self._identity_lock = asyncio.Lock()

    async def _admit(self, records, payload, request):
        pending = records.prove(payload, _verify_client)
        try:
            origin = str(request.url.origin()) + "/"
            if (
                len(origin) > 2048
                or not origin.isascii()
                or not origin.startswith(("http://", "https://"))
            ):
                return _error(400, "invalid_enrollment_request")
            async with self._identity_lock:
                if self._hass.is_stopping or self._records() is not records:
                    return _error(503, "enrollment_unavailable")
                store = InstallationKey(self._hass.config.path("vestahome-guided-identity"))
                key = await self._hass.async_add_executor_job(store.load_or_create)
            if self._hass.is_stopping or self._records() is not records:
                return _error(503, "enrollment_unavailable")
            pending = records.prove(payload, _verify_client)
            signed = sign_installation(key, origin, pending)
            await capture_guided_standing_consent(self._hass, records, pending)
            await records.flush()
            if self._hass.is_stopping or self._records() is not records:
                return _error(503, "enrollment_unavailable")
            return web.json_response(signed, headers=_HEADERS)
        except OSError, TypeError, ValueError, UnsupportedAlgorithm:
            return _error(503, "enrollment_unavailable")


class EnrollmentClaimView(PendingEnrollmentView):
    """Release an encrypted credential only for the exact approved attempt."""

    url = "/api/vestahome/enrollment/claim"
    name = "api:vestahome:enrollment:claim"

    def __init__(self, hass, records):
        super().__init__(hass, records)
        self._claim_lock = asyncio.Lock()

    async def _admit(self, records, payload, request):
        # HTTP clients use the pinned TLS carrier for all subsequent bearer traffic.
        if not request.secure and loopback_http_port(self._hass) is None:
            return _error(503, "enrollment_unavailable")
        try:
            origin = str(request.url.origin()) + "/"
            if not origin.isascii() or len(origin) > 2048:
                return _error(400, "invalid_enrollment_request")
            if self._hass.is_stopping or self._records() is not records:
                return _error(503, "enrollment_unavailable")
            installation = InstallationKey(self._hass.config.path("vestahome-guided-identity"))
            delivery = EnrollmentDelivery(self._hass, installation)
            try:
                envelope = await delivery.claim(records, payload, origin, self._claim_lock)
            except EnrollmentRequestError as error:
                if error.code != "enrollment_approval_pending":
                    raise
                pending, _, _ = records.delivery_request(payload)
                return _response(pending, "pending", 202)
            return web.Response(body=envelope, content_type="application/json", headers=_HEADERS)
        except EnrollmentRequestError:
            raise
        except InvalidSignature:
            return _error(400, "invalid_enrollment_proof")
        except ApprovalError, OSError, TypeError, ValueError, UnsupportedAlgorithm:
            return _error(503, "enrollment_unavailable")
