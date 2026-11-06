"""Create-only first-use originals and explicit completion, never state repair."""

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from .gateway_approval_store import _off_loop, _plain
from .gateway_approvals import ApprovalError
from .gateway_authorization import _identity
from .gateway_commit_store import CommitCheckpointStore
from .gateway_identity import ExpectedCheckpoint
from .gateway_identity_store import IdentityStore
from .gateway_ledger_store import LedgerStore
from .gateway_pairing_json import _pairs
from .library_adoption_snapshot import snapshot

INTENT = "provisioning.json"
COMPLETE = "provisioned.json"
MAX_BYTES = 4096


def library_collection(repository):
    _off_loop()
    from .library_catalog_repository import CatalogRepository
    from .library_repository import SqliteLibrary

    # Metadata-only installation admission, never an unguarded content mutation.
    selected = repository.repository
    if isinstance(selected, CatalogRepository):
        transaction = CatalogRepository._transaction
    elif isinstance(selected, SqliteLibrary):
        transaction = SqliteLibrary._transaction
    else:
        raise ApprovalError()
    return transaction(
        selected,
        lambda catalog: catalog.connection.execute(
            "SELECT collection_id FROM collection"
        ).fetchone()[0],
        write=False,
    )


@dataclass(frozen=True, slots=True, repr=False)
class ProvisionTarget:
    directory: Path
    checkpoint: Path
    origin: str
    collection: str

    def binding(self):
        data = [str(self.directory), str(self.checkpoint), self.origin, self.collection]
        return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()


def _uuid(value):
    try:
        if (
            type(value) is not str
            or len(value) != 36
            or str(UUID(value)) != value
            or UUID(value).int == 0
        ):
            raise ApprovalError()
        return value
    except ValueError, TypeError:
        raise ApprovalError() from None


def _read(path):
    _parents(path)
    _plain(path)
    if path.stat().st_size > MAX_BYTES:
        raise ApprovalError()
    with path.open("rb") as source:
        data = source.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ApprovalError()
    value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs)
    if type(value) is not dict:
        raise ApprovalError()
    return value


def _write(path, value):
    _parents(path)
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    if len(data) > MAX_BYTES:
        raise ApprovalError()
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    _sync_dir(path.parent)


def _sync_dir(path):
    if os.name == "posix":
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _parents(path):
    for parent in path.parents:
        _plain(parent, directory=True)


def _absent(path):
    _parents(path)
    if path.exists() or path.is_symlink():
        raise ApprovalError()


def original(target):
    """Read an original and its receipt; neither constitutes current authority."""
    _off_loop()
    _parents(target.directory)
    if not target.directory.exists():
        return None
    _plain(target.directory, directory=True)
    intent = target.directory / INTENT
    if not intent.exists() and not intent.is_symlink():
        if (target.directory / COMPLETE).exists() or (target.directory / COMPLETE).is_symlink():
            raise ApprovalError()
        return {"state": "existing", "operation": None}
    value = _read(intent)
    if (
        set(value) != {"version", "operation", "binding", "actor", "collection"}
        or type(value["version"]) is not int
        or value["version"] != 1
        or _uuid(value["operation"]) != value["operation"]
        or value["binding"] != target.binding()
        or _identity(value["actor"]) != value["actor"]
        or _uuid(value["collection"]) != target.collection
    ):
        raise ApprovalError()
    marker = target.directory / COMPLETE
    state = "incomplete"
    if marker.exists() or marker.is_symlink():
        complete = _read(marker)
        if type(complete.get("version")) is not int or complete != {
            "version": 1,
            "operation": value["operation"],
            "binding": value["binding"],
        }:
            raise ApprovalError()
        state = "complete"
    return {"state": state, "operation": value["operation"]}


def require_complete(directory, configuration):
    """A journaled first use cannot fall back to legacy store admission."""
    intent, marker = directory / INTENT, directory / COMPLETE
    if not any(path.exists() or path.is_symlink() for path in (intent, marker)):
        return
    value = _read(intent)
    collection = _uuid(value.get("collection"))
    target = ProvisionTarget(
        directory, configuration.checkpoint_directory, configuration.origin, collection
    )
    if original(target)["state"] != "complete":
        raise ApprovalError()


