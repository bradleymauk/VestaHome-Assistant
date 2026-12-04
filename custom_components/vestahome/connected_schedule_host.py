"""Role-bound scheduling on the existing worker, SQLite ledger and HA executor."""

import hashlib
import json
from dataclasses import dataclass
from functools import partial
from uuid import uuid4

from .connected_library_authority import ServerActor
from .connected_role_store import canonical
from .domain.connected_access import Resource, evaluate
from .domain.connected_scheduling import (
    approved,
    project,
    quiet_from_shared,
    require,
    resource,
    signature,
)
from .domain.scheduling import ScheduleError, definition, instant, is_quiet
from .publication_author import ASSISTANT_ACTOR, assistant_group
from .schedule_store import RESTORE_HOLD


def _can_retime(access, entry):
    schedule = resource(access, entry)
    view = evaluate(access.principal, "View", schedule)
    if view == "Redacted":
        return access.actor.controller or access.principal.role == "Admin"
    return (
        access.actor.controller
        and view == "Allowed"
        and not schedule.private
        and schedule.owner is not None
    )


@dataclass(repr=False)
class ExecutionContext:
    host: object
    access: object
    quiet: dict
    zone: str
    policy_epoch: int
    role_epoch: int
    binding: object
    native: str
    executor: str
    virtual_target: object = None

    def check_target(self):
        self.check()
        if self.virtual_target is not None:
            self.host.check_virtual(self.virtual_target)

    def check(self):
        host, library = self.host, self.host.library
        if (
            library.connected_schedules is not host
            or library._stop_task is not None
            or library.service.backup_paused
            or library.shared_settings is not host.settings
            or host.settings.host.closed
            or host.settings.host.paused
            or host.settings.host.execution_epoch != self.policy_epoch
            or host.connected.authority.store.execution_epoch != self.role_epoch
            or host.bindings() is not self.binding
            or self.virtual_target is not None
            and host._virtual is not self.virtual_target
            or library.board_configuration.pending is not None
            or library.board_configuration.backup_held
        ):
            raise ScheduleError("target_unavailable")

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
        if entry["zone"] != self.zone:
            raise ScheduleError("schedule_zone_review_required")
        if not self.access.actor.controller or entry["ownership"]["group"] is None:
            require(self.access, "EditSchedule", entry)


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

    async def policy(self, admission):
        admission()
        if (
            self.library.connected_schedules is not self
            or self.library.connected_library is not self.connected
            or self.library.shared_settings is not self.settings
            or self.library._stop_task is not None
        ):
            raise ScheduleError("connected_policy_required")
        value = await self.settings.host.read(admission)
        self.refresh_virtual(value.context[0])
        policy = value.document()
        return value, quiet_from_shared(policy["quiet_hours"]), policy["quiet_hours"]["time_zone"]

    async def request(self, access, request, admission, fence, register_check=lambda _check: None):
        value, quiet, timezone = await self.policy(admission)
        virtual = self._virtual
        if virtual is not None:
            register_check(lambda: self.check_virtual(virtual))
        await self.reconcile_rotation_sources()
        content = await self.connected._call(
            partial(self.connected.repository.query, access, {"op": "policy"})
        )
        if content["collection"] != value.context[2] or request["collection"] != value.context[2]:
            raise ScheduleError("connected_library_changed")
        op = request["op"]
        typed_rotation = op in {"schedule_rotation_change", "schedule_rotation_get"}
        if typed_rotation:
            if self.library.connected_rotations is None:
                raise ScheduleError("target_unavailable")
            op = op.replace("schedule_rotation_", "schedule_")
            request = {**request, "op": op, "rotation": True}
        store = self.store
        await self.connected._call(access.check)
        policy_epoch = self.settings.host.execution_epoch

        def current():
            # SQLite callbacks run on the retained worker. Native HA reviewers
            # belong to the event loop; CommitFence rechecks them there before
            # claiming the transaction's one-use commit permit.
            access.check()
            if (
                self.library.connected_schedules is not self
                or self.library.shared_settings is not self.settings
                or self.settings.host.closed
                or self.settings.host.paused
                or self.settings.host.execution_epoch != policy_epoch
            ):
                raise ScheduleError("connected_policy_changed")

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
            state = await self.connected._call(store.snapshot)
            if op == "schedules" and "connected" not in state:
                existing = bool(state.get("entries") or state.get("receipts"))
                await self.connected._call(access.check)
                admission()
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
            if op == "schedule_original":
                if state["store_id"] != request["store_id"]:
                    raise ScheduleError("stale_schedules")
                receipt = next(
                    (row for row in state["receipts"] if row["id"] == request["operation"]), None
                )
                if receipt is not None and receipt.get("actor") != access.actor.digest.hex():
                    raise ScheduleError("connected_unauthorized")
                await self.connected._call(access.check)
                return (
                    None
                    if receipt is None
                    else dict(
                        collection=value.context[2],
                        operation_id=receipt["id"],
                        outcome=receipt["outcome"],
                    )
                )
            if op == "schedule_get":
                if request["generation"] != str(state["generation"]):
                    raise ScheduleError("stale_schedules")
                entry = next((row for row in state["entries"] if row["id"] == request["id"]), None)
                if entry is None:
                    raise ScheduleError("schedule_missing")
                await self.connected._call(access.check)
                admission()
                if self.settings.host.execution_epoch != policy_epoch:
                    raise ScheduleError("connected_policy_changed")
                return dict(
                    collection=value.context[2],
                    entry=(await self.project(access, [entry], quiet, payload=True))[0],
                    generation=str(state["generation"]),
                )
            if op == "schedule_retime":
                state = await self.retime(access, request, quiet, timezone, current, commit)
            elif op == "schedule_reauthorize":
                state = await self.reauthorize(access, request, current, commit)
            elif op == "schedule_change":
                if request["change"]["op"] == "publish_now":
                    state = await self.manual(access, request, quiet, admission)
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
            access, state["entries"], quiet, timing_edits=request.get("timing_edits") == 1
        )
        return dict(
            collection=value.context[2],
            store_id=state["store_id"],
            generation=str(state["generation"]),
            executor=state["connected"]["executor"],
            time_zone=timezone,
            targets=self.targets(value),
            entries=entries,
        )

    def targets(self, settings):
        """Portable selectable identities; native bindings and endpoints stay local."""
        document = settings.document()
        profiles = document.get("boards", document.get("appearances", []))
        binding = self.bindings()
        visible = self.library.scheduler.target_visible
        result = [
            dict(
                id=profile["board"],
                name=profile.get("name", "Shared board"),
                special_bit=profile.get("special_bit", "Heart"),
            )
            for profile in profiles
            if profile["board"] in binding.available and visible(binding.native[profile["board"]])
        ]
        if self._virtual is not None and visible(self._virtual.native):
            result.append(
                dict(
                    id=self._virtual.identity,
                    name=self._virtual.name,
                    special_bit=self._virtual.special_bit,
                )
            )
        if len(result) > 256:
            raise ScheduleError("target_unavailable")
        return result

    async def project(self, access, entries, quiet, *, payload=False, timing_edits=False):
        def read():
            access.check()
            from .connected_board_savers import saver_display

            role_state = access.authority.store.read()
            profiles = role_state.get("customizations", {})
            rows = []
            for entry in entries:
                row = project(access, entry, quiet, payload=payload, profiles=profiles)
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

    async def manual(self, access, request, quiet, admission):
        from .attribution_store import PUBLICATION_ACTOR

        change = request["change"]
        state = await self.connected._call(self.store.snapshot)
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
        token = PUBLICATION_ACTOR.set(
            ASSISTANT_ACTOR if access.actor.controller else access.actor.client
        )
        try:
            await self.library.scheduler.manual(
                json.dumps(change), admission=admission, connected_access=access
            )
        finally:
            PUBLICATION_ACTOR.reset(token)
        return await self.connected._call(self.store.snapshot)

    async def retime(self, access, request, quiet, timezone, current, commit):
        if request["policy_revision"] != access.revision or not (
            access.actor.controller or access.principal.role == "Admin"
        ):
            raise ScheduleError("connected_unauthorized")
        target = request["target_id"]
        native = self.native(target)
        if self.library.scheduler.resolve(native) is None:
            raise ScheduleError("target_unavailable")

        def authorize(state):
            current()
            if self.native(target) != native:
                raise ScheduleError("target_unavailable")
            row = next((entry for entry in state["entries"] if entry["id"] == request["id"]), None)
            if row is None or not _can_retime(access, row):
                raise ScheduleError("connected_unauthorized")
            if row["reason"] in {"rotation_empty", "rotation_minimum", "rotation_source"}:
                raise ScheduleError(row["reason"])
            state["quiet"] = quiet

        def decorate(entry):
            owner = entry["ownership"]
            captured = signature(entry)
            previous = owner.get("approval")
            if previous is not None and previous["definition"] == captured:
                return
            due = instant(entry["local"], timezone)
            approval = None
            if due is not None and is_quiet(quiet, due, timezone):
                if not request["confirmed"]:
                    raise ScheduleError("connected_confirmation_required")
                approval = dict(definition=captured, by=access.actor.digest.hex())
            entry["ownership"] = {**owner, "approval": approval}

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
        if not deleting and op != "resume":
            fields = definition(change["definition"])
            from .domain.publication_content import decode
            from .domain.rotations import BoardRotation

            rotation = decode(fields["message"])
            if (type(rotation) is BoardRotation) != request.get("rotation", False):
                raise ScheduleError("invalid_schedule_request")
            if type(rotation) is BoardRotation:
                if not private:
                    raise ScheduleError("connected_unauthorized")
                await self.library.connected_rotations.validate_sources(access, rotation)
            native = self.native(fields["target_id"])
            if self.library.scheduler.resolve(
                native
            ) is None or not self.library.scheduler.target_visible(native):
                raise ScheduleError("target_unavailable")

        def authorize(state):
            nonlocal row, source_generation
            current()
            if request.get("rotation", False) and not deleting:
                source_generation = self.library.connected_rotations.validate_sources_on_worker(
                    access, rotation
                )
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
                return
            if self.native(change["definition"]["target_id"]) != native:
                raise ScheduleError("target_unavailable")
            state["quiet"] = quiet

        def decorate(entry):
            if op == "resume":
                due = instant(entry["local"], timezone)
                if not approved(entry):
                    if due is not None and is_quiet(quiet, due, timezone):
                        raise ScheduleError("quiet_hours")
                    entry["ownership"]["approval"] = None
                return
            if op == "create":
                from .connected_board_savers import capture, capture_rotation

                def savers(catalog):
                    if request.get("rotation", False):
                        return {"rotation_savers": capture_rotation(catalog, access, rotation)}
                    if "source_id" in request:
                        saver = capture(catalog, access, request["source_id"], rotation)
                        if saver is not None:
                            return {"board_saver": saver}
                    return {}

                entry.update(self.connected.repository._transaction(savers, access=access))
            if request.get("rotation", False) and "source_generation" not in entry:
                entry["source_generation"] = source_generation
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
            previous = owner.get("approval")
            # Privacy-only edits preserve the already approved execution definition.
            same = previous is not None and previous["definition"] == signature(entry)
            due = instant(entry["local"], timezone)
            if due is not None and is_quiet(quiet, due, timezone) and not same:
                if (
                    evaluate(
                        access.principal, "ApproveQuietHoursOverride", Resource("SharedSettings")
                    )
                    != "ConfirmationRequired"
                ):
                    raise ScheduleError("quiet_hours")
                if not confirmed:
                    raise ScheduleError("connected_confirmation_required")
                previous = dict(definition=signature(entry), by=access.actor.digest.hex())
            elif not same:
                previous = None
            owner["approval"] = previous
            entry["ownership"] = owner

        command = {
            **change,
            "actor": access.actor.digest.hex(),
            "private": private,
            "confirmed": confirmed,
        }
        if "source_id" in request:
            command["source_id"] = request["source_id"]
        return await self.connected._call(
            partial(
                store.mutate,
                command,
                self.library.scheduler.clock(),
                timezone,
                authorize=authorize,
                decorate=decorate,
                before_commit=commit,
                **(
                    {
                        "is_visible": lambda target: self.library.scheduler.target_visible(
                            self.native(target)
                        )
                    }
                    if op == "resume"
                    else {}
                ),
            )
        )

    async def execution(self, entry, *, access=None):
        """Capture approved creator authority before a claim; revoked work stays held."""
        try:
            value, quiet, timezone = await self.policy(lambda: None)
            policy_epoch = self.settings.host.execution_epoch
            binding = self.bindings()
            native = self.native(entry["target_id"])

            def capture():
                roles = self.connected.authority.store.read()
                ownership = entry["ownership"]
                client = ownership["authorized_by"]
                if access is not None:
                    access.check()
                    actor = access.actor
                elif client is None:
                    actor = ServerActor(None, "ha_scheduler", "ha_scheduler", True)
                else:
                    row = roles["computers"].get(client)
                    if row is None or canonical(roles, row["group"]) != canonical(
                        roles, ownership["group"]
                    ):
                        raise ScheduleError("connected_unauthorized")
                    actor = ServerActor(client, row["user"], row["token"])
                captured_access = self.connected.authority.capture(actor)
                if access is not None or not actor.controller or ownership["group"] is None:
                    require(captured_access, "EditSchedule", entry)
                state = self.store.snapshot()
                if state.get("connected", {}).get("collection") != value.context[2]:
                    raise ScheduleError("connected_library_changed")
                hold = self.store.path.parent / RESTORE_HOLD
                if hold.exists() or hold.is_symlink():
                    raise ScheduleError("schedules_restore_review_required")
                return captured_access, state["connected"]["executor"]

            captured_access, executor = await self.connected._call(capture)
            context = ExecutionContext(
                self,
                captured_access,
                quiet,
                timezone,
                policy_epoch,
                self.connected.authority.store.execution_epoch,
                binding,
                native,
                executor,
                self._virtual
                if self._virtual is not None and self._virtual.native == native
                else None,
            )
            context.check_target()
            return context
        except Exception:
            # Holds never become publication permission or automatic local failover.
            if access is not None:
                raise ScheduleError("target_unavailable") from None
            return None
