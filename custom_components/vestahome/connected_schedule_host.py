"""Role-bound scheduling on the existing worker, SQLite ledger and HA executor."""

from dataclasses import dataclass, replace
from functools import partial
from uuid import uuid4

from .connected_schedule_requests import (
    SchedulePolicyReview,
    capture_schedule_policy,
    capture_scheduled_actor,
)
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.connected_access import Resource, evaluate
from .domain.connected_scheduling import (
    QuietHoursConsent,
    project,
    reauthorize,
    require,
    require_change,
    reviewed_ownership,
)
from .domain.library import LibraryError
from .domain.publication_content import decode
from .domain.rotations import BoardRotation
from .domain.scheduling import (
    ScheduleError,
    definition_content,
    require_reviewed_zone,
)
from .execution_targets import (
    ScheduleDestination,
    capture_schedule_binding,
    capture_virtual_note_target,
    review_schedule_write,
)
from .gateway_approvals import ApprovalError
from .target_roster import capture_roster


@dataclass(repr=False)
class ExecutionContext:
    host: object
    access: object
    policy: SchedulePolicyReview
    role_epoch: int
    destination: ScheduleDestination
    executor: str

    def check_target(self):
        self.check()
        self.destination.check()
        self.host.check_roster(self.policy.roster)

    def check(self):
        host, library = self.host, self.host.library
        if (
            library.connected_schedules is not host
            or library.service.backup_paused
            or host.settings is not self.policy.settings
            or not self.policy.is_current()
            or host.connected.authority is not self.access.authority
            or host.connected.authority.store.execution_epoch != self.role_epoch
            or host.bindings() is not self.policy.roster.binding
            or library.board_configuration.pending is not None
            or library.board_configuration.backup_held
        ):
            raise ScheduleError("target_unavailable")
        if self.destination.note is not None:
            try:
                self.destination.note.check(library, None)
            except ValueError:
                raise ScheduleError("target_unavailable") from None

    def worker_check(self):
        self.check()
        fresh = self.access.execution_access(
            self.host.connected.authority, changed=ScheduleError("target_unavailable")
        )
        self.check()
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
        self._reviewed_revocations = None

    def capture_roster(self, coordinator, profiles=None):
        try:
            return capture_roster(
                self.library, self.bindings(), coordinator=coordinator, profiles=profiles
            )
        except LibraryError:
            raise ScheduleError("target_unavailable") from None

    def check_roster(self, roster):
        if self.bindings() is not roster.binding or not roster.current(self.library):
            raise ScheduleError("target_unavailable")

    @property
    def store(self):
        return self.library.service._schedules

    def bindings(self):
        participant = self.library.board_provisioning
        if participant is None:
            raise ScheduleError("target_unavailable")
        return participant.host.current_bindings()

    async def reconcile_pending(self):
        def pause_revoked():
            store = self.connected.authority.store
            epoch = store.execution_epoch
            roles = store.snapshot or store.read_authority()

            def check():
                if epoch != store.execution_epoch or self.library.service.backup_paused:
                    raise ScheduleError("connected_policy_changed")

            if roles.get("schedule_revocations") and not roles["restore_pending"]:
                review = (self.store, max(roles["schedule_revocations"].values()))
                if review != self._reviewed_revocations and self.store.pause_revoked_schedules(
                    roles, check
                ):
                    self._reviewed_revocations = review

        snapshot = self.connected.authority.store.snapshot
        if snapshot is None or snapshot.get("schedule_revocations"):
            await self.connected._call(pause_revoked)
        if self.library.connected_rotations is not None:
            from .rotation_schedule_retirement import reconcile

            await self.connected._call(partial(reconcile, self))

    async def policy(self, admission):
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
        document = review.value.document()
        profiles = document.get("boards", document.get("appearances", ()))
        roster = self.capture_roster(
            review.value.context[0], {row["board"]: row for row in profiles}
        )
        return replace(review, roster=roster)

    async def request(self, access, request, admission, fence, register_check):
        from .note_schedule_request import TargetScheduleJournal
        from .schedule_wire import installation_page

        # The wire's target-scoped carrier has a distinct generation and actor
        # namespace. It does not choose an alternative command controller.
        owner = self.library.connected_schedules
        installation = request.get("installation", False)
        if installation and (request["op"] != "schedules" or not access.actor.controller):
            raise ScheduleError("connected_unauthorized")
        target_reader = TargetScheduleJournal.capture(self, access, request, admission)
        journal = None if installation else target_reader
        verify = partial(
            self.connected.repository.require_collection,
            access,
            request["collection"],
            error=ScheduleError,
        )
        store = self.store

        def lifetime():
            if self.library.connected_schedules is not owner or self.store is not store:
                raise ScheduleError("connected_policy_changed")
            if target_reader is not None:
                target_reader.check()

        if request["op"] == "schedule_original":
            admission()
            lifetime()
            await self.connected._call(verify)
            result = await self._read_original(access, request, journal)
            await self.connected._call(verify)
            admission()
            lifetime()
            return result
        if journal is None:
            policy = await self.policy(admission)
            register_check(lambda: self.check_roster(policy.roster))
            await self.reconcile_pending()
        else:
            policy = await self.connected.schedule_requests.target_policy(admission)
        if target_reader is not None:
            roles = access.reviewed_roles()
            if roles.get("schedule_revocations"):
                await target_reader.owner.pause_revoked_schedules(roles, admission, access.check)
        value, quiet, timezone = policy.value, policy.quiet, policy.timezone
        if request["collection"] != value.context[2]:
            raise ScheduleError("connected_library_changed")
        await self.connected._call(verify)
        op = request["op"]
        typed_rotation = op in {"schedule_rotation_change", "schedule_rotation_get"}
        if typed_rotation:
            if self.library.connected_rotations is None:
                raise ScheduleError("target_unavailable")
            op = op.replace("schedule_rotation_", "schedule_")
            request = {**request, "op": op, "rotation": True}

        def check_owner():
            lifetime()
            policy.demand_current()
            if target_reader is not None and self.library.service.backup_paused:
                raise LibraryError("library_busy")
            if journal is None and self.bindings() is not policy.roster.binding:
                raise ScheduleError("target_unavailable")

        if target_reader is not None:
            register_check(check_owner)

        target_page = None
        if installation:
            state = await target_reader.read(request, policy)
            admission()
            check_owner()
            target_page = await target_reader.project(state, op, timezone)

        def current():
            # Target journals plan under their loop lock and recheck the actor
            # on the worker at commit. Executor planning already runs there.
            if journal is not None:
                access.reviewed_roles()
            else:
                access.check()
            check_owner()

        claimed = False
        denial = "connected_unauthorized"

        async def destination(identity):
            if journal is not None and identity != VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
                raise ScheduleError("target_unavailable")
            target = await review_schedule_write(
                self.library, identity, roster=policy.roster, target_bound=journal is not None
            )

            def recheck():
                nonlocal denial
                # Visibility and authority still gate receipt delivery. A new
                # publication after claim cannot invalidate the accepted timing.
                target.check()
                if not claimed:
                    try:
                        target.require_settled()
                    except ScheduleError as error:
                        denial = error.code
                        raise

            register_check(recheck)
            return target

        def commit():
            nonlocal claimed
            access.check()
            check_owner()
            if journal is not None:
                journal.verify_source()
            try:
                fence.claim()
            except ApprovalError:
                raise ScheduleError(denial) from None
            claimed = True
            access.check()
            check_owner()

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
            if op == "schedule_change" and request["change"]["op"] in {"publish_now", "resume"}:
                selected = request["change"]["id"]
            if journal is not None:
                state = await journal.read(request, policy)
            else:
                state = await self.connected._call(
                    store.read_entries_metadata
                    if op == "schedules"
                    else partial(store.read_snapshot, entry=selected)
                )
            if journal is not None and op in ("schedules", "schedule_get"):
                admission()
                check_owner()
                response = await journal.project(state, op, timezone)
                await self.connected._call(verify)
                admission()
                check_owner()
                return response
            if op == "schedules" and "connected" not in state:
                existing = state.get("has_existing_data", False)
                await self.connected._call(verify)
                admission()
                check_owner()
                page = dict(
                    collection=value.context[2],
                    state="uninitialized",
                    store_id=state.get("store_id"),
                    generation=str(state["generation"]) if "generation" in state else None,
                    time_zone=timezone,
                    has_existing_data=existing,
                    can_initialize=access.actor.controller and not existing,
                )
                return installation_page(page, target_page)
            if state.get("connected", {}).get("collection") != value.context[2]:
                raise ScheduleError("connected_policy_required")
            if op == "schedule_get":
                if request["generation"] != str(state["generation"]):
                    raise ScheduleError("stale_schedules")
                entry = next((row for row in state["entries"] if row["id"] == request["id"]), None)
                if entry is None:
                    raise ScheduleError("schedule_missing")
                admission()
                projected = (await self.project(access, [entry], quiet, payload=True))[0]
                await self.connected._call(verify)
                admission()
                check_owner()
                return dict(
                    collection=value.context[2],
                    entry=projected,
                    generation=str(state["generation"]),
                )
            if op == "schedule_retime":
                state = await self.retime(
                    access, request, policy, current, commit, destination, journal
                )
            elif op == "schedule_reauthorize":
                state = await self.reauthorize(
                    access, request, current, commit, state, timezone, journal
                )
            elif op == "schedule_change":
                if request["change"]["op"] == "publish_now":
                    state = await self.manual(access, request, policy, admission, state, journal)
                else:
                    state = await self.change(
                        access, request, policy, current, commit, destination, state, journal
                    )
            elif op != "schedules":
                raise ScheduleError("invalid_schedule_request")
        admission()
        if journal is not None:
            response = await journal.project(state, op, timezone)
            await self.connected._call(verify)
            admission()
            check_owner()
            return response
        if op == "schedule_change" and request["change"]["op"] == "delete_selected":
            await self.connected._call(verify)
            admission()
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
        targets = self.targets(policy)
        note_targets = {target["id"] for target in targets if target.get("product") == "Note"}
        note_targets.add(VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
        can_edit_note = any(
            (
                row["target_id"] in note_targets
                and row.get("content_kind") == "rotation"
                and row.get("can_edit") is True
            )
            or (row["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID and row.get("can_retime"))
            for row in entries
        )
        note_rotation_available = can_edit_note and await self.note_rotation_available(
            policy.roster, register_check
        )
        await self.connected._call(verify)
        admission()
        if op == "schedules":
            check_owner()
        page = dict(
            collection=value.context[2],
            store_id=state["store_id"],
            generation=str(state["generation"]),
            executor=state["connected"]["executor"],
            time_zone=timezone,
            targets=targets,
            note_rotation_available=note_rotation_available,
            entries=entries,
        )
        return installation_page(page, target_page)

    async def note_rotation_available(self, roster, register_check):
        if self.library.connected_rotations is None:
            return False
        try:
            target = await capture_virtual_note_target(
                self.library, VIRTUAL_NOTE_PLAYBACK_TARGET_ID, roster=roster
            )
        except LibraryError as error:
            if error.code != "publication_target_unavailable":
                raise
            return False
        register_check(lambda: target.check(self.library, None))
        return True

    async def _read_original(self, access, request, journal):
        if journal is not None:
            return await journal.original(request)
        collection = request["collection"]
        store = self.store

        def read():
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
            return receipt

        receipt = await self.connected._call(read)
        if receipt is None:
            return None
        return dict(collection=collection, operation_id=receipt["id"], outcome=receipt["outcome"])

    def targets(self, policy):
        """Portable selectable identities; native bindings and endpoints stay local."""
        from .connected_target_presentation import portable_row

        roster = policy.roster
        self.check_roster(roster)
        visible = self.library.scheduler.target_visible
        presentation = getattr(self.library, "target_presentation", None)
        snapshot = presentation() if presentation is not None else None
        result = [
            portable_row(snapshot, target)
            for target in roster.targets.values()
            if target.store is None
            and target.product is not None
            and visible(target.native)
            and target.coordinator(self.library.scheduler.resolve) is not None
        ]
        if len(result) > 256:
            raise ScheduleError("target_unavailable")
        return result

    async def project(
        self,
        access,
        entries,
        quiet,
        *,
        payload=False,
        timing_edits=False,
        metadata=False,
        visible=True,
    ):
        def read():
            from .connected_board_savers import saver_display

            role_state = access.verified_roles()
            profiles = role_state.get("customizations", {})
            rows = []
            for entry in entries:
                row = project(
                    access,
                    entry,
                    quiet,
                    payload=payload,
                    profiles=profiles,
                    metadata=metadata or "definition_id" in entry,
                    timing_edits=timing_edits,
                    visible=visible,
                )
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

    async def _mutate(
        self, journal, command, timezone, authorize, decorate, commit, *, visible=None
    ):
        now = self.library.scheduler.clock()
        if journal is not None:
            return await journal.mutate(command, now, timezone, authorize, decorate, commit)
        return await self.connected._call(
            partial(
                self.store.mutate,
                command,
                now,
                timezone,
                authorize=authorize,
                decorate=decorate,
                before_commit=commit,
                is_visible=visible,
            )
        )

    async def reauthorize(self, access, request, current, commit, snapshot, timezone, journal):
        command = dict(
            op="reauthorize",
            id=request["id"],
            generation=request["generation"],
            request_id=request["operation"],
            confirmed=request["confirmed"],
            store_id=snapshot["store_id"],
            actor=access.actor.digest.hex(),
        )

        def authorize(value):
            current()
            if value.get("connected", {}).get("collection") != request["collection"]:
                raise ScheduleError("connected_library_changed")

        def decorate(entry):
            entry["ownership"] = reauthorize(access, entry, request["confirmed"])

        return await self._mutate(journal, command, timezone, authorize, decorate, commit)

    async def manual(self, access, request, policy, admission, state, journal):
        if journal is not None:
            # Only native administrators can publish target-bound occurrences manually.
            raise ScheduleError("invalid_schedule_request")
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

    async def retime(self, access, request, policy, current, commit, destination, journal):
        quiet, timezone = policy.quiet, policy.timezone
        if request["policy_revision"] != access.revision or not (
            access.actor.controller or access.principal.role == "Admin"
        ):
            raise ScheduleError("connected_unauthorized")
        target = await destination(request["target_id"])

        def authorize(state):
            current()
            row = next((entry for entry in state["entries"] if entry["id"] == request["id"]), None)
            if row is None:
                raise ScheduleError("connected_unauthorized")
            require_change(access, row, "retime")
            if (row["target_id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID) != (target.note is not None):
                raise ScheduleError("target_unavailable")
            content = decode(row["message"])
            target.require_content(content)
            if row.get("reason") in {"rotation_empty", "rotation_minimum", "rotation_source"}:
                raise ScheduleError(row["reason"])
            if not row.get("ownership", {}).get("private"):
                self._review_rotation(access, content, False, row)
            state["quiet"] = quiet

        def decorate(entry):
            entry["ownership"] = reviewed_ownership(
                access, entry, "retime", quiet, request["confirmed"]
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
        return await self._mutate(journal, command, timezone, authorize, decorate, commit)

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

    async def change(
        self, access, request, policy, current, commit, destination, snapshot, journal
    ):
        settings, quiet, timezone = policy.value, policy.quiet, policy.timezone
        change = request["change"]
        op = change["op"]
        if op not in {"create", "edit", "delete", "delete_selected", "resume"}:
            raise ScheduleError("invalid_schedule_request")
        deleting = op in {"delete", "delete_selected"}
        private, confirmed = request["private"], request["confirmed"]
        source_generation = None
        row = None
        target = None
        if op == "resume":
            existing = next((r for r in snapshot["entries"] if r["id"] == change["id"]), None)
            if existing is None:
                raise ScheduleError("schedule_missing")
            require_change(access, existing, op)
            target = await destination(existing["target_id"])
        elif not deleting:
            fields = change["definition"]
            rotation = definition_content(fields, note_board=journal is not None)
            if (type(rotation) is BoardRotation) != request.get("rotation", False):
                raise ScheduleError("invalid_schedule_request")
            target = await destination(fields["target_id"])
            target.require_content(rotation)
            if journal is not None and (source := request.get("source_id")):
                await journal.source(source, rotation)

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
                    if entry is None and journal is not None:
                        raise ScheduleError("invalid_note_schedule")
                    if entry is None or entry["revision"] != expected["revision"]:
                        raise ScheduleError("stale_schedules")
                    require_change(access, entry, op)
                return
            row = next((entry for entry in state["entries"] if entry["id"] == change["id"]), None)
            if row is not None:
                require_change(access, row, op)
            elif op != "create":
                raise ScheduleError("schedule_missing")
            if op == "delete":
                if not confirmed:
                    raise ScheduleError("connected_confirmation_required")
                return
            if op == "resume":
                require_reviewed_zone(row, timezone)
                content = decode(row["message"])
                target.require_content(content)
                self._review_rotation(
                    access, content, row.get("ownership", {}).get("private", False), row
                )
                return
            source_generation = self._review_rotation(
                access, rotation, private, row, request.get("saved_rotation")
            )
            state["quiet"] = quiet

        def decorate(entry):
            if op == "create":
                from .connected_board_savers import capture_from_library, capture_rotation

                def savers(catalog):
                    return {"rotation_savers": capture_rotation(catalog, access, rotation)}

                if request.get("rotation", False):
                    entry.update(self.connected.repository._transaction(savers, access=access))
                elif source := request.get("source_id"):
                    saver = (
                        journal.saver
                        if journal is not None
                        else capture_from_library(
                            self.connected.repository, access, source, rotation
                        )
                    )
                    if saver is not None:
                        entry.update(
                            board_saver=list(saver) if journal is not None else saver,
                            saved_board_id=source,
                        )
            if request.get("rotation", False) and "source_generation" not in entry:
                entry["source_generation"] = source_generation
                if saved := request.get("saved_rotation"):
                    entry["saved_rotation_id"] = saved[0]
            entry["ownership"] = reviewed_ownership(
                access,
                entry,
                op,
                quiet,
                confirmed,
                private=private,
                rotation_collection=settings.context[2] if request.get("rotation", False) else None,
            )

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

        return await self._mutate(
            journal,
            command,
            timezone,
            authorize,
            decorate,
            commit,
            visible=target.matches if op == "resume" else None,
        )

    async def pause_authorization(self, entry, policy):
        """Return only the worker check for Hide, never an execution grant."""
        try:
            policy.demand_current()
            target = await capture_schedule_binding(
                self.library, entry["target_id"], roster=policy.roster
            )
            target.check_binding()
            context = await self._review_actor(entry, policy, target, None)
            context.check()
            target.check_binding()
            self.check_roster(policy.roster)
            return context.authorize
        except Exception:
            raise ScheduleError("target_unavailable") from None

    async def execution(self, entry, *, access=None, policy=None, reviewed_note=None):
        """Capture approved creator authority before a claim; revoked work stays held."""
        try:
            if policy is None:
                policy = await self.policy(lambda: None)
            policy.demand_current()
            destination = await capture_schedule_binding(
                self.library, entry["target_id"], roster=policy.roster, reviewed_note=reviewed_note
            )
            destination.check()
            context = await self._review_actor(entry, policy, destination, access)
            context.check_target()
            return context
        except Exception:
            # Holds never become publication permission or automatic local failover.
            if access is not None:
                raise ScheduleError("target_unavailable") from None
            return None

    async def _review_actor(self, entry, policy, destination, access):
        destination.require_content(decode(entry["message"]))

        def capture():
            authority = self.connected.authority
            # Capture the epoch before a queued revoke and reapproval can replace it.
            role_epoch = authority.store.execution_epoch
            if access is not None:
                if access.authority is not authority or access.restore_review:
                    raise ScheduleError("target_unavailable")
                access.check()
                captured_access = access
                require(captured_access, "EditSchedule", entry)
            else:
                captured_access = capture_scheduled_actor(authority, authority.store.read(), entry)
            state = self.store.read_snapshot()
            if state.get("connected", {}).get("collection") != policy.value.context[2]:
                raise ScheduleError("connected_library_changed")
            return captured_access, state["connected"]["executor"], role_epoch

        captured_access, executor, role_epoch = await self.connected._call(capture)
        return ExecutionContext(self, captured_access, policy, role_epoch, destination, executor)
