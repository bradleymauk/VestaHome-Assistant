"""Local presentation identities from trusted native bindings, never name guesses."""

from .domain.assistant_playground import assistant_playground_identity
from .domain.library import LibraryError
from .domain.shared_settings import SharedSettingsError


def shared_execution_required(owner):
    """A required or loaded shared collection cannot fall back to native writes."""
    return bool(
        getattr(owner, "connected_required", False)
        or getattr(owner, "connected_library", None) is not None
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


def native_target_identities(hass):
    """Map unambiguous available native entries to shared board identities."""
    owner = getattr(hass, "data", {}).get("vestahome_library")
    participant = getattr(owner, "board_provisioning", None)
    if participant is None:
        return {}
    try:
        bindings = participant.host.current_bindings()
    except SharedSettingsError:
        return {}
    result = {}
    duplicate = set()
    for portable in bindings.available:
        native = bindings.native[portable]
        if native in result:
            duplicate.add(native)
        result[native] = portable
    settings = getattr(owner, "shared_settings", None)
    provider = getattr(owner, "assistant_playground", None)
    if (
        settings is not None
        and provider is not None
        and not settings.host.closed
        and not settings.host.paused
    ):
        virtual = provider()
        if virtual is not None:
            if (
                virtual.identity != assistant_playground_identity(settings.host.store.context[0])
                or virtual.identity in bindings.native
                or virtual.native in bindings.native.values()
            ):
                return {}
            result[virtual.native] = virtual.identity
    return {native: portable for native, portable in result.items() if native not in duplicate}
