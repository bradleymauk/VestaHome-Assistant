"""Trusted HA execution adapters behind one portable connected-target interface."""

from dataclasses import dataclass, field

from .domain.assistant_playground import (
    ASSISTANT_PLAYGROUND_NOTE_NAME,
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


def target_visibility_is_current(library, native, stamp):
    return (
        publication_visible(library, native)
        and publication_visibility_stamp(library, native) == stamp
    )


def native_target_is_current(
    library, resolve, *, provisioning, binding, native, coordinator, visibility_stamp
):
    """Revalidate the reviewed native binding before publication or a rotation slot."""
    return (
        library.board_provisioning is provisioning
        and provisioning.host.current_bindings() is binding
        and library.board_configuration.pending is None
        and not library.board_configuration.backup_held
        and resolve is not None
        and resolve(native) is coordinator
        and not coordinator.closed
        and target_visibility_is_current(library, native, visibility_stamp)
    )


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

    def check_current_binding(self, library, resolve, binding, product):
        """An unrelated binding may change during a read. Writes keep their full fence."""
        self.check(library, resolve)
        if self.provider is not None:
            if (
                self.identity in binding.native
                or self.native in binding.native.values()
                or not getattr(self.coordinator, "virtual", False)
            ):
                raise LibraryError("publication_target_unavailable")
        elif (
            self.identity not in binding.available
            or binding.native.get(self.identity) != self.native
            or getattr(self.coordinator, "virtual", False)
            or getattr(self.coordinator, "product", "Flagship") != product
        ):
            raise LibraryError("publication_target_unavailable")


@dataclass(frozen=True, slots=True, repr=False)
class VirtualNoteExecutionTarget:
    """Binds the virtual Note owner and retires a review on a visibility change."""

    owner: object
    epoch: int
    presentation: bool = False
    identity = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
    native = NOTE_HISTORY_TARGET
    name: str = field(default=ASSISTANT_PLAYGROUND_NOTE_NAME, compare=False)

    @property
    def coordinator(self):
        return self.owner

    def check(self, library, _resolve):
        if getattr(library, "note_playground", None) is not self.owner or self.epoch != (
            self.owner.target_presentation_epoch
            if self.presentation
            else self.owner.visibility_epoch
        ):
            raise LibraryError("publication_target_unavailable")

    async def check_visible(self, library):
        self.check(library, None)
        snapshot = await self.owner.snapshot()
        self.check(library, None)
        if not snapshot["visible"]:
            raise LibraryError("publication_target_unavailable")
        return snapshot


def review_virtual_note_target(library, identity, *, presentation=False):
    owner = getattr(library, "note_playground", None)
    if identity != VIRTUAL_NOTE_PLAYBACK_TARGET_ID or owner is None:
        raise LibraryError("publication_target_unavailable")
    epoch = owner.target_presentation_epoch if presentation else owner.visibility_epoch
    return VirtualNoteExecutionTarget(
        owner, epoch, presentation, getattr(owner, "display_name", ASSISTANT_PLAYGROUND_NOTE_NAME)
    )


async def capture_virtual_note_target(library, identity):
    target = review_virtual_note_target(library, identity)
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
