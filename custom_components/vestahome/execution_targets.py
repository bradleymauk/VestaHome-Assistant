"""Trusted HA execution adapters behind one portable connected-target interface."""

from dataclasses import dataclass, field

from .domain.assistant_playground import (
    ASSISTANT_PLAYGROUND_NOTE_NAME,
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
)
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError
from .domain.publication import PublishStatus, ReadbackStatus
from .domain.scheduling import ScheduleError
from .target_roster import capture_roster, resolve_coordinator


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
    product: str
    provider: object = None
    descriptor: object = None

    def check(self, library, resolve):
        """Loop-side preflight; native proof/providers are never called on a worker."""
        if (
            resolve_coordinator(
                resolve, self.native, self.product, virtual=self.provider is not None
            )
            is not self.coordinator
        ):
            raise LibraryError("publication_target_unavailable")
        if self.provider is not None and (
            getattr(library, "assistant_playground", None) is not self.provider
            or self.provider() != self.descriptor
        ):
            raise LibraryError("publication_target_unavailable")

    def check_current_binding(self, library, resolve, binding):
        """An unrelated binding may change during a read. Writes keep their full fence."""
        self.check(library, resolve)
        roster = capture_roster(library, binding)
        if roster.native(self.identity) != self.native:
            raise LibraryError("publication_target_unavailable")


@dataclass(frozen=True, slots=True, repr=False)
class VirtualNoteExecutionTarget:
    """Binds the virtual Note owner and retires a review on a visibility change."""

    owner: object
    epoch: int
    presentation: bool = False
    identity = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
    native = NOTE_HISTORY_TARGET
    product = "Note"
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

    async def check_visible(self, library, *, refresh=None):
        self.check(library, None)
        snapshot = await self.owner.snapshot(refresh=refresh)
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


@dataclass(frozen=True, slots=True, repr=False)
class ScheduleDestination:
    """One reviewed destination. Only immutable identity and product cross to SQLite."""

    library: object
    scheduler: object
    identity: str
    native: str
    coordinator: object
    product: str
    visibility: object
    virtual: bool = False
    note: VirtualNoteExecutionTarget | None = None

    def check_schedule_write(self):
        """Check the reviewed board on the loop, including at the SQLite commit fence."""
        self.check()
        self.require_settled()

    def require_settled(self):
        # The coordinator owns sends from other clients too. A running schedule
        # must still be able to settle its own delivery, and Hide can pause it.
        if (
            getattr(self.coordinator, "publish_status", None) == PublishStatus.SENDING
            or getattr(self.coordinator, "readback_status", None) == ReadbackStatus.PENDING
        ):
            raise ScheduleError("target_unavailable")

    def check(self):
        """Loop-only. A Hide followed by Show also retires the original review."""
        self.check_binding()
        if self.note is None and not publication_visible(self.library, self.native):
            raise ScheduleError("target_unavailable")

    def check_binding(self):
        """Hide can pause its own target after closing delivery to it."""
        if self.library.scheduler is not self.scheduler or self.scheduler.closed:
            raise ScheduleError("target_unavailable")
        if self.note is not None:
            try:
                self.note.check(self.library, None)
            except LibraryError:
                raise ScheduleError("target_unavailable") from None
        elif (
            resolve_coordinator(
                self.scheduler.resolve, self.native, self.product, virtual=self.virtual
            )
            is not self.coordinator
            or publication_visibility_stamp(self.library, self.native) != self.visibility
        ):
            raise ScheduleError("target_unavailable")

    def require_content(self, content):
        from .domain.publication_content import product

        if product(content) != self.product:
            raise ScheduleError("target_unavailable")

    def matches(self, identity):
        return self.identity == identity


async def review_schedule_write(library, identity, *, roster=None):
    """Admit new timing or Resume on a native or connected destination."""
    target = await capture_schedule_binding(library, identity, roster=roster)
    target.check_schedule_write()
    return target


async def capture_schedule_binding(library, identity, *, roster=None, reviewed_note=None):
    """Capture target identity without granting publication or Resume."""
    scheduler = library.scheduler
    if scheduler is None or scheduler.closed:
        raise ScheduleError("target_unavailable")
    try:
        if roster is not None and identity == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
            if reviewed_note is None:
                note = await capture_virtual_note_target(library, identity)
            else:
                # Collision settlement already holds the Note visibility lock.
                note = review_virtual_note_target(library, identity)
                if note.owner is not reviewed_note:
                    raise ScheduleError("target_unavailable")
            target = ScheduleDestination(
                library, scheduler, identity, note.native, note.owner, "Note", None, True, note
            )
        else:
            if reviewed_note is not None:
                raise ScheduleError("target_unavailable")
            native = roster.native(identity) if roster is not None else identity
            coordinator = (
                roster.coordinator(identity, scheduler.resolve)
                if roster is not None
                else scheduler.resolve(native)
            )
            if coordinator is None:
                raise ScheduleError("target_unavailable")
            target = ScheduleDestination(
                library,
                scheduler,
                identity,
                native,
                coordinator,
                getattr(coordinator, "product", "Flagship"),
                publication_visibility_stamp(library, native),
                bool(getattr(coordinator, "virtual", False)),
            )
    except LibraryError:
        raise ScheduleError("target_unavailable") from None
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
    roster = capture_roster(
        library, binding, coordinator=document.get("coordinator"), profiles=physical
    )
    virtual = roster.virtual
    if product == "Flagship" and virtual is not None and identity == virtual.identity:
        coordinator = resolve_coordinator(resolve, virtual.native, product, virtual=True)
        if coordinator is None:
            raise LibraryError("publication_target_unavailable")
        target = ExecutionTarget(
            identity, virtual.native, virtual.name, coordinator, product, roster.provider, virtual
        )
    else:
        profile = physical.get(identity)
        if (
            virtual is not None
            and identity == virtual.identity
            or profile is not None
            and profile.get("device_type", "Flagship") != product
            or require_profile
            and (profile is None or "boards" not in document)
        ):
            raise LibraryError("publication_target_unavailable")
        native = roster.native(identity)
        coordinator = resolve_coordinator(resolve, native, product)
        if coordinator is None:
            raise LibraryError("publication_target_unavailable")
        target = ExecutionTarget(
            identity, native, (profile or {}).get("name", "Shared board"), coordinator, product
        )
    target.check(library, resolve)
    return target
