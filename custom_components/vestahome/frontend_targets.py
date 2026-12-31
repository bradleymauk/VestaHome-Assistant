"""Local presentation identities from trusted native bindings, never name guesses."""

from .domain.library import LibraryError
from .domain.shared_settings import SharedSettingsError
from .target_roster import capture_roster


def shared_execution_required(owner):
    """A required or loaded shared collection cannot fall back to native writes."""
    if getattr(getattr(owner, "service", None), "connected_schedules", None) is not None:
        return True
    library = getattr(owner, "connected_library", None)
    if getattr(owner, "native_execution_unprovisioned", False) and library is not None:
        policy = library.authority.store.snapshot
        if (
            policy is not None
            # Backup arming and release also advance the revision. Enrollment
            # leaves durable groups and computers even after revocation.
            and policy["revision"] >= 1
            and not policy["restore_pending"]
            and not policy["computers"]
            and not policy["groups"]
            and getattr(owner, "error", None) is None
            and getattr(owner, "shared_settings", None) is None
            and getattr(owner, "board_provisioning", None) is None
            and getattr(owner, "connected_schedules", None) is None
            and getattr(owner, "connected_rotations", None) is None
        ):
            return False
    return bool(
        getattr(owner, "connected_required", False)
        or library is not None
        or getattr(owner, "connected_schedules", None) is not None
    )


def publication_execution_owner(owner):
    """Resolve shared arbitration or refuse when local fallback is prohibited."""
    rotations = getattr(owner, "connected_rotations", None)
    if shared_execution_required(owner) and (
        rotations is None
        or getattr(rotations, "closed", False)
        or getattr(owner, "connected_library", None) is None
    ):
        raise LibraryError("connected_policy_required")
    return rotations


def workspace_routes(hass):
    """Capture routing once per roster, including boards that just became visible."""
    bindings = native_target_identities(hass)
    owner = hass.data.get("vestahome_library")
    mode = "connected" if shared_execution_required(owner) else "direct"

    def route(entry_id, virtual):
        row = {} if virtual else {"publication_mode": mode}
        if entry_id in bindings:
            row["shared_board"] = bindings[entry_id]
        return row

    return route


def native_target_identities(hass):
    """Map unambiguous available native entries to shared board identities."""
    owner = getattr(hass, "data", {}).get("vestahome_library")
    participant = getattr(owner, "board_provisioning", None)
    if participant is None:
        return {}
    try:
        settings = getattr(owner, "shared_settings", None)
        if settings is not None and (settings.host.closed or settings.host.paused):
            return {}
        return capture_roster(owner, participant.host.current_bindings()).reverse
    except SharedSettingsError, LibraryError:
        return {}
