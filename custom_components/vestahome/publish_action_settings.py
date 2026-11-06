"""Strict HA-owned target selections; native config-entry backup retains options."""

import hashlib
import json
import re

OPTION = "vestahome_publish_action"
OUTCOME = "vestahome_publish_action_outcome"


class PublishActionError(ValueError):
    """A fixed error code, never an entity name, service payload or exception text."""


def selection(value):
    """Read retained v1 options/baselines; only scripts may be saved or resolved."""
    if value is None:
        return None
    if (
        type(value) is not dict
        or set(value) != {"version", "registry_id", "entity_id"}
        or type(value["version"]) is not int
        or value["version"] != 1
        or type(value["registry_id"]) is not str
        or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value["registry_id"]) is None
        or type(value["entity_id"]) is not str
        or re.fullmatch(r"(?:script|automation)\.[a-z0-9_]{1,128}", value["entity_id"]) is None
    ):
        raise PublishActionError("invalid_publish_action")
    return dict(value)


def baseline(value):
    return hashlib.sha256(json.dumps(selection(value), sort_keys=True).encode("utf-8")).hexdigest()


def resolve(registry, states, value):
    """Registry identity survives rename; entity-id reuse never rebinds a selection."""
    value = selection(value)
    if value is None:
        return None
    if not value["entity_id"].startswith("script."):
        raise PublishActionError("publish_action_unavailable")
    entry = registry.async_get(value["registry_id"])
    if entry is None or entry.disabled_by is not None or not entry.entity_id.startswith("script."):
        raise PublishActionError("publish_action_unavailable")
    state = states.get(entry.entity_id)
    if state is None or state.state in ("unavailable", "unknown"):
        raise PublishActionError("publish_action_unavailable")
    return entry.entity_id


def action_state(state):
    """Describe HA on/off semantics without treating an idle script as disabled."""
    if state is None or state.state not in ("on", "off"):
        return "unavailable"
    return "running" if state.state == "on" else "ready"


def discover(registry, states):
    rows = []
    for entry in registry.entities.values():
        if entry.entity_id.split(".", 1)[0] != "script" or entry.disabled_by is not None:
            continue
        value = selection(dict(version=1, registry_id=entry.id, entity_id=entry.entity_id))
        state = states.get(entry.entity_id)
        status = action_state(state)
        name = (
            getattr(entry, "name", None) or getattr(entry, "original_name", None) or entry.entity_id
        )
        rows.append(
            {
                **value,
                "name": name[:256],
                "available": status != "unavailable",
                "state": status,
            }
        )
        if len(rows) > 4096:
            raise PublishActionError("publish_action_catalog_limit")
    return sorted(rows, key=lambda row: (row["name"].casefold(), row["registry_id"]))
