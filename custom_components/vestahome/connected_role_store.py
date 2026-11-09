"""First-release group-role schema using the retained computer-policy CAS store.

Explicit trusted-host composition only: no default path, v1 upgrade or reset.
Every write requires a live host authority callback immediately before commit.
The host must serialize/drain work as it does for ComputerPolicyStore; this
worker boundary never grants management rights to a calling computer.
"""

import json
import unicodedata
from types import MappingProxyType
from uuid import uuid4

from .computer_policy import ComputerPolicyStore
from .domain.connected_access import ROLES, Principal, group_identity
from .gateway_approvals import ApprovalError
from .gateway_authorization import _identity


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


def validate(value):
    if type(value) is not dict or set(value) - {
        "client_versions",
        "client_labels",
        "customizations",
        "customization_operations",
        "auto_approval",
        "category_permissions",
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
    if len(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()) > 262144:
        raise ApprovalError()
    return value


class ConnectedRoleStore(ComputerPolicyStore):
    """Stable group authority and bounded display metadata; presentation grants no access."""

    initial = staticmethod(initial)
    validate = staticmethod(validate)
    marker_bytes = b"computers-v2\n"

    def __init__(self, path):
        super().__init__(path)
        self.execution_epoch = 0
        self._snapshot = None
        self._writing = False
        if not self.path.is_absolute():
            raise ApprovalError()

    @property
    def snapshot(self):
        """Immutable validated cache for on-loop dispatch checks; never reads files."""
        return self._snapshot

    def read(self):
        value = super().read()
        if not self._writing and self._snapshot != value:

            def freeze(part):
                return (
                    MappingProxyType({key: freeze(item) for key, item in part.items()})
                    if type(part) is dict
                    else part
                )

            self._snapshot = freeze(value)
        return value

    def change(self, expected, mutate, before_commit=None):
        # Synchronous dispatch guards observe revocation before the worker can commit.
        self.execution_epoch += 1
        return self._change(expected, mutate, before_commit)

    def change_presentation(self, expected, mutate, before_commit):
        """Commit display metadata without advancing the authority execution fence."""

        def presentation_only(value):
            authority = json.dumps(
                {
                    key: value.get(key)
                    for key in (*initial(), "auto_approval", "category_permissions")
                },
                sort_keys=True,
            )
            mutate(value)
            if authority != json.dumps(
                {
                    key: value.get(key)
                    for key in (*initial(), "auto_approval", "category_permissions")
                },
                sort_keys=True,
            ):
                raise ApprovalError()

        return self._change(expected, presentation_only, before_commit)

    def _change(self, expected, mutate, before_commit):
        if type(expected) is not int or expected < 0 or not callable(before_commit):
            raise ApprovalError()
        self._writing = True
        self._snapshot = None
        try:
            return super().change(expected, mutate, before_commit)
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
