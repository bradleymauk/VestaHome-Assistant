"""HA execution adapter on the one retained Library worker and schedule clock.

Only trusted adapter code supplies AccessContext; payloads never select an actor,
provider, native binding or maintenance identity. Constructors perform no I/O.
"""

import asyncio
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import partial
from uuid import UUID, uuid5

from .attribution_store import PUBLICATION_ACTOR
from .connected_library_authority import ServerActor
from .connected_library_commands import ConnectedCommands
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.connected_access import Resource, evaluate
from .domain.connected_scheduling import approved, quiet_from_shared
from .domain.library import LibraryError
from .domain.rotation_execution import RunRecord, RunStatus, SlotOutcome
from .domain.rotations import BoardRotation
from .domain.scheduling import ScheduleError, is_quiet
from .errors import DeliveryUncertain
from .execution_targets import (
    VirtualNoteExecutionTarget,
    capture_virtual_note_target,
    native_target_is_current,
)
from .publication_author import ASSISTANT_ACTOR, assistant_group, computer_actor
from .rotation_commands import RotationCommands
from .rotation_run_records import RotationConflict, RotationRuns
from .rotation_runtime import RotationRuntime
from .rotation_slot_publication import coordinator_send, publish_slot


@dataclass(repr=False)
class RotationBinding:
    access: object
    settings: object
    policy_epoch: int
    role_epoch: int
    participant: object
    binding: object
    native: str
    coordinator: object
    quiet: dict
    zone: str
    scheduled: bool
    quiet_approved: bool
    source_generation: int | None = None
    target_binding: object = None
    visibility_stamp: object = None
    initial_admission: object = None

    def check_target(self, host, *, slot=None):
        self.check(host, slot=slot)
        if self.target_binding is not None and not isinstance(
            self.target_binding, VirtualNoteExecutionTarget
        ):
            self.target_binding.check(host.connected.library, host.resolve)

    def check(self, host, *, slot=None):
        library = host.connected.library

        if (
            host.closed
            or library.connected_rotations is not host
            or library.connected_library is not host.connected
            or library._stop_task is not None
            or library.service.backup_paused
            or library.shared_settings is not self.settings
            or self.settings.host.closed
            or self.settings.host.paused
            or self.settings.host.execution_epoch != self.policy_epoch
            or host.connected.authority.store.execution_epoch != self.role_epoch
            or (not self.quiet_approved or slot is not None and slot.slot != 0)
            and is_quiet(self.quiet, host.clock(), self.zone)
        ):
            raise LibraryError("rotation_execution_changed")
        if isinstance(self.target_binding, VirtualNoteExecutionTarget):
            self.target_binding.check(library, host.resolve)
        elif not native_target_is_current(
            library,
            host.resolve,
            provisioning=self.participant,
            binding=self.binding,
            native=self.native,
            coordinator=self.coordinator,
            visibility_stamp=self.visibility_stamp,
        ):
            raise LibraryError("rotation_execution_changed")

    def fresh(self, host, *, slot=None):
        self.check(host, slot=slot)
        fresh = host.connected.authority.capture(self.access.actor)
        self.check(host, slot=slot)
        if fresh.principal != self.access.principal or fresh.aliases != self.access.aliases:
            raise LibraryError("rotation_execution_changed")
        action = "Schedule" if self.scheduled else "Publish"
        if (
            evaluate(fresh.principal, action, Resource("LibraryItem", fresh.principal.group))
            != "Allowed"
        ):
            raise LibraryError("connected_unauthorized")
        return fresh


