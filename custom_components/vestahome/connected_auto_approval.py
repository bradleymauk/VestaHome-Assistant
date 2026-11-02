"""Reviewed standing consent for fresh User enrollment, never restored access."""

from .gateway_approvals import ApprovalError
from .gateway_authorization import _identity


def validate(value):
    if "auto_approval" not in value:
        if value["auto_approve"]:
            raise ApprovalError()
        return
    consent = value["auto_approval"]
    if type(consent) is not dict or set(consent) != {"user", "token", "originals"}:
        raise ApprovalError()
    for key in ("user", "token"):
        if consent[key] is not None:
            _identity(consent[key])
    if (consent["user"] is None) != (consent["token"] is None):
        raise ApprovalError()
    if value["auto_approve"] and consent["user"] is None:
        raise ApprovalError()
    originals = consent["originals"]
    if type(originals) is not dict or len(originals) > 256:
        raise ApprovalError()
    if value["auto_approve"] and len(originals) > 255:
        raise ApprovalError()
    from .connected_role_management import operation_id

    for operation, row in originals.items():
        operation_id(operation)
        if type(row) is not dict or set(row) != {"actor", "revision", "enabled"}:
            raise ApprovalError()
        if (
            type(row["actor"]) is not str
            or len(row["actor"]) != 64
            or any(c not in "0123456789abcdef" for c in row["actor"])
            or type(row["revision"]) is not int
            or not 1 <= row["revision"] <= value["revision"]
            or type(row["enabled"]) is not bool
        ):
            raise ApprovalError()


def request(store, access, proposal, before_commit):
    """The browser adapter supplies and fences the current administrator identity."""
    from .domain.library import LibraryError

    access.check()
    if not access.actor.controller:
        raise LibraryError("connected_unauthorized")
    value = store.read()
    consent = value.get("auto_approval", dict(user=None, token=None, originals={}))
    original = consent["originals"].get(proposal["operation"])
    actor = access.actor.digest.hex()
    if original is not None and original["actor"] != actor:
        raise LibraryError("connected_unauthorized")
    if proposal["op"] == "computer_auto_original":
        return original
    if proposal["confirmed"] is not True:
        raise LibraryError("connected_confirmation_required")
    if original is not None:
        if (
            original["enabled"] != proposal["enabled"]
            or original["revision"] != proposal["revision"] + 1
        ):
            raise LibraryError("connected_policy_changed")
        return original

    def update(document):
        if document["restore_pending"] or document["auto_approve"] == proposal["enabled"]:
            raise ApprovalError()
        current = document.setdefault("auto_approval", dict(user=None, token=None, originals={}))
        # Keep one receipt slot for turning consent off; evidence is never evicted.
        if proposal["enabled"] and len(current["originals"]) >= 255:
            raise ApprovalError()
        current.update(
            user=access.actor.user if proposal["enabled"] else None,
            token=access.actor.token if proposal["enabled"] else None,
        )
        document["auto_approve"] = proposal["enabled"]
        current["originals"][proposal["operation"]] = dict(
            actor=actor, revision=document["revision"] + 1, enabled=proposal["enabled"]
        )

    saved = store.change(proposal["revision"], update, before_commit)
    return saved["auto_approval"]["originals"][proposal["operation"]]
