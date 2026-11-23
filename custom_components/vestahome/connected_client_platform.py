"""Optional presentation data kept outside the backwards-compatible role file."""

import hashlib
import json
import re

from .computer_policy import ComputerPolicyStore
from .gateway_approval_store import _off_loop, _plain
from .gateway_approvals import ApprovalError


def platform(value):
    if type(value) is not str or value not in ("Windows", "macOS"):
        raise ApprovalError()
    return value


def enrollment_key(client, row):
    # Bind to the current enrollment without copying its private identifiers.
    fields = (client, row["user"], row["token"])
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


class ClientPlatformStore(ComputerPolicyStore):
    marker_bytes = b"client-platform-v1\n"

    def __init__(self, role_store):
        super().__init__(role_store.path.with_suffix(".client-platform.json"))

    @staticmethod
    def initial():
        return {"version": 1, "revision": 0, "platforms": {}}

    @staticmethod
    def validate(value):
        if (
            type(value) is not dict
            or set(value) != {"version", "revision", "platforms"}
            or type(value["version"]) is not int
            or value["version"] != 1
            or type(value["revision"]) is not int
            or not 0 <= value["revision"] < 2**63 - 1
            or type(value["platforms"]) is not dict
            or len(value["platforms"]) > 256
        ):
            raise ApprovalError()
        for key, entry in value["platforms"].items():
            if (
                re.fullmatch("[0-9a-f]{64}", key) is None
                or type(entry) is not dict
                or set(entry) != {"platform", "role_revision"}
                or type(entry["role_revision"]) is not int
                or not 0 < entry["role_revision"] < 2**63 - 1
            ):
                raise ApprovalError()
            platform(entry["platform"])
        return value

    def _read(self):
        _off_loop()
        try:
            _plain(self.path)
        except FileNotFoundError:
            # An interrupted first replace may have left only the marker.
            # This optional display cache can be rebuilt by an approved report.
            for parent in self.path.parents:
                try:
                    _plain(parent, directory=True)
                except FileNotFoundError:
                    pass
            try:
                _plain(self.marker)
            except FileNotFoundError:
                return self.initial()
            if self.marker.read_bytes() == self.marker_bytes:
                return self.initial()
            raise ApprovalError() from None
        return super()._read()

    def display(self, roles):
        if roles["restore_pending"]:
            return {}
        try:
            entries = self.read()["platforms"]
        except ApprovalError, OSError, ValueError:
            return {}
        reported = {}
        for client, row in roles["computers"].items():
            entry = entries.get(enrollment_key(client, row))
            if entry is not None and entry["role_revision"] <= roles["revision"]:
                reported[client] = entry["platform"]
        return reported

    def record(self, roles, client, reported, before_commit):
        current = self.read()
        key = enrollment_key(client, roles["computers"][client])
        entry = {"platform": reported, "role_revision": roles["revision"] + 1}
        if current["platforms"].get(key) == entry:
            # The prior report staged metadata but did not advance the role revision.
            before_commit()
            return
        keys = {enrollment_key(name, row) for name, row in roles["computers"].items()}

        def change(value):
            value["platforms"] = {
                name: entry for name, entry in value["platforms"].items() if name in keys
            }
            value["platforms"][key] = entry

        self.change(current["revision"], change, before_commit, refresh_scopes=())