class ConnectedRotationHost:
    """One borrowed execution store, target arbiter and immutable authority per run."""

    def __init__(
        self, connected, resolve, *, clock=lambda: datetime.now(UTC), monotonic_ticks=None
    ):
        self.connected, self.resolve, self.clock = connected, resolve, clock
        self.bindings = {}
        self.closed = False
        self.starts, self.starting = set(), set()
        self.start_operations = set()
        self.store = RotationRuns(self.transaction, self.available)
        options = {} if monotonic_ticks is None else {"monotonic_ticks": monotonic_ticks}
        self.runtime = RotationRuntime(
            self.store,
            self.call,
            self.publish,
            self.authorize,
            activity=self.activity,
            recovered=self.refresh_recovered_current,
            **options,
        )
        from .rotation_publication import RotationPublication

        self.publications = RotationPublication(self)

    def activity(self, run, status):
        from .activity import emit_target

        binding = self.bindings.get(run.id)
        if binding is not None:
            kind = "rotation_" + status
            if isinstance(binding.target_binding, VirtualNoteExecutionTarget):
                binding.target_binding.owner.activity(kind, source="rotation")
            else:
                emit_target(binding.coordinator, kind, source="rotation")

    async def call(self, method, *args, **kwargs):
        return await self.connected._call(partial(method, *args, **kwargs))

    async def refresh_recovered_current(self, run):
        binding = self.bindings.get(run.id)
        if binding is not None and getattr(binding.coordinator, "virtual", False):
            binding.check_target(self)
            await binding.coordinator.async_request_refresh()

    def transaction(self, operation, *, write=False, before_commit=None):
        # This identity owns evidence maintenance only, never source/publish rights.
        # It permits retained settlement during stop; the service still fences the
        # exact admitted async tasks before any worker call can be queued.
        access = self.connected.authority.capture(
            ServerActor(None, "ha_rotation_runtime", "ha_rotation_runtime", True)
        )

        def commit():
            access.check()
            if before_commit is not None:
                before_commit()
            access.check()

        return self.connected.repository._transaction(
            lambda catalog: operation(catalog.records),
            access=access,
            write=write,
            before_commit=commit if write else None,
        )

    def available(self, records, run):
        binding = self.bindings.get(run.id)
        if binding is None:
            return set()
        access = binding.fresh(self)
        from .library_catalog_records import CatalogRecords

        repository = self.connected.repository
        catalog = CatalogRecords(records, repository.text, now=repository.now)
        commands = RotationCommands(
            ConnectedCommands(catalog, access, new_id=repository.new_id, now=repository.now)
        )
        result = set()
        for entry in run.definition.entries:
            if (
                binding.source_generation is not None
                and records.connection.execute(
                    "SELECT 1 FROM rotation_source_retirements WHERE board=? AND generation>?",
                    (str(entry.board_id), binding.source_generation),
                ).fetchone()
                is not None
            ):
                continue
            try:
                commands.source_privacy(
                    BoardRotation((entry,), run.definition.timing), access.principal.group
                )
            except LibraryError as error:
                if error.code not in {
                    "unavailable_rotation_source",
                    "item_missing",
                    "connected_unauthorized",
                    "item_gone",
                }:
                    raise
            else:
                result.add(entry.board_id)
        return result

    async def authorize(self, run):
        binding = self.bindings.get(run.id)
        if binding is None:
            return False
        try:
            binding.check_target(self)
            await self.call(binding.fresh, self)
            if isinstance(binding.target_binding, VirtualNoteExecutionTarget):
                await binding.target_binding.check_visible(self.connected.library)
            binding.check_target(self)
            return True
        except LibraryError:
            return False

    async def publish(self, run, slot):
        from .publication_scope import PublicationScope

        binding = self.bindings[run.id]
        virtual_note = isinstance(binding.target_binding, VirtualNoteExecutionTarget)
        send = (
            partial(self._publish_note, binding, run, slot)
            if virtual_note
            else coordinator_send(binding.coordinator)
        )
        return await publish_slot(
            self.connected.library.service,
            run,
            slot,
            binding.native,
            send,
            check=partial(binding.check_target, self, slot=slot),
            first_admission=binding.initial_admission,
            read_available=partial(self.call, self.available_for, run),
            scope=PublicationScope(binding.access, scheduled=binding.scheduled),
            virtual=virtual_note or getattr(binding.coordinator, "virtual", False),
            virtual_note=virtual_note,
        )

    async def _publish_note(self, binding, run, slot, message, *, admission, **options):
        target = binding.target_binding
        library = self.connected.library
        snapshot = await target.check_visible(library)

        async def check():
            admission()
            await self.call(binding.fresh, self, slot=slot)
            admission()

        def commit():
            binding.fresh(self, slot=slot)

        receipt = await target.owner.publication(
            dict(
                op="publish_execute",
                operation=str(uuid5(run.id, str(slot.slot))),
                collection=library.service._startup_collection,
                revision=snapshot["revision"],
                frame=message,
            ),
            binding.access.actor.digest.hex(),
            check,
            publisher=run.publisher,
            admission=admission,
            before_commit=commit,
            activity_source="rotation",
            rotation_options=options,
        )
        if not receipt["receipt"]["committed"]:
            raise LibraryError("rotation_execution_changed")

    def available_for(self, run):
        return self.transaction(lambda records: self.available(records, run))

    async def publish_single(self, coordinator, send, *, admission=None):
        from .publication_scope import PUBLICATION_SCOPE, PublicationScope

        library = self.connected.library
        participant, settings = library.board_provisioning, library.shared_settings
        if participant is None or settings is None:
            raise LibraryError("rotation_execution_unavailable")
        binding = participant.host.current_bindings()
        matches = [
            target
            for target in binding.available
            if self.resolve(binding.native[target]) is coordinator
        ]
        provider = getattr(library, "assistant_playground", None)
        virtual = provider() if provider is not None else None
        if virtual is not None and self.resolve(virtual.native) is coordinator:
            from .domain.assistant_playground import assistant_playground_identity

            if (
                virtual.identity != assistant_playground_identity(settings.host.store.context[0])
                or virtual.identity in binding.native
                or virtual.native in binding.native.values()
            ):
                raise LibraryError("publication_target_unavailable")
            matches.append(virtual.identity)
            native = virtual.native
        else:
            virtual = None
            native = binding.native[matches[0]] if len(matches) == 1 else None
        if len(matches) != 1:
            raise LibraryError("publication_target_unavailable")
        scope = PUBLICATION_SCOPE.get()
        if scope is not None and type(scope) is not PublicationScope:
            raise LibraryError("connected_unauthorized")
        role_epoch = self.connected.authority.store.execution_epoch
        policy_epoch = settings.host.execution_epoch

        async def preflight():
            check = (
                scope.preflight if scope is not None and scope.preflight is not None else admission
            )
            if check is not None:
                check()
            if (
                self.closed
                or library._stop_task is not None
                or library.connected_rotations is not self
                or library.connected_library is not self.connected
                or library.service.backup_paused
                or library.board_provisioning is not participant
                or participant.host.current_bindings() is not binding
                or self.resolve(native) is not coordinator
                or virtual is not None
                and (
                    getattr(library, "assistant_playground", None) is not provider
                    or provider() != virtual
                )
                or coordinator.closed
                or library.shared_settings is not settings
                or settings.host.closed
                or settings.host.paused
                or settings.host.execution_epoch != policy_epoch
                or self.connected.authority.store.execution_epoch != role_epoch
                or library.board_configuration.pending is not None
                or library.board_configuration.backup_held
            ):
                raise LibraryError("rotation_execution_changed")
            if scope is not None:

                def authorize():
                    fresh = self.connected.authority.capture(scope.access.actor)
                    if (
                        fresh.principal != scope.access.principal
                        or fresh.aliases != scope.access.aliases
                    ):
                        raise LibraryError("connected_unauthorized")
                    action = "Schedule" if scope.scheduled else "Publish"
                    if (
                        evaluate(
                            fresh.principal, action, Resource("LibraryItem", fresh.principal.group)
                        )
                        != "Allowed"
                    ):
                        raise LibraryError("connected_unauthorized")

                await self.call(authorize)

        await preflight()
        group = scope.access.principal.group if scope is not None else None
        if group is None:
            group = str(assistant_group(settings.host.store.context[2]))
        return await self.runtime.publish_single(
            UUID(matches[0]),
            UUID(group),
            send,
            expected=scope.expected_run if scope is not None else None,
            confirmed=scope.confirmed if scope is not None else False,
            scheduled=scope.scheduled if scope is not None else False,
            preflight=preflight,
        )

    async def capture(
        self,
        access,
        target,
        admission,
        *,
        scheduled=False,
        quiet_approved=False,
        product="Flagship",
    ):
        library = self.connected.library
        admission()
        settings, participant = library.shared_settings, library.board_provisioning
        virtual_note = product == "Note" and target == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        if self.closed or settings is None or (participant is None and not virtual_note):
            raise LibraryError("rotation_execution_unavailable")
        policy_epoch, role_epoch = (
            settings.host.execution_epoch,
            self.connected.authority.store.execution_epoch,
        )
        value = await settings.host.read(admission)
        binding = None if virtual_note else participant.host.current_bindings()
        from .execution_targets import capture, publication_visibility_stamp

        target_binding = (
            await capture_virtual_note_target(library, target)
            if virtual_note
            else capture(
                library,
                value.document(),
                binding,
                target,
                self.resolve,
                require_profile=False,
                product=product,
            )
        )
        native, coordinator = target_binding.native, target_binding.coordinator
        policy = value.document()["quiet_hours"]
        result = RotationBinding(
            access,
            settings,
            policy_epoch,
            role_epoch,
            participant,
            binding,
            native,
            coordinator,
            quiet_from_shared(policy),
            policy["time_zone"],
            scheduled,
            quiet_approved,
            target_binding=target_binding,
            visibility_stamp=None
            if virtual_note
            else publication_visibility_stamp(library, native),
        )
        result.check_target(self)
        fresh = await self.call(result.fresh, self)
        admission()
        result.check_target(self)
        group = fresh.principal.group
        if group is None:
            group = str(assistant_group(value.context[2]))
        return result, UUID(group)

    async def start(self, *args, **options):
        if self.closed:
            raise LibraryError("rotation_execution_unavailable")
        operation = UUID(args[4] if len(args) > 4 else options["operation"])
        if operation in self.start_operations:
            raise LibraryError("rotation_operation_in_progress")
        self.start_operations.add(operation)
        task = asyncio.current_task()
        self.starts.add(task)
        try:
            return await self._start(*args, **options)
        finally:
            self.starts.discard(task)
            self.start_operations.discard(operation)

    async def validate_sources(self, access, definition):
        await self.call(self.validate_sources_on_worker, access, definition)

    def check_saved_source(self, access, definition, name, source):
        from . import rotation_records

        fresh = self.connected.authority.capture(access.actor)
        if fresh.principal != access.principal or fresh.aliases != access.aliases:
            raise LibraryError("connected_policy_changed")
        identity, revision = source

        def check(catalog):
            saved = rotation_records.read(catalog.records, identity, product=definition.product)
            automation = fresh.actor.client is None and fresh.actor.user == ASSISTANT_ACTOR
            resource = Resource("LibraryItem", fresh.owner(saved.owner_group), saved.private)
            if (
                saved.deleted
                or (automation and saved.private)
                or evaluate(fresh.principal, "View", resource) != "Allowed"
            ):
                raise LibraryError("connected_unauthorized")
            if (
                saved.revision != revision
                or saved.definition != definition
                or (name is not None and saved.name != name)
            ):
                raise LibraryError("stale_revision")

        self.connected.repository._transaction(check, access=fresh)

    def validate_sources_on_worker(self, access, definition):
        """Recheck on the retained worker immediately before another store commits."""
        fresh = self.connected.authority.capture(access.actor)
        if fresh.principal != access.principal or fresh.aliases != access.aliases:
            raise LibraryError("connected_policy_changed")

        def check(catalog):
            repository = self.connected.repository
            commands = ConnectedCommands(
                catalog, fresh, new_id=repository.new_id, now=repository.now
            )
            RotationCommands(commands).source_privacy(definition, fresh.principal.group)
            return catalog.records.generation

        return self.connected.repository._transaction(check, access=fresh)

    async def _start(
        self,
        access,
        target,
        definition,
        name,
        operation,
        admission,
        *,
        expected=None,
        confirmed=False,
        scheduled=False,
        quiet_approved=False,
        saved_source=None,
        _publisher=None,
        _group=None,
        _source_generation=None,
        _savers=None,
    ):
        binding, group = await self.capture(
            access,
            target,
            admission,
            scheduled=scheduled,
            quiet_approved=quiet_approved,
            product=definition.product,
        )
        binding.source_generation = _source_generation
        publisher = (
            ASSISTANT_ACTOR if access.actor.controller else computer_actor(access.actor.client)
        )
        if _publisher is not None:
            publisher = _publisher
        if _group is not None:
            group = _group
        run = RunRecord(
            UUID(operation), UUID(target), publisher, group, name, definition, self.clock()
        )
        original = await self.call(self.store.original, run.id)
        if original is not None:
            return await self.runtime.start(
                replace(run, started_utc=original.started_utc),
                UUID(expected) if expected else None,
                confirmed=confirmed,
                scheduled=scheduled,
            )

        # Validate every captured source, including the peer-private prohibition,
        # before creating a durable operation or replacing an existing run.
        eligible = definition
        if _source_generation is not None:
            eligible = await self.call(
                lambda: self.transaction(
                    lambda records: replace(
                        definition,
                        entries=tuple(
                            entry
                            for entry in definition.entries
                            if records.connection.execute(
                                "SELECT 1 FROM rotation_source_retirements WHERE board=? AND generation>?",
                                (str(entry.board_id), _source_generation),
                            ).fetchone()
                            is None
                        ),
                    )
                )
            )
        await self.validate_sources(binding.access, eligible)
        admission()
        binding.check(self)
        binding.initial_admission = admission
        self.bindings[run.id] = binding
        self.starting.add(run.id)
        try:
            return await self.runtime.start(
                run,
                UUID(expected) if expected else None,
                confirmed=confirmed,
                scheduled=scheduled,
                admission=admission,
                before_admit=(
                    partial(self.check_saved_source, binding.access, definition, name, saved_source)
                    if saved_source is not None
                    else None
                ),
                savers=_savers,
            )
        finally:
            binding.initial_admission = None
            self.starting.discard(run.id)
            await self.prune()

    async def start_scheduled(self, captured, definition, *, admission, scheduled, execution):
        if execution is None:
            raise ScheduleError("target_unavailable")
        execution.check()
        admission()
        result = await self.start(
            execution.access,
            captured["target_id"],
            definition,
            "rotation",
            captured["claim"],
            admission,
            scheduled=scheduled,
            quiet_approved=approved(captured),
            _publisher=PUBLICATION_ACTOR.get(),
            _source_generation=captured.get("source_generation", 0),
            _savers=captured.get("rotation_savers"),
            _group=UUID(execution.access.owner(captured["ownership"]["group"]))
            if captured.get("ownership", {}).get("group") is not None
            else None,
        )
        if result.status == RunStatus.UNCERTAIN:
            raise DeliveryUncertain()
        if result.status == RunStatus.BLOCKED:
            raise RotationConflict(result.id)
        if result.status == RunStatus.EMPTY:
            raise ScheduleError("rotation_empty")
        if result.status == RunStatus.INTERRUPTED:
            raise ScheduleError("rotation_minimum")
        return result.last is not None and result.last.outcome == SlotOutcome.PUBLISHED

    async def tick(self):
        if self.closed:
            return
        await self.runtime.initialize()
        try:
            await self.runtime.tick()
        finally:
            await self.prune()

    async def prune(self):
        active = {value[0] for value in self.runtime.clocks.values()} | self.starting
        for identity in tuple(self.bindings):
            if identity not in active:
                self.bindings.pop(identity, None)

    def begin_close(self):
        self.closed = True
        starts = frozenset(self.starts)
        for task in starts:
            if not task.done() and not task.cancelling():
                task.cancel()
        return self.publications.begin_close() | self.runtime.begin_close() | starts

    async def close(self):
        tasks = self.begin_close()
        results = await asyncio.gather(
            self.publications.close(), self.runtime.close(), *tasks, return_exceptions=True
        )
        self.bindings.clear()
        if any(
            isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError)
            for result in results
        ):
            raise LibraryError("rotation_shutdown_incomplete")
