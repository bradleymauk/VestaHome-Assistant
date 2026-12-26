"""Group display preferences committed with role aliases on the retained worker."""

import hashlib
import json
import re
import unicodedata
from uuid import UUID

from .connected_role_management import operation_id
from .connected_role_store import canonical
from .domain.library import LibraryError
from .gateway_approvals import ApprovalError

FIELDS = frozenset({"name", "accent", "preview"})
RETIREMENT_PROBE = "00000000-0000-4000-8000-000000000156"
PROFILE_REFRESH_SCOPES = (
    "computers",
    "library",
    "schedules",
    "history",
    "note_library",
    "note_schedules",
    "note_history",
)


def field_value(field, value):
    if type(value) is not str:
        raise ApprovalError()
    if field == "name":
        if not 1 <= len(value.encode("utf-16-le")) // 2 <= 100 or value.strip() != value:
            raise ApprovalError()
        if any(
            not (
                unicodedata.category(c).startswith("L")
                or unicodedata.category(c) == "Nd"
                or c == " "
            )
            for c in value
        ):
            raise ApprovalError()
    elif field == "accent":
        if re.fullmatch(r"#[0-9A-F]{6}", value) is None:
            raise ApprovalError()
    elif field != "preview" or value not in {"Simple", "Realistic"}:
        raise ApprovalError()
    return value


def profile(value):
    if type(value) is not dict or set(value) != FIELDS:
        raise ApprovalError()
    return {key: field_value(key, value[key]) for key in sorted(FIELDS)}


def validate(value):
    profiles, operations = (
        value.get("customizations", {}),
        value.get("customization_operations", {}),
    )
    if (
        type(profiles) is not dict
        or type(operations) is not dict
        or max(len(profiles), len(operations)) > 256
    ):
        raise ApprovalError()
    for group, current in profiles.items():
        if group not in value["groups"]:
            raise ApprovalError()
        profile(current)
    for identity, receipt in operations.items():
        operation_id(identity)
        if type(receipt) is not dict or set(receipt) != {
            "actor",
            "fingerprint",
            "group",
            "revision",
        }:
            raise ApprovalError()
        if (
            receipt["group"] not in value["groups"]
            or type(receipt["revision"]) is not int
            or not 1 <= receipt["revision"] <= value["revision"]
        ):
            raise ApprovalError()
        if any(
            type(receipt[key]) is not str or re.fullmatch(r"[a-f0-9]{64}", receipt[key]) is None
            for key in ("actor", "fingerprint")
        ):
            raise ApprovalError()


