"""Host-only revision-checked saved-board edits with actor-bound existing receipts.

No wire decoder, new schema, grant activation, device action or offline queue.
The caller must compose live content authority and the worker precommit fence.
"""

import hashlib
import json
from dataclasses import dataclass

from . import library_catalog_receipts, library_receipts
from .domain.library import LibraryError, _identity
from .domain.library_names import normalize_name
from .gateway_approvals import ApprovalError
from .gateway_authorization import GatewayAuthorizationError
from .gateway_authorization import _identity as actor_identity
from .gateway_commit_fence import CommitFence
from .gateway_identity import CoordinatorIdentity
from .gateway_snapshot_stamp import SnapshotStamp
from .library_catalog_repository import CatalogRepository
from .library_database import _off_loop
from .library_installation import InstallationRepository


@dataclass(frozen=True, slots=True, repr=False)
class LibraryMutationRequest:
    """Immutable host proposal: rename, move, or atomic name/category edit only."""

    stamp: SnapshotStamp
    command: str
    identity: str
    revision: int
    name: str | None = None
    category_id: str | None = None

    def __post_init__(self):
        if (
            type(self.stamp) is not SnapshotStamp
            or type(self.command) is not str
            or self.command not in {"rename", "move", "edit"}
            or type(self.revision) is not int
            or not 1 <= self.revision <= 2**63 - 1
        ):
            raise LibraryError("invalid_library_mutation")
        try:
            SnapshotStamp(
                self.stamp.coordinator,
                self.stamp.history,
                self.stamp.collection,
                self.stamp.generation,
            )
        except ValueError, TypeError:
            raise LibraryError("invalid_library_mutation") from None
        _identity(self.identity)
        if self.command in {"rename", "edit"}:
            normalize_name(self.name)
        elif self.name is not None:
            raise LibraryError("invalid_library_mutation")
        if self.command in {"move", "edit"}:
            _identity(self.category_id)
        elif self.category_id is not None:
            raise LibraryError("invalid_library_mutation")

    @property
    def arguments(self):
        values = {"identity": self.identity, "revision": self.revision}
        if self.command != "move":
            values["name"] = self.name
        if self.command != "rename":
            values["category_id"] = self.category_id
        return values


def validate_inputs(identity, binding, request, phase, token, fence):
    if type(request) is not LibraryMutationRequest:
        raise LibraryError("invalid_library_mutation")
    request.__post_init__()
    validate_context(identity, binding, request.stamp, phase, token, fence)


def validate_context(identity, binding, stamp, phase, token, fence):
    """Shared trusted-host binding and precommit-fence admission, never wire authority."""
    if (
        type(identity) is not CoordinatorIdentity
        or type(binding) is not tuple
        or len(binding) != 4
        or any(type(part) is not str or not 1 <= len(part) <= 128 for part in binding[:3])
        or type(binding[3]) is not int
        or not 1 <= binding[3] <= 2**63 - 1
        or type(stamp) is not SnapshotStamp
        or phase not in ("prepare", "execute", "reconcile")
        or type(phase) is not str
        or (phase == "prepare" and token is not None)
        or (phase != "prepare" and type(token) is not library_receipts.OperationToken)
        or (phase != "reconcile" and type(fence) is not CommitFence)
        or (phase == "reconcile" and fence is not None)
    ):
        raise LibraryError("invalid_library_mutation")
    try:
        identity.__post_init__()
        for part in binding[:3]:
            actor_identity(part)
    except ApprovalError, GatewayAuthorizationError:
        raise LibraryError("invalid_library_mutation") from None
    if (stamp.coordinator, stamp.history) != (
        identity.coordinator,
        identity.history,
    ):
        raise LibraryError("stale_library_snapshot")


def _request(identity, binding, request):
    arguments, fingerprint = library_catalog_receipts.request(
        request.command, (), request.arguments
    )
    context = (
        identity.origin,
        identity.coordinator,
        identity.history,
        identity.revision,
        *binding,
        request.stamp.collection,
        request.stamp.generation,
        fingerprint.hex(),
    )
    scoped = hashlib.sha256(
        b"gateway-library-edit-v1\0" + json.dumps(context).encode("utf-8")
    ).digest()
    return arguments, scoped


def mutate(repository, identity, binding, request, phase, token, fence):
    """One retained worker call; the existing transaction owns every receipt/edit."""
    _off_loop()
    validate_inputs(identity, binding, request, phase, token, fence)
    if type(repository) is InstallationRepository:
        repository = repository.repository
    if type(repository) is not CatalogRepository:
        raise LibraryError("unsupported_library_mutation")
    arguments, fingerprint = _request(identity, binding, request)

    def operation(catalog):
        collection = catalog.connection.execute("SELECT collection_id FROM collection").fetchone()[
            0
        ]
        if collection != request.stamp.collection:
            raise LibraryError("stale_library_snapshot")
        payload = None
        if phase != "prepare":
            original, payload = library_receipts.lookup(catalog.records, token)
            if original != fingerprint:
                raise LibraryError("operation_mismatch")
            if payload is not None:
                return library_receipts.decode_result(payload)
            if phase == "reconcile":
                return None
        if catalog.records.generation != request.stamp.generation:
            raise LibraryError("stale_library_snapshot")
        if phase == "prepare":
            return library_receipts.reserve(catalog.records, fingerprint)
        return library_catalog_receipts.execute(
            catalog,
            token,
            request.command,
            arguments,
            fingerprint,
            new_id=repository.new_id,
            now=repository.now,
        )

    try:
        return repository._transaction(
            operation,
            write=phase != "reconcile",
            before_commit=None if fence is None else fence.claim,
        )
    except ApprovalError:
        # Revocation is a denied operation, not corruption of the shared Library.
        raise LibraryError("gateway_unauthorized") from None
