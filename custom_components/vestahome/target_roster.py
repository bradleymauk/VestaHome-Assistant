"""One loop-side identity snapshot. Visibility and execution grants remain separate."""

from dataclasses import dataclass
from types import MappingProxyType

from .domain.assistant_playground import (
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
    assistant_playground_identity,
)
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError


@dataclass(frozen=True, slots=True, repr=False)
class TargetRoster:
    binding: object
    provider: object
    virtual: object
    flagship_id: str | None
    available: object
    reverse: object
    retained: object
    products: object

    def current(self, library):
        """Recheck native descriptors only on the HA loop."""
        return getattr(library, "assistant_playground", None) is self.provider and (
            self.provider is None or self.provider() == self.virtual
        )

    def native(self, identity):
        if identity == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
            return NOTE_HISTORY_TARGET
        if identity not in self.available:
            raise LibraryError("publication_target_unavailable")
        return self.available[identity]

    def portable(self, native):
        if native == NOTE_HISTORY_TARGET:
            return VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        return self.reverse.get(native)

    def coordinator(self, identity, resolve):
        """A connected Schedule must agree with its portable profile and delivery kind."""
        virtual = self.virtual is not None and self.virtual.identity == identity
        product = "Flagship" if virtual else self.products.get(identity)
        if product is None:
            return None
        return resolve_coordinator(resolve, self.native(identity), product, virtual=virtual)

    def for_coordinator(self, resolve, coordinator):
        matches = [
            (identity, native)
            for identity, native in self.available.items()
            if resolve(native) is coordinator
        ]
        if len(matches) != 1:
            raise LibraryError("publication_target_unavailable")
        return matches[0]

    def historical(self, product, note_owner):
        """Retired physical bindings remain readable. Never infer an executor here."""
        result = dict(self.retained)
        if product == "Note":
            if self.virtual is not None:
                result.pop(self.virtual.native)
            if note_owner is not None:
                result[NOTE_HISTORY_TARGET] = NOTE_HISTORY_TARGET
        elif self.flagship_id is not None:
            result[self.flagship_id] = self.flagship_id
        return MappingProxyType(result)


def resolve_coordinator(resolve, native, product, *, virtual=False):
    """Use the same product and delivery proof for discovery, writes and readback."""
    coordinator = resolve(native)
    if (
        coordinator is None
        or coordinator.closed
        or bool(getattr(coordinator, "virtual", False)) != virtual
        or getattr(coordinator, "product", "Flagship") != product
    ):
        return None
    return coordinator


def capture_roster(library, binding, *, coordinator=None, profiles=None):
    """Reserve both Playground identities even when a sibling is hidden or unloaded."""
    if coordinator is None:
        settings = getattr(library, "shared_settings", None)
        if settings is not None:
            coordinator = settings.host.store.context[0]
    flagship_id = assistant_playground_identity(coordinator) if coordinator is not None else None
    provider = getattr(library, "assistant_playground", None)
    virtual = provider() if provider is not None else None
    profiles = profiles or {}
    physical = binding.native if binding is not None else {}
    retained = {native: board for board, native in physical.items()}
    reserved = {flagship_id, VIRTUAL_NOTE_PLAYBACK_TARGET_ID, NOTE_HISTORY_TARGET}
    if (
        len(retained) != len(physical)
        or reserved.intersection(physical)
        or reserved.intersection(profiles)
        or reserved.intersection(retained)
        or virtual is not None
        and (
            flagship_id is None
            or virtual.identity != flagship_id
            or virtual.native in retained
            or virtual.native in reserved
        )
    ):
        raise LibraryError("publication_target_unavailable")
    active = {board: physical[board] for board in binding.available} if binding is not None else {}
    if virtual is not None:
        retained[virtual.native] = virtual.identity
        active[virtual.identity] = virtual.native
    return TargetRoster(
        binding,
        provider,
        virtual,
        flagship_id,
        MappingProxyType(active),
        MappingProxyType({native: board for board, native in active.items()}),
        MappingProxyType(retained),
        MappingProxyType(
            {key: row.get("device_type", "Flagship") for key, row in profiles.items()}
        ),
    )