def request(store, access, message, before_commit):
    access.check()
    if access.actor.controller:
        raise LibraryError("connected_unauthorized")
    current, group, actor = store.read(), access.principal.group, access.actor.digest.hex()
    op = message["op"]
    if op == "customization_get":
        return dict(
            group=group,
            revision=str(current["revision"]),
            profile=current.get("customizations", {}).get(group),
            profiles={
                identity: current["customizations"][canonical(current, identity)]
                for identity in current["groups"]
                if canonical(current, identity) in current.get("customizations", {})
            },
        )
    operation = operation_id(message["operation"])
    original = current.get("customization_operations", {}).get(operation)
    if original is not None and original["actor"] != actor:
        raise LibraryError("connected_unauthorized")
    if op == "customization_original":
        if operation == RETIREMENT_PROBE and original is None:
            return {"retirement_version": 1}
        return original
    if operation == RETIREMENT_PROBE:
        raise LibraryError("invalid_library_request")
    guarded = UUID(operation).version == 7

    def commit():
        access.check()
        before_commit()

    if op == "customization_retire":
        if (
            not guarded
            or type(message["revision"]) is not int
            or message["revision"] < 1
            or type(message["fingerprint"]) is not str
            or re.fullmatch(r"[a-f0-9]{64}", message["fingerprint"]) is None
            or original is not None
            and (
                original["revision"] != message["revision"]
                or original["fingerprint"] != message["fingerprint"]
            )
        ):
            raise LibraryError("connected_unauthorized")
        if original is not None:
            store.change_presentation(
                current["revision"],
                lambda value: value["customization_operations"].pop(operation),
                commit,
                refresh_scopes=(),
            )
        return None

    base_revision = message.get("base_revision")
    if guarded != ("base_revision" in message) or (
        guarded and (type(base_revision) is not int or base_revision < 0)
    ):
        raise LibraryError("invalid_library_request")
    proposal = {key: value for key, value in message.items() if key not in {"operation", "op"}}
    if op == "customization_initialize":
        proposal = dict(profile=profile(proposal["profile"]))
    elif op == "customization_update":
        if proposal["field"] not in FIELDS:
            raise ApprovalError()
        proposal["value"] = field_value(proposal["field"], proposal["value"])
    else:
        raise ApprovalError()
    if guarded:
        proposal["base_revision"] = base_revision
    fingerprint = hashlib.sha256(
        json.dumps([op, proposal], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if original is not None:
        if original["fingerprint"] != fingerprint:
            raise LibraryError("connected_unauthorized")
        return original
    if guarded and current["revision"] != base_revision:
        raise LibraryError("customization_unavailable")

    def update(value):
        originals = value.setdefault("customization_operations", {})
        if len(originals) >= 256:
            raise LibraryError("customization_history_full")
        profiles = value.setdefault("customizations", {})
        if op == "customization_initialize":
            # A reconnecting member cannot replace its group's accepted state.
            profiles.setdefault(group, proposal["profile"])
        else:
            if group not in profiles:
                raise LibraryError("customization_unavailable")
            profiles[group][proposal["field"]] = proposal["value"]
        originals[operation] = dict(
            actor=actor, fingerprint=fingerprint, group=group, revision=value["revision"] + 1
        )

    return store.change_presentation(
        current["revision"], update, commit, refresh_scopes=PROFILE_REFRESH_SCOPES
    )["customization_operations"][operation]


def merge(value, source, target, primary):
    if primary not in {source, target}:
        raise ApprovalError()
    profiles = value.get("customizations", {})
    chosen = profiles.get(primary)
    if chosen is not None:
        profiles[target] = dict(chosen)
    else:
        profiles.pop(target, None)


def headings(value):
    return {
        group: dict(name=current["name"], accent=current["accent"])
        for group, current in value.get("customizations", {}).items()
        if canonical(value, group) == group
    }


def decorate(result, value):
    """Resolve admitted ownership references at read time without rewriting originals."""
    for entry in result.get("entries", [result]):
        from .publication_author import resolve

        if "occurrences" in entry:
            decorate({"entries": entry["occurrences"]}, value)

        deleter = entry.pop("_deleter", None)
        if deleter is not None:
            entry["deleted_by"] = resolve(deleter, value)
        saver = entry.pop("_last_saver", None)
        if saver is not None:
            profile = resolve(saver[0], value)
            entry["last_saver"] = dict(
                name=profile["name"] if profile else None,
                accent=profile["accent"] if profile else None,
                saved_utc=saver[1],
            )
        ownership = entry.get("ownership")
        if type(ownership) is not dict:
            continue
        group = canonical(value, ownership["owner_group"])
        current = value.get("customizations", {}).get(group)
        if current is not None:
            entry.update(author=current["name"], author_accent=current["accent"])


def decorate_rotation_deletions(result, value, rows, collection):
    """Project author and deletion attribution separately on admitted native rows."""
    from .publication_author import ASSISTANT_ACTOR, PREFIX, computer_actor, resolve

    deletions = {
        subject: actor
        for scope, action, subject, actor in rows
        if scope == collection and action == "rotation_delete"
    }
    for entry in result.get("entries", [result]):
        if entry.get("trashed") is not True:
            continue
        decorate(entry, value)
        actor = deletions.get("record:" + entry["id"] + ":" + entry["revision"])
        if actor is not None and actor != ASSISTANT_ACTOR and not actor.startswith(PREFIX):
            actor = computer_actor(actor)
        entry["deleted_by"] = resolve(actor, value) if actor is not None else None
