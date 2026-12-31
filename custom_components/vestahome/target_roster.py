"""One loop-side identity snapshot. Visibility and execution grants remain separate."""

from dataclasses import dataclass
from types import MappingProxyType

from .domain.assistant_playground import (
    ASSISTANT_PLAYGROUND_NOTE_NAME,
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
    assistant_playground_identity,
)
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError


@dataclass(frozen=True, slots=True, repr=False)
class RosterTarget:
    """Only identity and display fields cross the profile boundary."""

    identity: str
    native: str
    product: str | None
    name: str
    special_bit: str
    virtual: bool = False
    store: object = None

    def coordinator(self, resolve, product=None):
        """A caller's product can fill a missing Rotation profile, never override one."""
        expected = self.product or product
        if expected is None or product is not None and product != expected:
            return None
        if self.store is not None:
            return self.store
        return resolve_coordinator(resolve, self.native, expected, virtual=self.virtual)


def store_target(library):
    """The embedded Playground has its own revision owner and no HA coordinator."""
    owner = getattr(library, "note_playground", None)
    if owner is None:
        return None
    return RosterTarget(
        VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        NOTE_HISTORY_TARGET,
        "Note",
        ASSISTANT_PLAYGROUND_NOTE_NAME,
        "Heart",
        True,
        owner,
    )


@dataclass(frozen=True, slots=True, repr=False)
class TargetRoster:
    binding: object
    provider: object
    virtual: object
    flagship_id: str | None
    targets: object
    reverse: object
    retained: object

    def current(self, library, *, include_store=False):
        """Recheck native descriptors only on the HA loop."""
        if include_store:
            embedded = self.targets.get(VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
            if getattr(library, "note_playground", None) is not (
                embedded.store if embedded is not None else None
            ):
                return False
        return getattr(library, "assistant_playground", None) is self.provider and (
            self.provider is None or self.provider() == self.virtual
        )

    def target(self, identity):
        if identity not in self.targets:
            raise LibraryError("publication_target_unavailable")
        return self.targets[identity]

    def native(self, identity):
        # Passive reads can map the reserved journal even before its owner
        # loads. Execution always requires target(), never this translation.
        if identity == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
            return NOTE_HISTORY_TARGET
        return self.target(identity).native

    def portable(self, native):
        if native == NOTE_HISTORY_TARGET:
            return VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        return self.reverse.get(native)

    def for_coordinator(self, resolve, coordinator):
        matches = [
            target
            for target in self.targets.values()
            if target.store is None and resolve(target.native) is coordinator
        ]
        if len(matches) != 1:
            raise LibraryError("publication_target_unavailable")
        return matches[0]

    def historical(self, product):
        """Retired physical bindings remain readable. Never infer an executor here."""
        result = dict(self.retained)
        if product == "Note":
            if self.virtual is not None:
                result.pop(self.virtual.native)
            if VIRTUAL_NOTE_PLAYBACK_TARGET_ID in self.targets:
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
    active = {}
    # Preserve the settings order for Schedule. A binding without a profile can
    # identify a native caller but must never appear as a selectable destination.
    for board in dict.fromkeys((*profiles, *physical)):
        if binding is None or board not in binding.available:
            continue
        row = profiles.get(board, {})
        active[board] = RosterTarget(
            board,
            physical[board],
            row.get("device_type", "Flagship") if board in profiles else None,
            row.get("name", "Shared board"),
            row.get("special_bit", "Heart"),
        )
    if virtual is not None:
        retained[virtual.native] = virtual.identity
        active[virtual.identity] = RosterTarget(
            virtual.identity, virtual.native, "Flagship", virtual.name, virtual.special_bit, True
        )
    embedded = store_target(library)
    if embedded is not None:
        active[embedded.identity] = embedded
    return TargetRoster(
        binding,
        provider,
        virtual,
        flagship_id,
        MappingProxyType(active),
        MappingProxyType({target.native: board for board, target in active.items()}),
        MappingProxyType(retained),
    )
