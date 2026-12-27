"""Create-only first-use originals and explicit completion, never state repair."""

import hashlib
import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from .domain.library import LibraryError
from .gateway_approval_store import _off_loop, _plain
from .gateway_approvals import ApprovalError
from .gateway_commit_store import CommitCheckpointStore
from .gateway_identity import ExpectedCheckpoint
from .gateway_identity_store import IdentityStore
from .gateway_ledger_store import LedgerStore
from .gateway_pairing_binding import _id

DATABASE = "provisioning.sqlite3"
APPLICATION_ID = 0x56484746
SCHEMA_VERSION = 1
MAX_BYTES = 64 * 1024
SCHEMA = (
    "CREATE TABLE provisioning(singleton INTEGER PRIMARY KEY CHECK(singleton=1),"
    "operation TEXT NOT NULL CHECK(length(operation)=36),"
    "binding TEXT NOT NULL CHECK(length(binding)=64),"
    "actor TEXT NOT NULL CHECK(length(actor) BETWEEN 1 AND 128),"
    "collection TEXT NOT NULL CHECK(length(collection)=36),"
    "completed INTEGER NOT NULL CHECK(completed IN (0,1))) STRICT"
)


def run_provisioning(call):
    """Report provisioning refusal without invalidating the Library worker."""
    try:
        return call()
    except Exception:
        raise LibraryError("gateway_provisioning_unavailable") from None


def library_collection(repository):
    _off_loop()
    from .library_catalog_repository import CatalogRepository
    from .library_installation import InstallationRepository, resolve_connected_repository

    # Metadata-only installation admission, never an unguarded content mutation.
    if type(repository) is not InstallationRepository:
        raise ApprovalError()
    selected = resolve_connected_repository(repository)
    if selected is None:
        raise ApprovalError()
    return CatalogRepository._transaction(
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
        digest = hashlib.sha256()
        for field in (str(self.directory), str(self.checkpoint), self.origin, self.collection):
            data = field.encode("utf-8")
            digest.update(len(data).to_bytes(4, "big"))
            digest.update(data)
        return digest.hexdigest()


@dataclass(frozen=True, slots=True, repr=False)
class _Original:
    operation: str
    binding: str
    actor: str
    collection: str
    completed: int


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


def _journal(directory):
    _parents(directory)
    if not directory.exists() and not directory.is_symlink():
        return None
    _plain(directory, directory=True)
    path = directory / DATABASE
    if not path.exists() and not path.is_symlink():
        return None
    _plain(path)
    return path


def _check_file(path):
    # Refuse foreign headers and unsafe rollback artifacts before SQLite can recover them.
    if not 100 <= _plain(path).st_size <= MAX_BYTES:
        raise ApprovalError()
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        header = stream.read(100)
    if (
        len(header) != 100
        or header[:16] != b"SQLite format 3\0"
        or int.from_bytes(header[60:64], "big") != SCHEMA_VERSION
        or int.from_bytes(header[68:72], "big") != APPLICATION_ID
    ):
        raise ApprovalError()
    for suffix in ("-journal", "-wal", "-shm"):
        try:
            metadata = _plain(path.with_name(path.name + suffix))
        except FileNotFoundError:
            continue
        if suffix != "-journal" or metadata.st_size > MAX_BYTES:
            raise ApprovalError()


@contextmanager
def _transaction(path, *, write=False, fresh=False):
    try:
        if not fresh:
            _check_file(path)
        with closing(
            sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, autocommit=True, timeout=0.25)
        ) as connection:
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 8192)
            connection.execute("PRAGMA trusted_schema=OFF")
            if connection.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                raise ApprovalError()
            if write:
                connection.execute("PRAGMA synchronous=EXTRA")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection
            connection.execute("COMMIT")
    except OSError, sqlite3.Error, ValueError:
        raise ApprovalError() from None


