"""HA-only reviewed linking/replacement; atomic CAS originals, no record rewrite."""

import hashlib
import json
from uuid import UUID

from .gateway_approvals import ApprovalError
from .gateway_authorization import _identity

RANKS = ("User", "Owner", "Admin")
KINDS = {"link", "replace", "role", "approve", "revoke", "forget"}


def operation_id(value):
    if type(value) is not str or str(UUID(value)) != value or not UUID(value).int:
        raise ApprovalError()
    return value


def validate_operations(operations, revision):
    for identity, row in operations.items():
        operation_id(identity)
        if type(row) is not dict or set(row) != {
            "actor",
            "fingerprint",
            "revision",
            "group",
            "role",
            "kind",
            "review",
        }:
            raise ApprovalError()
        for key in ("actor", "fingerprint"):
            if (
                type(row[key]) is not str
                or len(row[key]) != 64
                or any(c not in "0123456789abcdef" for c in row[key])
            ):
                raise ApprovalError()
        operation_id(row["group"])
        if (
            type(row["revision"]) is not int
            or not 1 <= row["revision"] <= revision
            or row["role"] not in RANKS
            or row["kind"] not in KINDS
        ):
            raise ApprovalError()
        proposal = row["review"]
        if type(proposal) is not dict or set(proposal) - {"primary_group"} != {
            "revision",
            "kind",
            "source",
            "target",
            "source_group",
            "target_group",
            "role",
            "shares_private_access",
            "revokes_source",
        }:
            raise ApprovalError()
        if "primary_group" in proposal and (
            proposal["kind"] not in {"link", "replace"}
            or proposal["primary_group"] not in {proposal["source_group"], proposal["target_group"]}
        ):
            raise ApprovalError()
        for key in ("source", "target"):
            _identity(proposal[key])
        for key in ("source_group", "target_group"):
            operation_id(proposal[key])
        if (
            type(proposal["revision"]) is not int
            or proposal["revision"] != row["revision"] - 1
            or proposal["kind"] != row["kind"]
            or proposal["role"] != row["role"]
            or proposal["target_group"] != row["group"]
            or type(proposal["shares_private_access"]) is not bool
            or proposal["shares_private_access"] != (row["kind"] in {"link", "replace"})
            or type(proposal["revokes_source"]) is not bool
            or proposal["revokes_source"] != (row["kind"] in {"replace", "revoke", "forget"})
        ):
            raise ApprovalError()
        digest = hashlib.sha256(
            json.dumps(proposal, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        if digest != row["fingerprint"]:
            raise ApprovalError()


def review(value, kind, source, target, role=None, primary=None):
    from .connected_role_store import canonical

    if value["restore_pending"] or type(kind) is not str or kind not in KINDS:
        raise ApprovalError()
    for client in (source, target):
        _identity(client)
        if (
            client not in value["computers"]
            or client in value.get("forgotten_computers", {})
            or (
                kind not in {"approve", "forget"}
                and not (kind == "replace" and client == source)
                and not value["computers"][client]["approved"]
            )
        ):
            raise ApprovalError()
    if (source == target) != (kind in {"role", "approve", "revoke", "forget"}):
        raise ApprovalError()
    if kind == "forget" and value["computers"][source]["approved"]:
        raise ApprovalError()
    source_group = canonical(value, value["computers"][source]["group"])
    target_group = canonical(value, value["computers"][target]["group"])
    if primary is not None and (
        kind not in {"link", "replace"} or primary not in {source_group, target_group}
    ):
        raise ApprovalError()
    profiles = value.get("customizations", {})
    if (
        kind in {"link", "replace"}
        and profiles.get(source_group) != profiles.get(target_group)
        and primary is None
    ):
        raise ApprovalError()
    default = min((value["groups"][source_group], value["groups"][target_group]), key=RANKS.index)
    if role is None:
        role = default
    if role not in RANKS or kind == "forget" and role != default:
        raise ApprovalError()
    return dict(
        revision=value["revision"],
        kind=kind,
        source=source,
        target=target,
        source_group=source_group,
        target_group=target_group,
        role=role,
        shares_private_access=kind in {"link", "replace"},
        revokes_source=kind in {"replace", "revoke", "forget"},
        **({"primary_group": primary} if primary is not None else {}),
    )


def commit(store, actor, operation, proposal, confirmed, before_commit):
    from .connected_role_store import canonical

    operation_id(operation)
    if type(proposal) is not dict or confirmed is not True:
        raise ApprovalError()
    digest = hashlib.sha256(
        json.dumps(proposal, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    current = store.read()
    original = current["operations"].get(operation)
    if original is not None:
        if original["actor"] != actor or original["fingerprint"] != digest:
            raise ApprovalError()
        before_commit()
        return original

    def update(value):
        if len(value["operations"]) >= 256 or proposal != review(
            value,
            proposal.get("kind"),
            proposal.get("source"),
            proposal.get("target"),
            proposal.get("role"),
            proposal.get("primary_group"),
        ):
            raise ApprovalError()
        source, target = proposal["source_group"], proposal["target_group"]
        if proposal["kind"] in {"link", "replace"}:
            from .connected_customization import merge

            merge(value, source, target, proposal.get("primary_group", target))
        members = {
            group for group in value["groups"] if canonical(value, group) in {source, target}
        }
        for group in members:
            if group != target:
                value["aliases"][group] = target
            value["groups"][group] = proposal["role"]
        if proposal["kind"] in {"replace", "revoke"}:
            value["computers"][proposal["source"]]["approved"] = False
        if proposal["kind"] == "approve":
            value["computers"][proposal["source"]]["approved"] = True
        if proposal["kind"] == "forget":
            value.setdefault("forgotten_computers", {})[proposal["source"]] = True
        value["operations"][operation] = dict(
            actor=actor,
            fingerprint=digest,
            revision=value["revision"] + 1,
            group=target,
            role=proposal["role"],
            kind=proposal["kind"],
            review=proposal,
        )

    return store.change(proposal.get("revision"), update, before_commit)["operations"][operation]
