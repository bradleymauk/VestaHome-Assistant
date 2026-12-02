"""Strict bounded UI commands on the Library worker; never source/code execution."""

import json

from .domain.template_presets import PRESETS, PresetError, preset, render_preset
from .library_wire import counter, fields, parse


def dispatch(store, payload, *, library=None, attribution=None):
    if type(payload) is not str or not 1 <= len(payload) <= 8192:
        raise PresetError("invalid_template_request")
    request = parse(payload)
    if type(request) is not dict:
        raise PresetError("invalid_template_request")
    if request.get("op") in ("mixed_prepare", "mixed_execute", "mixed_reconcile"):
        from .mixed_recovery_wire import dispatch as mixed_dispatch

        return mixed_dispatch(library, store, request, attribution=attribution)
    if request.get("op") in ("status", "initialize"):
        fields(request, {"op"})
        state = store.initialize() if request["op"] == "initialize" else store.snapshot()
        return json.dumps(
            {
                **state,
                "catalog": [
                    {
                        "id": p.id,
                        "name": p.name,
                        "category": p.category,
                        "description": p.description,
                        "defaults": {"heading": p.heading, "message": p.message},
                    }
                    for p in PRESETS
                ],
            },
            separators=(",", ":"),
        )
    if request.get("op") in ("preview", "preview_deleted"):
        fields(request, {"op", "id", "parameters", "store_id", "generation"})
        item = preset(request["id"])
        state = store.snapshot()
        if (request["store_id"], request["generation"]) != (
            state.get("store_id"),
            state.get("generation"),
        ):
            raise PresetError("stale_templates")
        if state["state"] == "ready":
            row = next(row for row in state["entries"] if row["id"] == item.id)
            if row["purged"] or row["hidden"] != (request["op"] == "preview_deleted"):
                raise PresetError("template_missing")
        elif request["op"] == "preview_deleted":
            raise PresetError("template_missing")
        result = render_preset(item.id, request["parameters"])
        return json.dumps(
            {
                "id": item.id,
                "store_id": state.get("store_id"),
                "generation": state.get("generation"),
                "parameters": request["parameters"],
                "message": json.loads(result.message.to_json()),
                "warning_count": len(result.warnings),
            },
            separators=(",", ":"),
        )
    if request.get("op") in ("hide", "restore", "purge"):
        fields(request, {"op", "request_id", "store_id", "generation", "identities"}, {"confirm"})
        if request["op"] == "purge" and request.get("confirm") is not True:
            raise PresetError("template_confirmation_required")
        if "confirm" in request and (request["op"] != "purge" or request["confirm"] is not True):
            raise PresetError("invalid_template_request")
        result = store.mutate(
            request["op"],
            request["request_id"],
            request["store_id"],
            counter(request["generation"]),
            request["identities"],
        )
        return json.dumps(result, separators=(",", ":"))
    raise PresetError("invalid_template_request")