def _read(connection):
    if (
        connection.execute("PRAGMA application_id").fetchone() != (APPLICATION_ID,)
        or connection.execute("PRAGMA user_version").fetchone() != (SCHEMA_VERSION,)
        or connection.execute("SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
        != [("provisioning", SCHEMA)]
        or connection.execute("PRAGMA quick_check(1)").fetchone() != ("ok",)
    ):
        raise ApprovalError()
    rows = connection.execute(
        "SELECT operation,binding,actor,collection,completed FROM provisioning WHERE singleton=1"
    ).fetchall()
    if len(rows) != 1:
        raise ApprovalError()
    record = _Original(*rows[0])
    if (
        _uuid(record.operation) != record.operation
        or _uuid(record.collection) != record.collection
        or not _id(record.actor)
        or type(record.completed) is not int
        or record.completed not in (0, 1)
        or type(record.binding) is not str
        or len(record.binding) != 64
        or any(bit not in "0123456789abcdef" for bit in record.binding)
    ):
        raise ApprovalError()
    return record


def _check_target(record, target):
    if (record.binding, record.collection) != (target.binding(), target.collection):
        raise ApprovalError()


def _reserve(target, operation, actor):
    path = target.directory / DATABASE
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    with _transaction(path, write=True, fresh=True) as connection:
        connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
        connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        connection.execute(SCHEMA)
        connection.execute(
            "INSERT INTO provisioning VALUES(1,?,?,?,?,0)",
            (operation, target.binding(), actor, target.collection),
        )
        _boundary("before_intent_commit")
    _sync_dir(target.directory)


def _complete(target, operation):
    path = _journal(target.directory)
    if path is None:
        raise ApprovalError()
    with _transaction(path, write=True) as connection:
        record = _read(connection)
        _check_target(record, target)
        if record.operation != operation:
            raise ApprovalError()
        if not record.completed:
            connection.execute("UPDATE provisioning SET completed=1 WHERE singleton=1")
            _boundary("before_complete_commit")
    _sync_dir(target.directory)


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
    path = _journal(target.directory)
    if path is None:
        if target.directory.is_dir():
            return {"state": "existing", "operation": None}
        return None
    with _transaction(path) as connection:
        record = _read(connection)
        _check_target(record, target)
        return {
            "state": "complete" if record.completed else "incomplete",
            "operation": record.operation,
        }


def require_complete(directory, configuration):
    """Require the current exact provisioning original when the record is present."""
    _off_loop()
    path = _journal(directory)
    if path is None:
        return
    with _transaction(path) as connection:
        record = _read(connection)
        target = ProvisionTarget(
            directory, configuration.checkpoint_directory, configuration.origin, record.collection
        )
        _check_target(record, target)
        if not record.completed:
            raise ApprovalError()


def inspect(target, operation=None):
    state = original(target)
    if state is None:
        _absent(target.directory)
        _absent(target.checkpoint)
        state = {"state": "fresh", "operation": None}
    if operation is not None and state["operation"] != _uuid(operation):
        return {"state": "unknown", "operation": operation}
    return state


def _verify_empty(target):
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


def _boundary(_stage):
    """Fault-injection boundary; production has no callback or private payload."""


def provision(target, repository, operation, actor, fence, *, identity_context=None):
    """One permitted first use; partial failure is retained and never restarted."""
    _off_loop()
    _uuid(operation)
    if not _id(actor):
        raise ApprovalError()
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
    if inspect(target)["state"] != "fresh":
        raise ApprovalError()
    fence.claim()
    target.directory.mkdir(mode=0o700)
    _sync_dir(target.directory.parent)
    _reserve(target, operation, actor)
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
    _verify_empty(target)
    _sync_dir(target.checkpoint.parent)
    _complete(target, operation)
    _boundary("complete")
    return original(target)


def reconcile(target, repository, operation, fence):
    """Seal only a fully matching original set; never create any missing store."""
    state = inspect(target, _uuid(operation))
    if state["state"] == "complete":
        return state
    if state["state"] != "incomplete":
        raise ApprovalError()
    if library_collection(repository) != target.collection:
        raise ApprovalError()
    _verify_empty(target)
    fence.claim()
    _complete(target, operation)
    return original(target)
