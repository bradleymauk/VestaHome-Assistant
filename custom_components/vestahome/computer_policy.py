"""Private per-computer execution choices, never optional Library membership."""

import json
import logging
import os
import tempfile
from pathlib import Path

from .gateway_approval_store import _off_loop, _plain
from .gateway_approvals import ApprovalError
from .gateway_authorization import _identity
from .gateway_pairing_json import _pairs


def initial():
    return dict(
        version=1,
        revision=0,
        auto_approve=False,
        restore_pending=False,
        approver_user=None,
        approver_token=None,
        computers={},
    )


def validate(value):
    if type(value) is not dict or set(value) != set(initial()):
        raise ApprovalError()
    if type(value["version"]) is not int or value["version"] != 1:
        raise ApprovalError()
    if type(value["revision"]) is not int or not 0 <= value["revision"] < 2**63 - 1:
        raise ApprovalError()
    for key in ("auto_approve", "restore_pending"):
        if type(value[key]) is not bool:
            raise ApprovalError()
    for key in ("approver_user", "approver_token"):
        if value[key] is not None:
            _identity(value[key])
    rows = value["computers"]
    if type(rows) is not dict or len(rows) > 256:
        raise ApprovalError()
    for client, row in rows.items():
        _identity(client)
        if type(row) is not dict or set(row) != {
            "user",
            "token",
            "approved",
            "publishing",
            "scheduling",
        }:
            raise ApprovalError()
        for field in ("user", "token"):
            _identity(row[field])
        for field in ("approved", "publishing", "scheduling"):
            if type(row[field]) is not bool:
                raise ApprovalError()
    return value


_LOGGER = logging.getLogger(__name__)


def _replacement_attributes(source, destination):
    """Numeric metadata only; distinguish readonly attributes on a future failure."""
    attributes = []
    for path in (source, destination):
        value = -1
        if os.name == "nt" and path is not None:
            try:
                candidate = getattr(os.stat(path, follow_symlinks=False), "st_file_attributes", -1)
                if type(candidate) is int and 0 <= candidate <= 0xFFFFFFFF:
                    value = candidate
            except OSError:
                pass  # Diagnostic lookup must not replace the original I/O failure.
        attributes.append(value)
    return tuple(attributes)


def _io_failure(stage, error, replacement=None):
    # Fixed operation names and numeric codes, never paths/exception text.
    code = error.errno if type(error.errno) is int else 0
    native = getattr(error, "winerror", 0)
    native = native if type(native) is int else 0
    if replacement is not None:
        source, destination = _replacement_attributes(*replacement)
        _LOGGER.error(
            "Policy I/O failure: stage=%s code=%d native=%d source_attributes=%d destination_attributes=%d",
            stage,
            code,
            native,
            source,
            destination,
        )
    else:
        _LOGGER.error("Policy I/O failure: stage=%s code=%d native=%d", stage, code, native)


class ComputerPolicyStore:
    """Worker-owned CAS; unreadable or missing registered state never grants access."""

    initial = staticmethod(initial)
    validate = staticmethod(validate)
    marker_bytes = b"computers-v1\n"

    def __init__(self, path):
        self.path = Path(path)
        self.marker = self.path.with_suffix(".registered")
        self.observed = False

    def read(self):
        try:
            return self._read()
        except OSError as error:
            _io_failure("read", error)
            raise

    def _read(self):
        _off_loop()
        for path in (self.path, self.marker, *self.path.parents):
            try:
                _plain(path, directory=path in self.path.parents)
            except FileNotFoundError:
                pass
        if not self.path.exists():
            if self.observed or self.marker.exists():
                raise ApprovalError()
            return self.initial()
        self.observed = True
        if self.path.stat().st_size > 262144 or self.marker.read_bytes() != self.marker_bytes:
            raise ApprovalError()
        return self.validate(
            json.loads(self.path.read_text(encoding="utf-8"), object_pairs_hook=_pairs)
        )

    def change(self, expected, mutate, before_commit=None):
        current = self.read()
        if current["revision"] != expected:
            raise ApprovalError()
        value = json.loads(json.dumps(current))
        mutate(value)
        value["revision"] += 1
        data = json.dumps(self.validate(value), sort_keys=True, separators=(",", ":")).encode()
        temporary = None
        failed = False
        stage = "directory"
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            stage = "temporary"
            descriptor, temporary = tempfile.mkstemp(prefix=".computers-", dir=self.path.parent)
            stage = "write"
            try:
                stream = os.fdopen(descriptor, "wb")
            except BaseException:
                try:
                    os.close(descriptor)
                except OSError as error:
                    _io_failure("descriptor_cleanup", error)
                raise
            with stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            stage = "authority"
            if before_commit is not None:
                before_commit()
            stage = "marker"
            if not self.marker.exists():
                with self.marker.open("xb") as marker:
                    marker.write(self.marker_bytes)
                    marker.flush()
                    os.fsync(marker.fileno())
            stage = "replace"
            os.replace(temporary, self.path)
            from .refresh_changes import changed

            changed(self, "computers", "library", "schedules", "history", "boards")
            self.observed = True
            stage = "directory_sync"
            if os.name == "posix":
                handle = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(handle)
                finally:
                    os.close(handle)
            return value
        except BaseException as error:
            failed = True
            if isinstance(error, OSError):
                _io_failure(stage, error, (temporary, self.path) if stage == "replace" else None)
            raise
        finally:
            if temporary is not None:
                try:
                    Path(temporary).unlink(missing_ok=True)
                except OSError as error:
                    _io_failure("cleanup", error)
                    if not failed:
                        raise


def allows(snapshot, token, user, capability=None):
    if snapshot is None or snapshot["restore_pending"]:
        return False
    rows = [
        row
        for row in snapshot["computers"].values()
        if row["token"] == token and row["user"] == user and row["approved"]
    ]
    if len(rows) != 1 or capability not in {None, "publishing", "scheduling"}:
        return False
    if snapshot["version"] == 2:
        group = snapshot["aliases"].get(rows[0]["group"], rows[0]["group"])
        return snapshot["groups"].get(group) in {"User", "Owner", "Admin"}
    return snapshot["version"] == 1 and (capability is None or rows[0][capability])
