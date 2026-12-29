"""First-release group-role authority backed by retained SQLite rows.

Explicit trusted-host composition only: no default path, v1 upgrade or reset.
Every write requires a live host authority callback immediately before commit.
The host serializes and drains work. The SQLite transaction supplies the
compare-and-save boundary even across independently opened owners.
"""

import json
import unicodedata
from pathlib import Path
from types import MappingProxyType
from uuid import uuid4

from .computer_policy import AUTHORITY_REFRESH_SCOPES, _io_failure
from .connected_role_rows import (
    ROLE_DATABASE,
    decode_role_rows,
    open_role_rows,
    read_role_rows,
    write_role_rows,
)
from .domain.connected_access import ROLES, Principal, group_identity
from .gateway_approvals import ApprovalError
from .gateway_authorization import _identity
from .library_read_timing import policy_stage
from .refresh_changes import changed


def initial():
    return dict(
        version=2,
        revision=0,
        auto_approve=False,
        restore_pending=False,
        groups={},
        computers={},
        aliases={},
        operations={},
    )


def _freeze_document(value):
    if type(value) is dict:
        return MappingProxyType({key: _freeze_document(part) for key, part in value.items()})
    if type(value) is list:
        return tuple(_freeze_document(part) for part in value)
    return value


def _copy_document(value):
    if type(value) is MappingProxyType:
        return {key: _copy_document(part) for key, part in value.items()}
    if type(value) is tuple:
        return [_copy_document(part) for part in value]
    return value


def validate(value):
    if type(value) is not dict or set(value) - {
        "client_versions",
        "client_labels",
        "client_platforms",
        "customizations",
        "customization_operations",
        "auto_approval",
        "category_permissions",
        "forgotten_computers",
        "schedule_revocations",
    } != set(initial()):
        raise ApprovalError()
    if type(value["version"]) is not int or value["version"] != 2:
        raise ApprovalError()
    if type(value["revision"]) is not int or not 0 <= value["revision"] < 2**63 - 1:
        raise ApprovalError()
    if any(type(value[key]) is not bool for key in ("auto_approve", "restore_pending")):
        raise ApprovalError()
    groups, computers = value["groups"], value["computers"]
    if type(groups) is not dict or type(computers) is not dict:
        raise ApprovalError()
    revocations = value.get("schedule_revocations", {})
    if type(revocations) is not dict or len(revocations) > 256:
        raise ApprovalError()
    for client, stamp in revocations.items():
        _identity(client)
        if type(stamp) is not int or not 0 < stamp <= value["revision"]:
            raise ApprovalError()
    forgotten = value.get("forgotten_computers", {})
    if type(forgotten) is not dict or any(
        client not in computers
        or retired is not True
        or type(computers[client]) is not dict
        or computers[client].get("approved") is not False
        for client, retired in forgotten.items()
    ):
        raise ApprovalError()
    labels = value.get("client_labels", {})
    if type(labels) is not dict or len(labels) > 256:
        raise ApprovalError()
    for client, label in labels.items():
        if (
            client not in computers
            or type(label) is not str
            or not label
            or label.strip() != label
            or any(unicodedata.category(char).startswith("C") for char in label)
            or len(label.encode("utf-8")) > 128
        ):
            raise ApprovalError()
    if (
        type(groups) is not dict
        or type(computers) is not dict
        or max(len(groups), len(computers)) > 256
    ):
        raise ApprovalError()
    for identity, role in groups.items():
        if not group_identity(identity) or type(role) is not str or role not in ROLES:
            raise ApprovalError()
    aliases, operations = value["aliases"], value["operations"]
    if (
        type(aliases) is not dict
        or len(aliases) > 256
        or type(operations) is not dict
        or len(operations) > 256
    ):
        raise ApprovalError()
    for source, target in aliases.items():
        if source not in groups or target not in groups or source == target or target in aliases:
            raise ApprovalError()
        if groups[source] != groups[target]:
            raise ApprovalError()
    from .connected_role_management import validate_operations

    validate_operations(operations, value["revision"])
    from .connected_client_version import validate_versions

    validate_versions(value)
    from .connected_customization import validate as validate_customizations

    validate_customizations(value)
    from .connected_auto_approval import validate as validate_auto_approval

    validate_auto_approval(value)

    if "category_permissions" in value:
        from .connected_category_permissions import validate as validate_permissions

        validate_permissions(value["category_permissions"])
    tokens = set()
    for client, row in computers.items():
        _identity(client)
        if type(row) is not dict or set(row) != {"user", "token", "approved", "group"}:
            raise ApprovalError()
        for field in ("user", "token"):
            _identity(row[field])
        if (
            type(row["approved"]) is not bool
            or type(row["group"]) is not str
            or row["group"] not in groups
        ):
            raise ApprovalError()
        binding = row["token"]
        if row["approved"] and binding in tokens:
            raise ApprovalError()
        if row["approved"]:
            tokens.add(binding)
    from .connected_client_platform import validate_platforms

    validate_platforms(value)
    if len(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()) > 262144:
        raise ApprovalError()
    return value


