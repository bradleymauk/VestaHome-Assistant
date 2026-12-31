"""Trusted HA execution adapters behind one portable connected-target interface."""

from dataclasses import dataclass, field
from enum import Enum, auto

from .domain.assistant_playground import (
    ASSISTANT_PLAYGROUND_NOTE_NAME,
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
)
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError
from .domain.publication import PublishStatus, ReadbackStatus
from .domain.scheduling import ScheduleError
from .target_roster import capture_roster, resolve_coordinator, store_target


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


class TargetPurpose(Enum):
    CURRENT = auto()
    PUBLICATION = auto()
    ROTATION = auto()
    SETTINGS = auto()


@dataclass(frozen=True, slots=True, repr=False)
class ExecutionTarget:
    identity: str
    native: str
    name: str
    coordinator: object
    product: str
    provisioning: object
    binding: object
    visibility_stamp: object
    provider: object = None
    descriptor: object = None

    @property
    def publication_revision(self):
        # The native Playground owns its revision. A store-backed virtual
        # target instead supplies the revision reviewed in the command.
        return self.coordinator.current_revision if self.provider is not None else None

    def check_execution(self, library, resolve, changed):
        """Also called on workers. Never invoke a live descriptor here."""
        if (
            library.board_provisioning is not self.provisioning
            or self.provisioning.host.current_bindings() is not self.binding
            or library.board_configuration.pending is not None
            or library.board_configuration.backup_held
            or resolve is None
            or resolve(self.native) is not self.coordinator
            or self.coordinator.closed
            or not target_visibility_is_current(library, self.native, self.visibility_stamp)
        ):
            raise LibraryError(changed)

    def check_edit(self, library, resolve):
        if (
            library.board_provisioning is not self.provisioning
            or self.provisioning.host.current_bindings() is not self.binding
        ):
            raise LibraryError("publication_target_unavailable")
        self.check(library, resolve)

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

    def check_current_binding(self, library, resolve):
        """An unrelated binding may change during a read. Writes keep their full fence."""
        self.check(library, resolve)
        if (
            library.board_provisioning is not self.provisioning
            or not target_visibility_is_current(library, self.native, self.visibility_stamp)
            or capture_roster(library, self.provisioning.host.current_bindings()).native(
                self.identity
            )
            != self.native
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
    product = "Note"
    name: str = field(default=ASSISTANT_PLAYGROUND_NOTE_NAME, compare=False)

    @property
    def coordinator(self):
        return self.owner

    publication_revision = None

    def check_edit(self, library, _resolve):
        # An edit can advance its own visibility epoch. Keep its owner pinned.
        if getattr(library, "note_playground", None) is not self.owner:
            raise LibraryError("publication_target_unavailable")

    def check(self, library, resolve):
        self.check_edit(library, resolve)
        if self.epoch != (
            self.owner.target_presentation_epoch
            if self.presentation
            else self.owner.visibility_epoch
        ):
            raise LibraryError("publication_target_unavailable")

    def check_execution(self, library, resolve, changed):
        self.check(library, resolve)

    async def check_visible(self, library, *, refresh=None):
        self.check(library, None)
        snapshot = await self.owner.snapshot(refresh=refresh)
        self.check(library, None)
        if not snapshot["visible"]:
            raise LibraryError("publication_target_unavailable")
        return snapshot


def review_virtual_note_target(library, identity, *, presentation=False, roster=None):
    target = roster.target(identity) if roster is not None else store_target(library)
    if target is None or target.identity != identity or target.store is None:
        raise LibraryError("publication_target_unavailable")
    owner = target.store
    epoch = owner.target_presentation_epoch if presentation else owner.visibility_epoch
    return VirtualNoteExecutionTarget(
        owner, epoch, presentation, getattr(owner, "display_name", ASSISTANT_PLAYGROUND_NOTE_NAME)
    )


async def capture_virtual_note_target(library, identity, *, roster=None):
    target = review_virtual_note_target(library, identity, roster=roster)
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


async def review_schedule_write(library, identity, *, roster=None, target_bound=False):
    """Admit new timing or Resume on a native or connected destination."""
    target = await capture_schedule_binding(
        library, identity, roster=roster, target_bound=target_bound
    )
    target.check_schedule_write()
    return target


async def capture_schedule_binding(
    library, identity, *, roster=None, reviewed_note=None, target_bound=False
):
    """Capture target identity without granting publication or Resume."""
    scheduler = library.scheduler
    if scheduler is None or scheduler.closed:
        raise ScheduleError("target_unavailable")
    try:
        descriptor = roster.target(identity) if roster is not None else None
        if target_bound or descriptor is not None and descriptor.store is not None:
            if reviewed_note is None:
                note = await capture_virtual_note_target(library, identity, roster=roster)
            else:
                # Collision settlement already holds the Note visibility lock.
                note = review_virtual_note_target(library, identity, roster=roster)
                if note.owner is not reviewed_note:
                    raise ScheduleError("target_unavailable")
            target = ScheduleDestination(
                library, scheduler, identity, note.native, note.owner, "Note", None, True, note
            )
        else:
            if reviewed_note is not None:
                raise ScheduleError("target_unavailable")
            native = descriptor.native if descriptor is not None else identity
            coordinator = (
                descriptor.coordinator(scheduler.resolve)
                if descriptor is not None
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


async def capture_target(
    library,
    identity,
    resolve,
    *,
    purpose,
    product=None,
    document=None,
    read_document=None,
    provisioning=None,
    native_id=False,
):
    """Resolve one reviewed binding. Historical identities never grant execution.

    Settings must be able to show a hidden target. Current needs its own
    redacted original read. Only publication and Rotation require delivery
    visibility up front. Rotation permits an appearance-only profile.
    """
    executing = purpose in (TargetPurpose.PUBLICATION, TargetPurpose.ROTATION)
    if not isinstance(purpose, TargetPurpose) or (executing and product is None):
        raise LibraryError("publication_target_unavailable")
    if not native_id and identity == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
        if product not in (None, "Note"):
            raise LibraryError("publication_target_unavailable")
        if executing:
            return await capture_virtual_note_target(library, identity)
        return review_virtual_note_target(
            library, identity, presentation=purpose is TargetPurpose.CURRENT
        )

    if read_document is not None:
        document = await read_document()
    participant = library.board_provisioning
    if executing and participant is not provisioning:
        raise LibraryError("publication_target_unavailable")
    if participant is None or resolve is None:
        raise LibraryError(
            "rotation_execution_unavailable"
            if purpose is TargetPurpose.ROTATION
            else "publication_target_unavailable"
        )
    binding = participant.host.current_bindings()
    physical = {
        row["board"]: row for row in document.get("boards", document.get("appearances", ()))
    }
    roster = capture_roster(
        library, binding, coordinator=document.get("coordinator"), profiles=physical
    )
    if native_id:
        identity = roster.portable(identity)
    descriptor = roster.target(identity)
    if descriptor.store is not None:
        if not executing or product != descriptor.product:
            raise LibraryError("publication_target_unavailable")
        return await capture_virtual_note_target(library, identity, roster=roster)
    if (
        not descriptor.virtual
        and purpose is not TargetPurpose.ROTATION
        and (descriptor.product is None or "boards" not in document)
    ):
        raise LibraryError("publication_target_unavailable")
    native = descriptor.native
    coordinator = descriptor.coordinator(resolve, product)
    if coordinator is None or executing and not publication_visible(library, native):
        raise LibraryError("publication_target_unavailable")
    target = ExecutionTarget(
        identity,
        native,
        descriptor.name,
        coordinator,
        descriptor.product or product,
        participant,
        binding,
        publication_visibility_stamp(library, native)
        if purpose is not TargetPurpose.SETTINGS
        else None,
        roster.provider if descriptor.virtual else None,
        roster.virtual if descriptor.virtual else None,
    )
    target.check(library, resolve)
    return target
