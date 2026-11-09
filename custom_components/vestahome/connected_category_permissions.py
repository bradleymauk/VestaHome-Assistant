"""Validate and apply the category slice of the shared permission contract."""

import json
import logging

from .gateway_approval_store import _plain
from .gateway_approvals import ApprovalError
from .gateway_pairing_json import _pairs

_LOGGER = logging.getLogger(__name__)


def validate(value):
    if (
        type(value) is not dict
        or set(value) != {"schema_version", "policy_revision", "manage_category"}
        or type(value["schema_version"]) is not int
        or value["schema_version"] != 1
        or type(value["policy_revision"]) is not int
        or not 1 <= value["policy_revision"] < 2**63
    ):
        raise ApprovalError()
    decisions = value["manage_category"]
    if (
        type(decisions) is not dict
        or set(decisions) != {"user", "owner", "admin", "ha_controller"}
        or any(
            type(decision) is not str or decision not in {"allow", "deny"}
            for decision in decisions.values()
        )
    ):
        raise ApprovalError()
    return value


def candidate(path):
    _plain(path)
    with path.open("rb") as stream:
        content = stream.read(4097)
    if len(content) > 4096:
        raise ApprovalError()
    return validate(json.loads(content.decode("utf-8"), object_pairs_hook=_pairs))


def activate(store, before_commit):
    """Apply a reviewed local projection through the retained role-store CAS."""
    try:
        policy = candidate(store.path.with_name("category-permissions.candidate.json"))
    except FileNotFoundError:
        return
    except ApprovalError, OSError, ValueError, RecursionError:
        _LOGGER.warning("Shared category permission candidate was rejected")
        return
    current = store.read()
    previous = current.get("category_permissions")
    if previous == policy:
        return
    if current["restore_pending"] or (
        previous is not None and policy["policy_revision"] <= previous["policy_revision"]
    ):
        _LOGGER.warning("Shared category permission candidate was rejected")
        return
    store.change(
        current["revision"],
        lambda value: value.update(category_permissions=policy),
        before_commit,
    )
