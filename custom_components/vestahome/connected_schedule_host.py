"""Role-bound scheduling on the existing worker, SQLite ledger and HA executor."""

import hashlib
import json
from dataclasses import dataclass
from functools import partial
from uuid import uuid4

from .connected_library_authority import ServerActor
from .connected_schedule_requests import (
    SchedulePolicyReview,
    capture_schedule_policy,
    capture_scheduled_computer,
    require_schedule_collection,
)
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.connected_access import Resource, evaluate
from .domain.connected_scheduling import (
    QuietHoursConsent,
    project,
    quiet_approval,
    require,
    resource,
)
from .domain.library import LibraryError
from .domain.publication_content import decode
from .domain.rotations import BoardRotation
from .domain.scheduling import ScheduleError, definition, require_reviewed_zone
from .execution_targets import capture_virtual_note_target, review_virtual_note_target
from .publication_author import ASSISTANT_ACTOR, assistant_group


async def _capture_note_schedule_target(library):
    try:
        return await capture_virtual_note_target(library, VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
    except LibraryError:
        raise ScheduleError("target_unavailable") from None


def _can_retime(access, entry):
    from .domain.connected_scheduling import can_retime

    return can_retime(access, resource(access, entry))


@dataclass(repr=False)
class ExecutionContext:
    host: object
    access: object
    policy: SchedulePolicyReview
    role_epoch: int
    binding: object
    native: str
    coordinator: object
    executor: str
    virtual_target: object = None
    note_target: object = None

    def check_target(self):
        self.check()
        resolve = self.host.library.scheduler.resolve
        if self.note_target is None and resolve(self.native) is not self.coordinator:
            raise ScheduleError("target_unavailable")
        if self.virtual_target is not None:
            self.host.check_virtual(self.virtual_target)

    def check(self):
        host, library = self.host, self.host.library
        if (
            library.connected_schedules is not host
            or library.service.backup_paused
            or host.settings is not self.policy.settings
            or not self.policy.is_current()
            or host.connected.authority is not self.access.authority
            or host.connected.authority.store.execution_epoch != self.role_epoch
            or host.bindings() is not self.binding
            or self.virtual_target is not None
            and host._virtual is not self.virtual_target
            or library.board_configuration.pending is not None
            or library.board_configuration.backup_held
        ):
            raise ScheduleError("target_unavailable")
        if self.note_target is not None:
            try:
                self.note_target.check(library, None)
            except ValueError:
                raise ScheduleError("target_unavailable") from None

    def worker_check(self):
        self.check()
        # Display metadata shares the durable role revision but cannot alter its
        # authority image. Real role/link/revoke changes advance role_epoch and
        # still retire this execution, including changes that later switch back.
        fresh = self.host.connected.authority.capture(self.access.actor)
        self.check()
        if fresh.principal != self.access.principal or fresh.aliases != self.access.aliases:
            raise ScheduleError("target_unavailable")
        self.access = fresh

    def authorize(self, state, entry):
        self.worker_check()
        if state.get("connected", {}).get("executor") != self.executor:
            raise ScheduleError("schedule_executor_changed")
        require_reviewed_zone(entry, self.policy.timezone)
        if not self.access.actor.controller or entry["ownership"]["group"] is None:
            require(self.access, "EditSchedule", entry)


@dataclass(frozen=True, slots=True, repr=False)
class ManualScheduleReview:
    """Bind one Publish Now to the reviewed actor, occurrence and live execution fences."""

    execution: ExecutionContext
    actor: bytes
    operation: str
    entry: dict
    consent: QuietHoursConsent

    def check(self, request):
        self.execution.check_target()
        if (
            self.execution.access.actor.digest != self.actor
            or request["request_id"] != self.operation
            or request["id"] != self.entry["id"]
            or request["revision"] != self.entry["revision"]
            or request["override_quiet"] is not self.consent.permits(scheduled=False)
        ):
            raise ScheduleError("stale_schedules")

    def authorize(self, state, entry):
        if entry != self.entry:
            raise ScheduleError("stale_schedules")
        self.execution.authorize(state, entry)


class ConnectedScheduleHost:
    """Explicit composition does not transfer local jobs or create a second timer."""

    def __init__(self, library):
        self.library = library
        self.connected = library.connected_library
        self.settings = library.shared_settings
        self._virtual = None
        self._virtual_provider = None

    def refresh_virtual(self, coordinator):
        """Capture native proof on-loop; workers consume only immutable metadata."""
        provider = getattr(self.library, "assistant_playground", None)
        virtual = provider() if provider is not None else None
        binding = self.bindings()
        from .domain.assistant_playground import assistant_playground_identity

        if virtual is not None and (
            virtual.identity != assistant_playground_identity(coordinator)
            or virtual.identity in binding.native
            or virtual.native in binding.native.values()
        ):
            raise ScheduleError("target_unavailable")
        if provider is not self._virtual_provider or virtual != self._virtual:
            self._virtual_provider, self._virtual = provider, virtual

    def check_virtual(self, captured):
        provider = self._virtual_provider
        if (
            captured is not self._virtual
            or getattr(self.library, "assistant_playground", None) is not provider
            or provider is None
            or provider() != captured
        ):
            raise ScheduleError("target_unavailable")

    @property
    def store(self):
        return self.library.service._schedules

    def bindings(self):
        participant = self.library.board_provisioning
        if participant is None:
            raise ScheduleError("target_unavailable")
        return participant.host.current_bindings()

    async def reconcile_rotation_sources(self):
        if self.library.connected_rotations is not None:
            from .rotation_schedule_retirement import reconcile

            await self.connected._call(partial(reconcile, self))

    def native(self, target):
        binding = self.bindings()
        if self._virtual is not None and target == self._virtual.identity:
            return self._virtual.native
        if target not in binding.available:
            raise ScheduleError("target_unavailable")
        return binding.native[target]

    def _schedule_target_product(self, native):
        coordinator = self.library.scheduler.resolve(native)
        return None if coordinator is None else getattr(coordinator, "product", "Flagship")

    @staticmethod
    def _schedule_product(message):
        from .domain.publication_content import decode, product

        return product(decode(message))

    async def policy(self, admission):
        review = await self._review_policy(admission)
        return review.value, review.quiet, review.timezone

    async def _review_policy(self, admission):
        admission()
        if (
            self.library.connected_schedules is not self
            or self.library.connected_library is not self.connected
            or self.library.shared_settings is not self.settings
            or self.library._stop_task is not None
        ):
            raise ScheduleError("connected_policy_required")
        review = await capture_schedule_policy(
            self.library, self.connected, self.settings, admission
        )
        self.refresh_virtual(review.value.context[0])
        return review

    async def request(self, access, request, admission, fence, register_check=lambda _check: None):
        if request["op"] == "schedule_original":
            return await self._read_original(access, request, admission)
        policy = await self._review_policy(admission)
        value, quiet, timezone = policy.value, policy.quiet, policy.timezone
        virtual = self._virtual
        if virtual is not None:
            register_check(lambda: self.check_virtual(virtual))
        await self.reconcile_rotation_sources()
        if request["collection"] != value.context[2]:
            raise ScheduleError("connected_library_changed")
        await self.connected._call(
            partial(require_schedule_collection, self.connected, access, request["collection"])
        )
        op = request["op"]
        typed_rotation = op in {"schedule_rotation_change", "schedule_rotation_get"}
        if typed_rotation:
            if self.library.connected_rotations is None:
                raise ScheduleError("target_unavailable")
            op = op.replace("schedule_rotation_", "schedule_")
            request = {**request, "op": op, "rotation": True}
        store = self.store
        await self.connected._call(access.check)

        def check_owner():
            if self.library.connected_schedules is not self or self.store is not store:
                raise ScheduleError("connected_policy_changed")
            policy.demand_current()

        def current():
            # Native HA callbacks are checked on the loop by CommitFence.
            access.check()
            check_owner()

        def commit():
            current()
            fence.claim()
            current()

        if op == "schedule_initialize":
            if not access.actor.controller or request["confirmed"] is not True:
                raise ScheduleError("connected_unauthorized")

            def initialize():
                current()
                state = store.snapshot()
                expected = (
                    state.get("store_id"),
                    str(state["generation"]) if "generation" in state else None,
                )
                if expected != (request["store_id"], request["generation"]):
                    raise ScheduleError("stale_schedules")
                if state["state"] == "uninitialized":
                    return store.initialize(
                        connected=dict(
                            collection=value.context[2], executor=str(uuid4()), zone=timezone
                        ),
                        quiet=quiet,
                        before_commit=commit,
                    )
                if state["state"] != "ready":
                    raise ScheduleError("schedules_unavailable")
                if "connected" in state:
                    if state["connected"]["collection"] != value.context[2]:
                        raise ScheduleError("connected_library_changed")
                    return state
                if state["entries"] or state["receipts"]:
                    raise ScheduleError("schedule_handoff_required")

                def change(row):
                    current()
                    row["connected"] = dict(
                        collection=value.context[2], executor=str(uuid4()), zone=timezone
                    )
                    row["quiet"] = quiet
                    row["generation"] += 1
                    return {"state": "ready", **row}

                return store._run(change, write=True, before_commit=commit)

            state = await self.connected._call(initialize)
        else:
            selected = request["id"] if op == "schedule_get" else None
            if op == "schedule_change" and request["change"]["op"] == "publish_now":
                selected = request["change"]["id"]
            state = await self.connected._call(
                store.read_entries_metadata
                if op == "schedules"
                else partial(store.read_snapshot, entry=selected)
            )
            if op == "schedules" and "connected" not in state:
                existing = state.get("has_existing_data", False)
                await self.connected._call(access.check)
                admission()
                check_owner()
                return dict(
                    collection=value.context[2],
                    state="uninitialized",
                    store_id=state.get("store_id"),
                    generation=str(state["generation"]) if "generation" in state else None,
                    time_zone=timezone,
                    has_existing_data=existing,
                    can_initialize=access.actor.controller and not existing,
                )
            if state.get("connected", {}).get("collection") != value.context[2]:
                raise ScheduleError("connected_policy_required")
            if op == "schedule_get":
                if request["generation"] != str(state["generation"]):
                    raise ScheduleError("stale_schedules")
                entry = next((row for row in state["entries"] if row["id"] == request["id"]), None)
                if entry is None:
                    raise ScheduleError("schedule_missing")
                await self.connected._call(access.check)
                admission()
                projected = (await self.project(access, [entry], quiet, payload=True))[0]
                check_owner()
                return dict(
                    collection=value.context[2],
                    entry=projected,
                    generation=str(state["generation"]),
                )
            if op == "schedule_retime":
                state = await self.retime(access, request, quiet, timezone, current, commit)
            elif op == "schedule_reauthorize":
                state = await self.reauthorize(access, request, current, commit)
            elif op == "schedule_change":
                if request["change"]["op"] == "publish_now":
                    state = await self.manual(access, request, policy, admission, state)
                else:
                    state = await self.change(
                        access, request, value, quiet, timezone, current, commit
                    )
            elif op != "schedules":
                raise ScheduleError("invalid_schedule_request")
        await self.connected._call(access.check)
        admission()
        if op == "schedule_change" and request["change"]["op"] == "delete_selected":
            return dict(
                collection=value.context[2],
                operation_id=request["change"]["request_id"],
                outcome="committed",
            )
        entries = await self.project(
            access,
            state["entries"],
            quiet,
            timing_edits=request.get("timing_edits") == 1,
            metadata=op == "schedules",
        )
        can_resume_note = any(
            row["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
            and row["state"] == "paused"
            and row.get("content_kind") == "rotation"
            and row.get("can_edit") is True
            for row in entries
        )
        note_rotation_available = can_resume_note and await self.note_rotation_available(
            register_check
        )
        if op == "schedules":
            check_owner()
        return dict(
            collection=value.context[2],
            store_id=state["store_id"],
            generation=str(state["generation"]),
            executor=state["connected"]["executor"],
            time_zone=timezone,
            targets=self.targets(value),
            note_rotation_available=note_rotation_available,
            entries=entries,
        )

    async def note_rotation_available(self, register_check):
        if self.library.connected_rotations is None:
            return False
        try:
            target = await _capture_note_schedule_target(self.library)
        except ScheduleError as error:
            if error.code != "target_unavailable":
                raise
            return False
        register_check(lambda: target.check(self.library, None))
        return True

    async def _read_original(self, access, request, admission):
        collection = request["collection"]
        store = self.store

        def read():
            access.check()
            require_schedule_collection(self.connected, access, collection)
            state = store.read_snapshot(original=request["operation"])
            if state.get("connected", {}).get("collection") != collection:
                raise ScheduleError("connected_policy_required")
            if state["store_id"] != request["store_id"]:
                raise ScheduleError("stale_schedules")
            receipt = next(
                (row for row in state["receipts"] if row["id"] == request["operation"]), None
            )
            if receipt is not None and receipt.get("actor") != access.actor.digest.hex():
                raise ScheduleError("connected_unauthorized")
            access.check()
            return receipt

        admission()
        receipt = await self.connected._call(read)
        admission()
        if self.library.connected_schedules is not self or self.store is not store:
            raise ScheduleError("connected_policy_changed")
        if receipt is None:
            return None
        return dict(collection=collection, operation_id=receipt["id"], outcome=receipt["outcome"])

    def targets(self, settings):
        """Portable selectable identities; native bindings and endpoints stay local."""
        from .connected_target_presentation import display_name

        document = settings.document()
        profiles = document.get("boards", document.get("appearances", []))
        binding = self.bindings()
        visible = self.library.scheduler.target_visible
        presentation = getattr(self.library, "target_presentation", None)
        snapshot = presentation() if presentation is not None else None
        result = [
            dict(
                id=profile["board"],
                name=display_name(
                    snapshot, binding.native[profile["board"]], profile.get("name", "Shared board")
                ),
                special_bit=profile.get("special_bit", "Heart"),
                **({"product": "Note"} if profile.get("device_type") == "Note" else {}),
            )
            for profile in profiles
            if profile["board"] in binding.available and visible(binding.native[profile["board"]])
        ]
        if self._virtual is not None and visible(self._virtual.native):
            result.append(
                dict(
                    id=self._virtual.identity,
                    name=display_name(snapshot, self._virtual.native, self._virtual.name),
                    special_bit=self._virtual.special_bit,
                )
            )
        if len(result) > 256:
            raise ScheduleError("target_unavailable")
        return result

    async def project(
        self, access, entries, quiet, *, payload=False, timing_edits=False, metadata=False
    ):
        def read():
            from .connected_board_savers import saver_display

            role_state = access.verified_roles()
            profiles = role_state.get("customizations", {})
            rows = []
            for entry in entries:
                row = project(
                    access, entry, quiet, payload=payload, profiles=profiles, metadata=metadata
                )
                if timing_edits:
                    can_retime = _can_retime(access, entry)
                    if row["redacted"] or can_retime:
                        row["can_retime"] = can_retime
                if not row["redacted"]:
                    if "board_saver" in entry:
                        row["last_saver"] = saver_display(entry["board_saver"], role_state)
                    if payload and "rotation_savers" in entry:
                        from .domain.publication_content import decode

                        rotation = decode(entry["message"])
                        row["last_savers"] = {
                            str(occurrence.id): saver_display(saver, role_state)
                            for occurrence in rotation.entries
                            if (saver := entry["rotation_savers"].get(str(occurrence.id)))
                            is not None
                        }
                rows.append(row)
            access.check()
            return rows

        return await self.connected._call(read)

    async def reauthorize(self, access, request, current, commit):
        if request["confirmed"] is not True:
            raise ScheduleError("connected_confirmation_required")
        fingerprint = hashlib.sha256(
            json.dumps([request, access.actor.digest.hex()], sort_keys=True).encode()
        ).hexdigest()

        def change(value):
            current()
            for receipt in value["receipts"]:
                if receipt["id"] == request["operation"]:
                    if receipt["fingerprint"] != fingerprint:
                        raise ScheduleError("schedule_operation_reused")
                    return {"state": "ready", **value}
            if request["generation"] != str(value["generation"]):
                raise ScheduleError("stale_schedules")
            entry = next((row for row in value["entries"] if row["id"] == request["id"]), None)
            if entry is None or entry["state"] == "claimed":
                raise ScheduleError("schedule_running")
            if not access.actor.controller:
                require(access, "EditSchedule", entry)
            entry["ownership"]["authorized_by"] = access.actor.client
            entry["revision"] += 1
            value["generation"] += 1
            value["receipts"] = [
                *value["receipts"],
                dict(
                    id=request["operation"],
                    fingerprint=fingerprint,
                    outcome="committed",
                    actor=access.actor.digest.hex(),
                ),
            ][-256:]
            return {"state": "ready", **value}

        return await self.connected._call(
            partial(self.store._run, change, write=True, before_commit=commit)
        )

    async def manual(self, access, request, policy, admission, state):
        change = request["change"]
        entry = next((row for row in state["entries"] if row["id"] == change["id"]), None)
        if entry is None:
            raise ScheduleError("schedule_missing")
        require(access, "EditSchedule", entry)
        if change["override_quiet"] and (
            not request["confirmed"]
            or evaluate(access.principal, "ApproveQuietHoursOverride", Resource("SharedSettings"))
            != "ConfirmationRequired"
        ):
            raise ScheduleError("connected_confirmation_required")
        execution = await self.execution(entry, access=access, policy=policy)
        review = ManualScheduleReview(
            execution,
            access.actor.digest,
            change["request_id"],
            entry,
            QuietHoursConsent.manual(change["override_quiet"] and request["confirmed"]),
        )
        admission()
        state, _receipt = await self.library.scheduler.publish_now(
            change, admission=admission, review=review
        )
        return state

    async def retime(self, access, request, quiet, timezone, current, commit):
        if request["policy_revision"] != access.revision or not (
            access.actor.controller or access.principal.role == "Admin"
        ):
            raise ScheduleError("connected_unauthorized")
        target = request["target_id"]
        product = None
        if target == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
            note_target = await _capture_note_schedule_target(self.library)
            native = note_target.native
        else:
            note_target = None
            native = self.native(target)
            product = self._schedule_target_product(native)

        def authorize(state):
            current()
            row = next((entry for entry in state["entries"] if entry["id"] == request["id"]), None)
            if row is None or not _can_retime(access, row):
                raise ScheduleError("connected_unauthorized")
            if (row["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID) != (note_target is not None):
                raise ScheduleError("target_unavailable")
            if note_target is not None:
                note_target.check(self.library, None)
            elif self.native(target) != native or product != self._schedule_product(row["message"]):
                raise ScheduleError("target_unavailable")
            if row["reason"] in {"rotation_empty", "rotation_minimum", "rotation_source"}:
                raise ScheduleError(row["reason"])
            if not row["ownership"]["private"]:
                self._review_rotation(access, decode(row["message"]), False, row)
            state["quiet"] = quiet

        def decorate(entry):
            entry["ownership"]["approval"] = quiet_approval(
                access, entry, quiet, request["confirmed"]
            )

        command = dict(
            op="retime",
            id=request["id"],
            revision=request["revision"],
            store_id=request["store_id"],
            generation=request["generation"],
            request_id=request["operation"],
            actor=access.actor.digest.hex(),
            policy_revision=request["policy_revision"],
            confirmed=request["confirmed"],
            timing={key: request[key] for key in ("target_id", "local", "repeat")},
        )
        return await self.connected._call(
            partial(
                self.store.mutate,
                command,
                self.library.scheduler.clock(),
                timezone,
                authorize=authorize,
                decorate=decorate,
                before_commit=commit,
            )
        )

    def _review_rotation(self, access, content, private, row, saved=None):
        """Admit captured content on the retained worker, never from a client privacy hint."""
        if type(content) is not BoardRotation:
            return None
        if row and row["ownership"]["private"] and not private:
            raise ScheduleError("connected_unauthorized")
        host = self.library.connected_rotations
        if host is None:
            raise ScheduleError("target_unavailable")
        try:
            if saved:
                host.check_saved_source(access, content, None, saved, public_schedule=not private)
            generation, _ = host.validate_sources_on_worker(
                access,
                content,
                public_schedule=not private,
                saved_rotation_id=row.get("saved_rotation_id") if row else None,
            )
            return generation
        except LibraryError as error:
            raise ScheduleError(error.code) from None

    async def change(self, access, request, settings, quiet, timezone, current, commit):
        store = self.store
        change = request["change"]
        op = change["op"]
        if op not in {"create", "edit", "delete", "delete_selected", "resume"}:
            raise ScheduleError("invalid_schedule_request")
        deleting = op in {"delete", "delete_selected"}
        private, confirmed = request["private"], request["confirmed"]
        source_generation = None
        row = None
        native = None
        note_target = None
        if op == "resume":
            state = await self.connected._call(partial(store.read_snapshot, entry=change["id"]))
            if any(
                entry["id"] == change["id"]
                and entry["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
                for entry in state.get("entries", ())
            ):
                note_target = await _capture_note_schedule_target(self.library)
        if not deleting and op != "resume":
            fields = definition(change["definition"])
            rotation = decode(fields["message"])
            if (type(rotation) is BoardRotation) != request.get("rotation", False):
                raise ScheduleError("invalid_schedule_request")
            if fields["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
                note_target = await _capture_note_schedule_target(self.library)
            else:
                native = self.native(fields["target_id"])
                if self._schedule_target_product(native) != self._schedule_product(
                    fields["message"]
                ) or not self.library.scheduler.target_visible(native):
                    raise ScheduleError("target_unavailable")

        def authorize(state):
            nonlocal row, source_generation
            current()
            if state.get("connected", {}).get("collection") != settings.context[2]:
                raise ScheduleError("connected_library_changed")
            if op == "delete_selected":
                if not confirmed or not change["confirm"]:
                    raise ScheduleError("connected_confirmation_required")
                current_rows = {entry["id"]: entry for entry in state["entries"]}
                for expected in change["entries"]:
                    entry = current_rows.get(expected["id"])
                    if entry is None or entry["revision"] != expected["revision"]:
                        raise ScheduleError("stale_schedules")
                    require(access, "CancelSchedule", entry)
                return
            row = next((entry for entry in state["entries"] if entry["id"] == change["id"]), None)
            if row is not None:
                require(access, "CancelSchedule" if op == "delete" else "EditSchedule", row)
            elif op != "create":
                raise ScheduleError("schedule_missing")
            if op == "delete":
                if not confirmed:
                    raise ScheduleError("connected_confirmation_required")
                return
            if op == "resume":
                if private or confirmed or request.get("rotation", False):
                    raise ScheduleError("invalid_schedule_request")
                require_reviewed_zone(row, timezone)
                self._review_rotation(
                    access, decode(row["message"]), row["ownership"]["private"], row
                )
                if row["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
                    if note_target is None:
                        raise ScheduleError("stale_schedules")
                    note_target.check(self.library, None)
                return
            source_generation = self._review_rotation(
                access, rotation, private, row, request.get("saved_rotation")
            )
            if note_target is not None:
                note_target.check(self.library, None)
            elif self.native(fields["target_id"]) != native:
                raise ScheduleError("target_unavailable")
            state["quiet"] = quiet

        def decorate(entry):
            if op == "resume":
                entry["ownership"]["approval"] = quiet_approval(
                    access, entry, quiet, False, resume=True
                )
                return
            if op == "create":
                from .connected_board_savers import capture_from_library, capture_rotation

                def savers(catalog):
                    return {"rotation_savers": capture_rotation(catalog, access, rotation)}

                if request.get("rotation", False):
                    entry.update(self.connected.repository._transaction(savers, access=access))
                elif source := request.get("source_id"):
                    saver = capture_from_library(
                        self.connected.repository, access, source, rotation
                    )
                    if saver is not None:
                        entry.update(board_saver=saver, saved_board_id=source)
            if request.get("rotation", False) and "source_generation" not in entry:
                entry["source_generation"] = source_generation
                if saved := request.get("saved_rotation"):
                    entry["saved_rotation_id"] = saved[0]
            owner = (
                row["ownership"]
                if row is not None
                else dict(
                    group=str(assistant_group(settings.context[2]))
                    if access.actor.controller and private
                    else access.principal.group,
                    creator=ASSISTANT_ACTOR
                    if access.actor.controller and private
                    else access.actor.client,
                    authorized_by=access.actor.client,
                    private=private,
                    approval=None,
                )
            )
            if access.actor.controller and private and not request.get("rotation", False):
                raise ScheduleError("connected_unauthorized")
            owner = {**owner, "private": private, "authorized_by": access.actor.client}
            # Privacy-only edits preserve the already approved execution definition.
            entry["ownership"] = owner
            owner["approval"] = quiet_approval(access, entry, quiet, confirmed)

        command = {
            **change,
            "actor": access.actor.digest.hex(),
            "private": private,
            "confirmed": confirmed,
        }
        if "source_id" in request:
            command["source_id"] = request["source_id"]
        if "saved_rotation" in request:
            command["saved_rotation"] = request["saved_rotation"]

        def resume_target_visible(target):
            if target != VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
                return self.library.scheduler.target_visible(self.native(target))
            if note_target is None:
                return False
            note_target.check(self.library, None)
            return True

        return await self.connected._call(
            partial(
                store.mutate,
                command,
                self.library.scheduler.clock(),
                timezone,
                authorize=authorize,
                decorate=decorate,
                before_commit=commit,
                **({"is_visible": resume_target_visible} if op == "resume" else {}),
            )
        )

    async def execution(self, entry, *, access=None, policy=None, reviewed_note=None):
        """Capture approved creator authority before a claim; revoked work stays held."""
        try:
            if policy is None:
                policy = await self._review_policy(lambda: None)
            policy.demand_current()
            value = policy.value
            binding = self.bindings()
            note_target = None
            if reviewed_note is not None:
                # The frame owner already holds the visibility lock for the joint
                # collision write. Re-entering snapshot() would wait on that lock.
                note_target = review_virtual_note_target(self.library, entry["target_id"])
                if note_target.owner is not reviewed_note:
                    raise ScheduleError("target_unavailable")
            elif entry["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
                note_target = await _capture_note_schedule_target(self.library)
            native = (
                note_target.native if note_target is not None else self.native(entry["target_id"])
            )

            coordinator = (
                note_target.coordinator
                if note_target is not None
                else self.library.scheduler.resolve(native)
            )
            if note_target is None and (
                coordinator is None
                or getattr(coordinator, "product", "Flagship")
                != self._schedule_product(entry["message"])
            ):
                raise ScheduleError("target_unavailable")

            def capture():
                authority = self.connected.authority
                ownership = entry["ownership"]
                if access is not None:
                    access.check()
                    captured_access = authority.capture(access.actor)
                    require(captured_access, "EditSchedule", entry)
                elif ownership["authorized_by"] is not None:
                    captured_access = capture_scheduled_computer(
                        authority, authority.store.read(), entry
                    )
                else:
                    captured_access = authority.capture(
                        ServerActor(None, "ha_scheduler", "ha_scheduler", True)
                    )
                    if ownership["group"] is None:
                        require(captured_access, "EditSchedule", entry)
                state = self.store.read_snapshot()
                if state.get("connected", {}).get("collection") != value.context[2]:
                    raise ScheduleError("connected_library_changed")
                return captured_access, state["connected"]["executor"]

            captured_access, executor = await self.connected._call(capture)
            context = ExecutionContext(
                self,
                captured_access,
                policy,
                self.connected.authority.store.execution_epoch,
                binding,
                native,
                coordinator,
                executor,
                self._virtual
                if self._virtual is not None and self._virtual.native == native
                else None,
                note_target,
            )
            context.check_target()
            return context
        except Exception:
            # Holds never become publication permission or automatic local failover.
            if access is not None:
                raise ScheduleError("target_unavailable") from None
            return None
