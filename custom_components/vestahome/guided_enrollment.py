"""Bounded pre-credential enrollment requests, owned by one Assistant event loop."""

import asyncio
import base64
import hashlib
import json
import re
import time
import unicodedata
import uuid
from dataclasses import dataclass, replace

from .gateway_approvals import ApprovalError

STATE_KEY = "vestahome_guided_enrollment"
GUIDED_TOKEN_PREFIX = "VestaHome guided "
MAX_REQUEST_BYTES = 2048
MAX_PENDING = 64
PENDING_SECONDS = 300
CLAIM_WAIT_SECONDS = 300
RETAIN_SECONDS = 600
_FIELDS = {"version", "operation", "label", "client_key"}
_KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]{43,512}", re.ASCII)


class EnrollmentRequestError(ValueError):
    """A payload-free request refusal."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


@dataclass(frozen=True, slots=True, repr=False)
class EnrollmentRequest:
    operation: uuid.UUID
    label: str
    client_key: bytes
    profile: tuple[str, str, str] | None = None
    app_version: str | None = None

    @classmethod
    def read(cls, payload):
        """Admit the exact candidate shape without treating a key as proof."""
        try:
            if type(payload) is not bytes or not 0 < len(payload) <= MAX_REQUEST_BYTES:
                raise ValueError()
            document = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
            if type(document) is not dict or not _FIELDS <= set(document) <= _FIELDS | {
                "profile",
                "app_version",
            }:
                raise ValueError()
            if type(document["version"]) is not int or document["version"] != 1:
                raise ValueError()
            operation, label, encoded = (
                document["operation"],
                document["label"],
                document["client_key"],
            )
            if type(operation) is not str or len(operation) != 36:
                raise ValueError()
            parsed = uuid.UUID(operation)
            if parsed.version != 4 or str(parsed) != operation:
                raise ValueError()
            if (
                type(label) is not str
                or not label
                or label.strip() != label
                or len(label.encode("utf-8")) > 128
                or any(unicodedata.category(char).startswith("C") for char in label)
            ):
                raise ValueError()
            if type(encoded) is not str or not _KEY_PATTERN.fullmatch(encoded):
                raise ValueError()
            key = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
            if len(key) < 32 or base64.urlsafe_b64encode(key).rstrip(b"=").decode() != encoded:
                raise ValueError()
            display = None
            if "profile" in document:
                from .connected_customization import profile

                value = profile(document["profile"])
                display = (value["name"], value["accent"], value["preview"])
            reported = None
            if "app_version" in document:
                from .connected_client_version import version

                reported = version(document["app_version"])
            return cls(parsed, label, key, display, reported)
        except ValueError, RecursionError, ApprovalError:
            raise EnrollmentRequestError("invalid_enrollment_request") from None


@dataclass(frozen=True, slots=True, repr=False)
class EnrollmentConsent:
    user: str
    token: str
    policy_revision: int
    automatic: bool = False

    @classmethod
    def read(cls, value):
        if (
            type(value) is not dict
            or set(value) != {"user", "token", "policy_revision", "automatic"}
            or any(
                type(value[key]) is not str
                or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value[key]) is None
                for key in ("user", "token")
            )
            or type(value["policy_revision"]) is not int
            or not 0 <= value["policy_revision"] < 2**63 - 1
            or type(value["automatic"]) is not bool
        ):
            raise ValueError("Invalid enrollment consent.")
        return cls(**value)

    def as_data(self):
        return dict(
            user=self.user,
            token=self.token,
            policy_revision=self.policy_revision,
            automatic=self.automatic,
        )


@dataclass(frozen=True, slots=True, repr=False)
class PendingEnrollment:
    request_id: uuid.UUID
    request: EnrollmentRequest
    expires: float | None
    proved: bool = False
    consent: EnrollmentConsent | None = None
    delivered_token: str | None = None
    denied: bool = False
    completed: bool = False


class PendingEnrollments:
    """One bounded process generation. Records authorize no reads or mutations."""

    def __init__(self, clock=time.monotonic, *, store=None, notify=None):
        self._clock = clock
        self._records = {}
        self._store, self._notify = store, notify
        self._saved = []
        self._save_lock = asyncio.Lock()
        self._decision_waiters = {}

    async def restore(self):
        if self._store is None:
            return
        rows = await self._store.async_load()
        if rows is None:
            return
        if type(rows) is not list or len(rows) > MAX_PENDING:
            raise ValueError("Invalid enrollment storage.")
        restored = {}
        request_ids = set()
        for row in rows:
            if type(row) is not dict or not {"id", "request"} <= set(row) <= {
                "id",
                "request",
                "consent",
                "delivered_token",
            }:
                raise ValueError("Invalid enrollment storage.")
            request = EnrollmentRequest.read(json.dumps(row["request"]).encode())
            identity = _canonical_uuid(row["id"])
            if request.operation in restored or identity in request_ids:
                raise ValueError("Duplicate enrollment storage record.")
            consent = EnrollmentConsent.read(row["consent"]) if "consent" in row else None
            delivered = row.get("delivered_token")
            if "delivered_token" in row and (
                consent is None
                or type(delivered) is not str
                or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", delivered) is None
            ):
                raise ValueError("Invalid enrollment delivery binding.")
            restored[request.operation] = PendingEnrollment(
                identity, request, None, proved=True, consent=consent, delivered_token=delivered
            )
            request_ids.add(identity)
        self._records, self._saved = restored, rows
        if self._notify is not None:
            self._notify(bool(self.reviewable()))

    async def flush(self):
        """Retain proved requests and approval references; never persist a credential."""
        if self._store is None:
            return
        async with self._save_lock:
            rows = []
            for record in self._records.values():
                if not record.proved or record.denied or record.completed:
                    continue
                request = record.request
                value = {
                    "version": 1,
                    "operation": str(request.operation),
                    "label": request.label,
                    "client_key": base64.urlsafe_b64encode(request.client_key)
                    .rstrip(b"=")
                    .decode(),
                }
                if request.profile is not None:
                    value["profile"] = dict(
                        zip(("name", "accent", "preview"), request.profile, strict=True)
                    )
                if request.app_version is not None:
                    value["app_version"] = request.app_version
                rows.append(
                    {
                        "id": str(record.request_id),
                        "request": value,
                        **(
                            {"consent": record.consent.as_data()}
                            if record.consent is not None
                            else {}
                        ),
                        **(
                            {"delivered_token": record.delivered_token}
                            if record.delivered_token is not None
                            else {}
                        ),
                    }
                )
            if rows != self._saved:
                await self._store.async_save(rows)
                self._saved = rows
                if self._notify is not None:
                    self._notify(bool(self.reviewable()))

    def begin(self, payload):
        """Idempotently admit one exact operation without extending its lifetime."""
        request = EnrollmentRequest.read(payload)
        now = self._clock()
        self._records = {
            operation: record
            for operation, record in self._records.items()
            if record.expires is None or now < record.expires + RETAIN_SECONDS
        }
        original = self._records.get(request.operation)
        if original is not None:
            if original.request != request:
                raise EnrollmentRequestError("enrollment_operation_conflict")
            if original.denied:
                raise EnrollmentRequestError("enrollment_denied")
            if original.expires is not None and now >= original.expires:
                raise EnrollmentRequestError("enrollment_expired")
            return original
        if len(self._records) >= MAX_PENDING:
            raise EnrollmentRequestError("enrollment_capacity")
        record = PendingEnrollment(uuid.uuid4(), request, now + PENDING_SECONDS)
        self._records[request.operation] = record
        return record

    def reviewable(self, *, include_approved=False):
        """Return active proved request metadata for an already-authorized reviewer."""
        return [
            {
                "request": str(record.request_id),
                "label": record.request.label,
                **({"approved": True} if record.consent is not None else {}),
                **(
                    {
                        "profile": dict(
                            zip(("name", "accent", "preview"), record.request.profile, strict=True)
                        )
                    }
                    if record.request.profile is not None
                    else {}
                ),
            }
            for record in self._records.values()
            if record.proved
            and (include_approved or record.consent is None)
            and not record.denied
            and not record.completed
        ]

    def approve(self, request_id, consent):
        """Capture one exact proved request's authorization; issue nothing."""
        try:
            request_id = _canonical_uuid(request_id)
        except ValueError:
            raise EnrollmentRequestError("invalid_enrollment_request") from None
        for operation, record in self._records.items():
            if record.request_id != request_id:
                continue
            if not record.proved or record.denied or not self.current(record):
                break
            if record.consent is not None:
                if record.consent != consent:
                    raise EnrollmentRequestError("enrollment_operation_conflict")
                return record
            approved = replace(record, consent=consent, expires=None)
            self._records[operation] = approved
            self._wake_decision_waiters(operation)
            return approved
        raise EnrollmentRequestError("enrollment_expired")

    def deny(self, request_id):
        """Cancel a proved request, including an approval awaiting pairing completion."""
        try:
            request_id = _canonical_uuid(request_id)
        except ValueError:
            raise EnrollmentRequestError("invalid_enrollment_request") from None
        for operation, record in self._records.items():
            if record.request_id == request_id and record.proved and not record.completed:
                if record.denied:
                    return record
                denied = replace(record, denied=True, expires=self._clock())
                self._records[operation] = denied
                self._wake_decision_waiters(operation)
                return denied
        raise EnrollmentRequestError("enrollment_not_approved")

    def _wake_decision_waiters(self, operation):
        for waiter in self._decision_waiters.get(operation, ()):
            waiter.set()

    async def wait_for_decision(self, record, timeout):
        """Wake a verified claim when this request is decided."""
        if not self.current(record) or record.consent is not None:
            return
        operation = record.request.operation
        waiter = asyncio.Event()
        waiters = self._decision_waiters.setdefault(operation, set())
        waiters.add(waiter)
        try:
            async with asyncio.timeout(timeout):
                await waiter.wait()
        except TimeoutError:
            pass
        finally:
            waiters.remove(waiter)
            if not waiters:
                del self._decision_waiters[operation]

    def delivery_request(self, payload):
        """Decode the exact claim and capture the current immutable pending row."""
        try:
            if type(payload) is not bytes or not 0 < len(payload) <= MAX_REQUEST_BYTES:
                raise ValueError()
            document = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
            if (
                type(document) is not dict
                or set(document) != {"version", "operation", "request", "delivery_key", "signature"}
                or type(document["version"]) is not int
                or document["version"] != 1
            ):
                raise ValueError()
            operation = _canonical_uuid(document["operation"])
            request_id = _canonical_uuid(document["request"])
            delivery = _decode_field(document["delivery_key"], _KEY_PATTERN)
            signature = _decode_field(document["signature"], re.compile(r"[A-Za-z0-9_-]{11,96}"))
        except ValueError, RecursionError:
            raise EnrollmentRequestError("invalid_enrollment_request") from None
        record = self._records.get(operation)
        if record is not None and record.request_id == request_id and record.denied:
            raise EnrollmentRequestError("enrollment_denied")
        if record is None or record.request_id != request_id or not self.current(record):
            raise EnrollmentRequestError("enrollment_expired")
        if not record.proved:
            raise EnrollmentRequestError("enrollment_claim_unproved")
        return record, delivery, signature

    def record_delivery(self, record, token_id):
        """Bind issuance to one exact live request and the minted HA token ID."""
        if (
            not self.current(record)
            or record.consent is None
            or record.delivered_token is not None
            or type(token_id) is not str
            or not token_id
        ):
            raise EnrollmentRequestError("enrollment_delivery_uncertain")
        delivered = replace(record, delivered_token=token_id)
        self._records[record.request.operation] = delivered
        return delivered

    def pairing_delivery(self, operation, client, token_id, user_id):
        """Find consent for the one initial pairing mutation named by this enrollment."""
        try:
            identity = uuid.UUID(hex=operation)
            if identity.hex != operation or identity.version != 4:
                return None
        except ValueError, TypeError, AttributeError:
            return None
        record = self._records.get(identity)
        if (
            record is None
            or not self.current(record)
            or record.consent is None
            or not record.delivered_token
            or record.delivered_token != token_id
            or record.consent.user != user_id
            or record.request_id.hex != client
        ):
            return None
        return record

    def complete_pairing(self, record):
        """Retire a settled pairing while retaining a bounded replay marker."""
        if not self.current(record) or record.consent is None or record.delivered_token is None:
            raise EnrollmentRequestError("enrollment_delivery_uncertain")
        self._records[record.request.operation] = replace(
            record, completed=True, expires=self._clock()
        )

    def current(self, record):
        return (
            self._records.get(record.request.operation) is record
            and not record.denied
            and not record.completed
            and (record.expires is None or self._clock() < record.expires)
        )

    def prove(self, payload, verify):
        """Verify a key challenge for the exact live request; grant no authority."""
        try:
            if type(payload) is not bytes or not 0 < len(payload) <= MAX_REQUEST_BYTES:
                raise ValueError()
            document = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
            if (
                type(document) is not dict
                or set(document) != {"version", "operation", "request", "signature"}
                or type(document["version"]) is not int
                or document["version"] != 1
            ):
                raise ValueError()
            operation = _canonical_uuid(document["operation"])
            request_id = _canonical_uuid(document["request"])
            encoded = document["signature"]
            if type(encoded) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{11,96}", encoded):
                raise ValueError()
            signature = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
            if base64.urlsafe_b64encode(signature).rstrip(b"=").decode() != encoded:
                raise ValueError()
        except ValueError, RecursionError:
            raise EnrollmentRequestError("invalid_enrollment_request") from None
        record = self._records.get(operation)
        if record is not None and record.request_id == request_id and record.denied:
            raise EnrollmentRequestError("enrollment_denied")
        if record is None or record.request_id != request_id or not self.current(record):
            raise EnrollmentRequestError("enrollment_expired")
        transcript = client_proof_message(operation, request_id, record.request.client_key)
        if not verify(record.request.client_key, transcript, signature):
            raise EnrollmentRequestError("invalid_enrollment_proof")
        if not record.proved:
            record = replace(record, proved=True, expires=None)
            self._records[operation] = record
        return record


def _canonical_uuid(value):
    if type(value) is not str or len(value) != 36:
        raise ValueError()
    parsed = uuid.UUID(value)
    if parsed.version != 4 or str(parsed) != value:
        raise ValueError()
    return parsed


def client_proof_message(operation, request_id, client_key):
    """The byte-exact challenge uses canonical UUIDs and the received key hash."""
    key_hash = hashlib.sha256(client_key).hexdigest()
    return f"vestahome-enrollment-client-proof-v1\n{operation}\n{request_id}\n{key_hash}\n".encode(
        "ascii"
    )


def _decode_field(value, pattern):
    if type(value) is not str or not pattern.fullmatch(value):
        raise ValueError()
    decoded = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if base64.urlsafe_b64encode(decoded).rstrip(b"=").decode() != value:
        raise ValueError()
    return decoded
