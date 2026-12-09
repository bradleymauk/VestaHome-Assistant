"""Trusted HA execution adapters behind one portable connected-target interface."""

from dataclasses import dataclass

from .domain.assistant_playground import (
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
    assistant_playground_identity,
)
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError


def publication_visible(library, native):
    """Keep original/current reads independent from publication admission."""
    scheduler = getattr(library, "scheduler", None)
    return scheduler is None or scheduler.target_visible(native)


def publication_visibility_stamp(library, native):
    scheduler = getattr(library, "scheduler", None)
    return None if scheduler is None else scheduler.target_visibility_stamp(native)


@dataclass(frozen=True, slots=True, repr=False)
class ExecutionTarget:
    identity: str
    native: str
    name: str
    coordinator: object
    provider: object = None
    descriptor: object = None

    def check(self, library, resolve):
        """Loop-side preflight; native proof/providers are never called on a worker."""
        if self.coordinator.closed or resolve(self.native) is not self.coordinator:
            raise LibraryError("publication_target_unavailable")
        if self.provider is not None and (
            getattr(library, "assistant_playground", None) is not self.provider
            or self.provider() != self.descriptor
        ):
            raise LibraryError("publication_target_unavailable")


@dataclass(frozen=True, slots=True, repr=False)
class NoteRotationTarget:
    """Binds the existing Note owner and retires a review on a visibility change."""

    owner: object
    visibility_epoch: int
    identity = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
    native = NOTE_HISTORY_TARGET
    name = "Playground Assistant Note"

    @property
    def coordinator(self):
        return self.owner

    def check(self, library, _resolve):
        if (
            getattr(library, "note_playground", None) is not self.owner
            or self.visibility_epoch != self.owner.visibility_epoch
        ):
            raise LibraryError("publication_target_unavailable")

    async def check_visible(self, library):
        self.check(library, None)
        snapshot = await self.owner.snapshot()
        dispatch = await self.owner.can_dispatch()
        self.check(library, None)
        if not snapshot["visible"] or not dispatch:
            raise LibraryError("publication_target_unavailable")
        return snapshot


async def capture_note_rotation(library, identity):
    owner = getattr(library, "note_playground", None)
    if identity != VIRTUAL_NOTE_PLAYBACK_TARGET_ID or owner is None:
        raise LibraryError("publication_target_unavailable")
    target = NoteRotationTarget(owner, owner.visibility_epoch)
    await target.check_visible(library)
    return target


def capture(
    library, document, binding, identity, resolve, *, require_profile=True, product="Flagship"
):
    """Resolve exact identities, refusing physical/virtual binding collisions.

    Direct rotation execution retains its existing appearance-only binding
    admission. Ordinary publication still requires complete physical profiles;
    the virtual adapter never supplies fake hardware profile fields.
    """
    physical = {
        row["board"]: row for row in document.get("boards", document.get("appearances", ()))
    }
    provider = getattr(library, "assistant_playground", None)
    virtual = provider() if provider is not None else None
    if virtual is not None and (
        virtual.identity != assistant_playground_identity(document["coordinator"])
        or virtual.identity in physical
        or virtual.native in binding.native.values()
    ):
        raise LibraryError("publication_target_unavailable")
    if product == "Flagship" and virtual is not None and identity == virtual.identity:
        coordinator = resolve(virtual.native)
        if coordinator is None or not getattr(coordinator, "virtual", False):
            raise LibraryError("publication_target_unavailable")
        target = ExecutionTarget(
            identity, virtual.native, virtual.name, coordinator, provider, virtual
        )
    else:
        profile = physical.get(identity)
        if (
            identity not in binding.available
            or profile is not None
            and profile.get("device_type", "Flagship") != product
            or require_profile
            and (profile is None or "boards" not in document)
        ):
            raise LibraryError("publication_target_unavailable")
        native = binding.native[identity]
        coordinator = resolve(native)
        if (
            coordinator is None
            or getattr(coordinator, "virtual", False)
            or getattr(coordinator, "product", "Flagship") != product
        ):
            raise LibraryError("publication_target_unavailable")
        target = ExecutionTarget(
            identity, native, (profile or {}).get("name", "Shared board"), coordinator
        )
    target.check(library, resolve)
    return target