def inspect(target, receipts, operation=None):
    state = original(target)
    if state is None:
        _absent(target.directory)
        _absent(target.checkpoint)
        _absent(receipts.path)
        _absent(receipts.marker)
        for suffix in ("-journal", "-wal", "-shm"):
            _absent(receipts.path.with_name(receipts.path.name + suffix))
        state = {"state": "fresh", "operation": None}
    if operation is not None and state["operation"] != _uuid(operation):
        return {"state": "unknown", "operation": operation}
    return state


def _verify_empty(target, repository, receipts):
    identities = IdentityStore(target.directory / "identity", target.origin)
    identity = identities.load()
    if identity is None or identity.revision != 1:
        raise ApprovalError()
    ledger = LedgerStore(
        target.directory / "ledger", target.origin, identity.coordinator, identity.history
    )
    if not ledger._exists():
        raise ApprovalError()
    state = ledger.load()
    if state != ledger._initial:
        raise ApprovalError()
    checkpoints = CommitCheckpointStore(
        target.checkpoint, target.origin, identity.coordinator, first_use=False
    )
    checkpoints.require_separate_paths(identities.directory, ledger.directory)
    record = checkpoints.load()
    if (
        record.revision != 1
        or record.pending is not None
        or record.checkpoint != ExpectedCheckpoint.capture(identity, state)
    ):
        raise ApprovalError()
    adoption, rows = snapshot(repository, receipts)
    if adoption != (1, target.collection, 0, 0) or rows:
        raise ApprovalError()


def _boundary(_stage):
    """Fault-injection boundary; production has no callback or private payload."""


def provision(target, repository, receipts, operation, actor, fence, *, identity_context=None):
    """One permitted first use; partial failure is retained and never restarted."""
    _off_loop()
    _uuid(operation)
    retained_identity = None
    if identity_context is not None:
        from .gateway_identity import CoordinatorIdentity

        if (
            type(identity_context) is not tuple
            or len(identity_context) != 3
            or identity_context[2] != target.collection
        ):
            raise ApprovalError()
        retained_identity = CoordinatorIdentity(target.origin, *identity_context[:2])
    if library_collection(repository) != target.collection:
        raise ApprovalError()
    if inspect(target, receipts)["state"] != "fresh":
        raise ApprovalError()
    fence.claim()
    target.directory.mkdir(mode=0o700)
    _sync_dir(target.directory.parent)
    _write(
        target.directory / INTENT,
        {
            "version": 1,
            "operation": operation,
            "binding": target.binding(),
            "actor": actor,
            "collection": target.collection,
        },
    )
    _boundary("intent")
    identities = IdentityStore(target.directory / "identity", target.origin)
    if identities.load() is not None:
        raise ApprovalError()
    identity = identities.initialize(identity=retained_identity)
    _boundary("identity")
    ledger = LedgerStore(
        target.directory / "ledger", target.origin, identity.coordinator, identity.history
    )
    ledger.load()
    state = ledger.initialize()
    _boundary("ledger")
    checkpoints = CommitCheckpointStore(
        target.checkpoint, target.origin, identity.coordinator, first_use=True
    )
    checkpoints.require_separate_paths(identities.directory, ledger.directory)
    initial = checkpoints.load()
    checkpoints.save(initial, initial.seed(ExpectedCheckpoint.capture(identity, state)))
    _boundary("checkpoint")
    receipts.initialize(target.collection, new_only=True)
    _boundary("receipts")
    _verify_empty(target, repository, receipts)
    _sync_dir(target.checkpoint.parent)
    _write(
        target.directory / COMPLETE,
        {"version": 1, "operation": operation, "binding": target.binding()},
    )
    _boundary("complete")
    return original(target)


def reconcile(target, repository, receipts, operation, fence):
    """Seal only a fully matching original set; never create any missing store."""
    state = inspect(target, receipts, _uuid(operation))
    if state["state"] == "complete":
        return state
    if state["state"] != "incomplete":
        raise ApprovalError()
    _verify_empty(target, repository, receipts)
    fence.claim()
    _write(
        target.directory / COMPLETE,
        {"version": 1, "operation": operation, "binding": target.binding()},
    )
    return original(target)