class ConnectedRoleStore:
    """Stable group authority and bounded display metadata; presentation grants no access."""

    initial = staticmethod(initial)
    validate = staticmethod(validate)
    filename = ROLE_DATABASE
    marker_bytes = b"roles-sqlite-v1\n"

    def __init__(self, path):
        self.path = Path(path)
        self.marker = self.path.with_suffix(".registered")
        self.execution_epoch = 0
        self._snapshot = None
        self._writing = False
        self._observed = False
        self._validated_rows = None
        self._validated_document = None
        if not self.path.is_absolute():
            raise ApprovalError()

    @property
    def snapshot(self):
        """Immutable validated cache for on-loop dispatch checks; never reads files."""
        return self._snapshot

    def read(self):
        return _copy_document(self.read_authority())

    def read_authority(self):
        """Freshly verified immutable input; callers must resolve authority anew."""
        with policy_stage("role_store"):
            try:
                with open_role_rows(self.path, self.marker, self.marker_bytes) as connection:
                    if connection is None:
                        if self._observed:
                            raise ApprovalError()
                        value = _freeze_document(self.initial())
                    else:
                        self._observed = True
                        value = self._decode_rows(read_role_rows(connection))
            except BaseException:
                self._clear_document_cache()
                raise
            if not self._writing and self._snapshot != value:
                self._snapshot = value
            return value

    def _clear_document_cache(self):
        self._validated_rows = self._validated_document = self._snapshot = None

    def _decode_rows(self, rows):
        # A fresh SQLite read owns the row image. Identical rows can reuse only
        # immutable decoding, never an authorization decision.
        if self._validated_document is not None and self._validated_rows == rows:
            return self._validated_document
        self._validated_document = _freeze_document(self.validate(decode_role_rows(rows)))
        self._validated_rows = rows
        return self._validated_document

    def change(self, expected, mutate, before_commit=None):
        # Synchronous dispatch guards observe revocation before the worker can commit.
        self.execution_epoch += 1
        return self._change(expected, mutate, before_commit)

    def change_presentation(
        self, expected, mutate, before_commit, *, refresh_scopes=AUTHORITY_REFRESH_SCOPES
    ):
        """Commit display metadata without advancing the authority execution fence."""

        def authority(value):
            keys = (
                *initial(),
                "auto_approval",
                "category_permissions",
                "forgotten_computers",
                "schedule_revocations",
            )
            return json.dumps({key: value.get(key) for key in keys}, sort_keys=True)

        def presentation_only(value):
            previous = authority(value)
            mutate(value)
            if previous != authority(value):
                raise ApprovalError()

        return self._change(
            expected, presentation_only, before_commit, refresh_scopes=refresh_scopes
        )

    def _change(self, expected, mutate, before_commit, *, refresh_scopes=AUTHORITY_REFRESH_SCOPES):
        if type(expected) is not int or expected < 0 or not callable(before_commit):
            raise ApprovalError()
        self._writing = True
        self._clear_document_cache()
        try:
            create = expected == 0 and not self._observed
            with open_role_rows(
                self.path, self.marker, self.marker_bytes, write=True, create=create
            ) as connection:
                if connection is None:
                    raise ApprovalError()
                initial = connection.execute("SELECT 1 FROM role_state").fetchone() is None
                if initial:
                    prior = None
                    if not create or self.marker.exists():
                        raise ApprovalError()
                    rows = ((0, 0, 0), (), (), (), (), (), ())
                    value = self.initial()
                else:
                    rows = read_role_rows(connection)
                    prior = self._decode_rows(rows)
                    value = _copy_document(prior)
                if value["revision"] != expected:
                    raise ApprovalError()
                prior_platforms = value.get("client_platforms", {}).copy()
                mutate(value)
                if prior_platforms:
                    from .connected_client_platform import discard_rebound_platforms

                    discard_rebound_platforms(value, prior_platforms)
                value["revision"] += 1
                if prior is not None:
                    # A revoke and immediate reapproval can both precede the next
                    # scheduler tick. Keep one durable fence per computer in the
                    # same commit, independent of transient session availability.
                    if prior.get("schedule_revocations", {}) != value.get(
                        "schedule_revocations", {}
                    ):
                        raise ApprovalError()
                    for client, old in prior["computers"].items():
                        new = value["computers"].get(client)
                        if old["approved"] and (
                            new is None
                            or not new.get("approved")
                            or new.get("user") != old["user"]
                            or new.get("token") != old["token"]
                            or canonical(value, new.get("group")) != canonical(value, old["group"])
                        ):
                            value.setdefault("schedule_revocations", {})[client] = value["revision"]
                self.validate(value)
                write_role_rows(connection, rows, value)
                before_commit()
            self._observed = True
            self._snapshot = _freeze_document(value)
            if refresh_scopes:
                changed(self, *refresh_scopes)
            return value
        except OSError as error:
            _io_failure("transaction", error)
            raise
        finally:
            self._writing = False
            try:
                self.read()
            except Exception:
                self._snapshot = None

    def enroll(self, expected, client, user, token, *, before_commit):
        """Fresh identity gets a new User group and remains pending approval."""
        for identity in (client, user, token):
            _identity(identity)
        group = str(uuid4())

        def update(value):
            if value["restore_pending"] or client in value["computers"]:
                raise ApprovalError()
            if any(row["token"] == token for row in value["computers"].values()):
                raise ApprovalError()
            value["groups"][group] = "User"
            value["computers"][client] = dict(user=user, token=token, group=group, approved=False)

        return self.change(expected, update, before_commit)

    def set_role(self, expected, group, role, *, before_commit):
        """HA management changes the one common role, not per-member overrides."""

        def update(value):
            if value["restore_pending"] or type(group) is not str or group not in value["groups"]:
                raise ApprovalError()
            if type(role) is not str or role not in ROLES:
                raise ApprovalError()
            target = canonical(value, group)
            for identity in value["groups"]:
                if canonical(value, identity) == target:
                    value["groups"][identity] = role

        return self.change(expected, update, before_commit)

    def set_approval(self, expected, client, approved, *, before_commit):
        """Explicit fresh approval/revocation; role and historical ownership remain."""

        def update(value):
            if (
                value["restore_pending"]
                or type(client) is not str
                or client not in value["computers"]
                or client in value.get("forgotten_computers", {})
            ):
                raise ApprovalError()
            if type(approved) is not bool:
                raise ApprovalError()
            value["computers"][client]["approved"] = approved

        return self.change(expected, update, before_commit)

    def resolve(self, client, user, token):
        """Resolve exact current enrollment; absence/restore/revocation never becomes User."""
        for identity in (client, user, token):
            _identity(identity)
        value = self.read()
        row = value["computers"].get(client)
        if value["restore_pending"] or row is None or not row["approved"]:
            raise ApprovalError()
        if (row["user"], row["token"]) != (user, token):
            raise ApprovalError()
        group = canonical(value, row["group"])
        return Principal(group, value["groups"][group])


def canonical(value, group):
    """Direct aliases preserve every historical owner/creator and never form chains."""
    return value["aliases"].get(group, group)
