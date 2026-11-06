"""One-time virtual room choice through the existing native Save journal."""

import hashlib
import json
from dataclasses import replace

from .const import CONF_PLAYGROUND, DOMAIN
from .domain.board_settings import BoardSettingsError

COMPLETE = "playground_room_setup_complete"


def required(entry):
    """Only new explicit pending entries need setup; absence preserves upgrades."""
    return (
        entry.data.get(CONF_PLAYGROUND) is True
        and getattr(entry, "options", {}).get(COMPLETE, True) is False
    )


def _pending(hass):
    # Absence means an existing installation; upgrades must preserve prior choices.
    rows = [entry for entry in hass.config_entries.async_entries(DOMAIN) if required(entry)]
    if len(rows) > 1:
        raise BoardSettingsError("board_settings_changed")
    return rows[0] if rows else None


def _review(snapshot, entry):
    return hashlib.sha256(
        json.dumps(
            {"entry": entry.entry_id, "snapshot": snapshot},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()


async def read(hass, management, admission):
    admission()
    entry = _pending(hass)
    if entry is None:
        return dict(version=1, required=False, entry_id=None, review=None, settings=None)
    snapshot = await management.snapshot(admission)
    admission()
    row = next((row for row in snapshot["boards"] if row["entry_id"] == entry.entry_id), None)
    if (
        _pending(hass) is not entry
        or row is None
        or not row["virtual"]
        or not row["available"]
        or row["device_id"] is None
        or snapshot["recovery"] is not None
    ):
        raise BoardSettingsError("board_settings_changed")
    return dict(
        version=1,
        required=True,
        entry_id=entry.entry_id,
        review=_review(snapshot, entry),
        settings=snapshot,
    )


async def assign(hass, management, request, admission):
    if type(request) is not dict or set(request) != {"entry_id", "review", "area_id"}:
        raise BoardSettingsError("invalid_board_settings")
    current = await read(hass, management, admission)
    if (
        not current["required"]
        or request["entry_id"] != current["entry_id"]
        or type(request["review"]) is not str
        or request["review"] != current["review"]
        or request["area_id"] is not None
        and (
            type(request["area_id"]) is not str
            or not any(row["area_id"] == request["area_id"] for row in current["settings"]["areas"])
        )
    ):
        raise BoardSettingsError("board_settings_changed")
    entry = _pending(hass)
    if entry is None:
        raise BoardSettingsError("board_settings_changed")
    native = management.native
    with native.fence():
        before = native.capture()
        after = tuple(
            replace(row, area_id=request["area_id"]) if row.entry_id == entry.entry_id else row
            for row in before
        )
        state, receipt = await management.transaction.inspect(admission)
        if management.needs_recovery(state, receipt, before):
            raise BoardSettingsError("board_save_recovery_required")
        # The existing whole-settings journal requires every configured board's
        # effective appearance. Preserve those values when first-use preferences
        # have not yet been materialized; Black is the established default.
        proposed = state.edit(
            {
                "revision": str(state.revision),
                "preferred_entry_id": state.preferred,
                "appearances": [
                    {"entry_id": row["entry_id"], "appearance": row["appearance"] or "Black"}
                    for row in current["settings"]["boards"]
                ],
            },
            {row.entry_id for row in before},
        )
        await management.transaction.save(
            management.intent(state, proposed, before, after), admission
        )
        admission()
        native.check_fence()
        if _pending(hass) is not entry or native.capture() != after:
            raise BoardSettingsError("board_settings_changed")
    # Completion follows a verified native Save. Failed/uncertain saves leave
    # the prompt pending; reconnect reads state rather than replaying the write.
    hass.config_entries.async_update_entry(entry, options={**entry.options, COMPLETE: True})
    result = await read(hass, management, admission)
    result["settings"] = await management.snapshot(admission)
    return result
