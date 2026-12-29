"""One-use connected publication permits; never a timer, retry or native-code owner."""

import asyncio
import json
import time
from datetime import UTC, datetime
from functools import partial
from uuid import uuid4

from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.connected_access import Resource, evaluate
from .domain.connected_scheduling import quiet_from_shared
from .domain.library import LibraryError, _identity
from .domain.message import LogicalMessage, MessageFormatError, NoteMessage
from .domain.publication_content import decode
from .domain.scheduling import is_quiet
from .errors import InvalidTransition
from .gateway_approvals import ApprovalError
from .library_database import LibraryStorageError
from .library_wire import counter
from .publication_author import content_actor
from .publication_originals import command_fingerprint
from .transition_options import validate_note_transition, validate_transition


def arguments(value):
    """Validate before capturing authority or touching the provider."""
    op = value["op"]
    required = {"version", "op", "collection", "operation"}
    if op == "publish_prepare":
        required |= {"target", "message", "options"}
        if "source_id" in value:
            required.add("source_id")
        if "note_revision" in value:
            required.add("note_revision")
    else:
        required |= {"permit"}
        if op == "publish_execute":
            required |= {"confirmed"}
    if set(value) != required:
        raise LibraryError("invalid_publication")
    result = {key: _identity(value[key]) for key in ("collection", "operation")}
    if op == "publish_prepare":
        result["target"] = _identity(value["target"])
        if "source_id" in value:
            result["source_id"] = _identity(value["source_id"])
        try:
            frame = value["message"]
            if type(frame) is dict and frame.get("kind") == "board":
                result["message"] = decode(frame)
                if "source_id" in result and type(result["message"]) is not NoteMessage:
                    raise ValueError()
            else:
                result["message"] = LogicalMessage.from_json(json.dumps(frame))
            options = value["options"]
            if type(options) is not dict or set(options) - {
                "strategy",
                "step_interval_ms",
                "step_size",
            }:
                raise ValueError()
            validator = (
                validate_note_transition
                if type(result["message"]) is NoteMessage
                else validate_transition
            )
            validator(**options)
            if result["target"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
                if type(result["message"]) is not NoteMessage:
                    raise ValueError()
                result["note_revision"] = counter(value.get("note_revision"))
            elif "note_revision" in value:
                raise ValueError()
        except MessageFormatError, InvalidTransition, ValueError, TypeError:
            raise LibraryError("invalid_publication") from None
        result["options"] = dict(options)
    else:
        result["permit"] = _identity(value["permit"])
        if op == "publish_execute":
            if type(value["confirmed"]) is not bool:
                raise LibraryError("invalid_publication")
            result["confirmed"] = value["confirmed"]
    return dict(op=op, **result)


class ConnectedPublication:
    """Short-lived permits with durable single-board outcomes."""

    def __init__(
        self,
        connected,
        resolve=None,
        *,
        clock=lambda: datetime.now(UTC),
        timer=time.monotonic,
    ):
        self.connected, self.resolve = connected, resolve
        self.clock, self.timer = clock, timer
        self.permits = {}
        self._reservation_gate = asyncio.Lock()
        self.closed = False

    def begin_close(self):
        self.closed = True
        return frozenset(row["task"] for row in self.permits.values() if "task" in row)

    async def close(self):
        tasks = self.begin_close()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def check(self, row, admission):
        admission()
        library = self.connected.library
        from .execution_targets import VirtualNoteExecutionTarget

        if (
            self.closed
            or library.connected_library is not self.connected
            or self.timer() >= row["expires"]
            or library._stop_task is not None
            or library.service.backup_paused
            or library.shared_settings is not row["settings"]
            or row["settings"].host.closed
            or row["settings"].host.paused
            or row["settings"].host.execution_epoch != row["settings_epoch"]
            or self.connected.authority.store.execution_epoch != row["role_epoch"]
            or is_quiet(row["quiet"], self.clock(), row["receipt"]["zone"])
            != row["receipt"]["quiet_blocked"]
        ):
            raise LibraryError("publication_changed")
        target = row["target_binding"]
        if isinstance(target, VirtualNoteExecutionTarget):
            target.check(library, self.resolve)
        else:
            self._check_native(row, library)

    def check_target(self, row, admission):
        from .execution_targets import VirtualNoteExecutionTarget

        self.check(row, admission)
        target = row["target_binding"]
        if not isinstance(target, VirtualNoteExecutionTarget):
            target.check(self.connected.library, self.resolve)
        if (
            "virtual_revision" in row
            and row["coordinator"].current_revision != row["virtual_revision"]
        ):
            raise LibraryError("publication_changed")

    def _check_native(self, row, library):
        from .execution_targets import native_target_is_current

        if not native_target_is_current(
            library,
            self.resolve,
            provisioning=row["private"],
            binding=row["binding"],
            native=row["native"],
            coordinator=row["coordinator"],
            visibility_stamp=row["visibility_stamp"],
        ):
            raise LibraryError("publication_changed")

    async def claim_execution(self, row, access, admission, confirmed):
        """Claim the same reviewed operation exactly once before either adapter writes."""
        self.check_target(row, admission)
        await self.connected._call(access.check)
        receipt = row["receipt"]
        try:
            self.check_target(row, admission)
            if receipt["state"] != "prepared":
                return False
            if receipt["quiet_blocked"] and not confirmed:
                raise LibraryError("publication_confirmation_required")
        except LibraryError as error:
            if receipt["state"] == "prepared" and row["coordinator"] is not None:
                from .publication_events import refused

                refused(row["coordinator"], error)
            raise
        receipt["state"] = "publishing"
        return True

    @staticmethod
    async def run_execution(row, commit):
        """Retain one admitted writer until settlement, even if its reply is lost."""
        task = asyncio.create_task(commit, name="vestahome-connected-publish")
        row["task"] = task
        try:
            # Waiting on the task does not transfer caller cancellation to the writer.
            await asyncio.wait((task,))
        except asyncio.CancelledError:
            task.add_done_callback(ConnectedPublication._observe_settlement)
            raise
        return task.result()

    @staticmethod
    def _observe_settlement(task):
        if not task.cancelled():
            task.exception()

    def _operation_permit(self, access, request):
        row = self.permits.get(request["permit"])
        if row is not None and (
            row["actor"] != access.actor.digest
            or row["receipt"]["operation"] != request["operation"]
            or row["receipt"]["collection"] != request["collection"]
        ):
            raise LibraryError("connected_unauthorized")
        if row is not None:
            self.expire_prepared(row)
        return row

    def expire_prepared(self, row, rotation_receipt=None):
        """Expire an unused permit and its optional Rotation review together."""
        if row["receipt"]["state"] == "prepared" and self.timer() >= row["expires"]:
            row["receipt"]["state"] = "expired"
        if rotation_receipt is not None and row["receipt"]["state"] == "expired":
            rotation_receipt["state"] = "expired"

    async def request(self, access, request, admission, fence=None, register_check=None):
        if request["op"] == "publish_prepare":
            return await self.prepare(access, request, admission)
        row = self._operation_permit(access, request)
        if row is None or request["op"] == "publish_original":
            result = (
                await self.read_original(access, request)
                if row is None or (row["durable"] and row["receipt"]["state"] == "uncertain")
                else dict(row["receipt"])
            )
            # A discarded role can still own a stored original. Delivery requires live authority.
            await self.connected._call(access.check, read=True)
            admission()
            return result
        receipt = row["receipt"]
        if receipt["state"] != "prepared":
            return dict(receipt)
        try:
            if "note_revision" in row:
                if fence is None or register_check is None:
                    raise LibraryError("connected_unauthorized")
            if not await self.claim_execution(row, access, admission, request["confirmed"]):
                return dict(receipt)
        except LibraryError:
            if receipt["state"] == "prepared":
                receipt["state"] = "blocked"
            return dict(receipt)
        if "note_revision" in row:
            register_check(lambda: self.check_target(row, lambda: None))
        # No await between consuming the permit and retaining its only publisher.
        # A cancelled/lost request can read the original but cannot dispatch again.
        await self.run_execution(row, self.publish(row, admission, fence=fence))
        return dict(receipt)

    @property
    def history(self):
        return self.connected.library.service._history_owner()

    async def _find_durable(self, access, request):
        def read():
            access.check()
            original = self.history.read_publication_original(request["operation"])
            access.check()
            if original is None:
                return None
            if (
                original["actor"] != access.actor.digest.hex()
                or original["receipt"]["collection"] != request["collection"]
            ):
                raise LibraryError("connected_unauthorized")
            return original["receipt"]

        return await self.connected._call(read, read=True)

    async def read_original(self, access, request):
        receipt = await self._find_durable(access, request)
        if receipt is not None and receipt["permit"] != request["permit"]:
            raise LibraryError("connected_unauthorized")
        return receipt

    async def has_recovery_binding(self, access, request):
        """Prove a live or durable permit without starting or settling a publication."""
        row = self._operation_permit(access, request)
        receipt = row["receipt"] if row is not None else await self.read_original(access, request)
        if receipt is not None and receipt["target"] != request["target"]:
            raise LibraryError("connected_unauthorized")
        return receipt is not None

    async def capture_source_saver(self, access, identity, message):
        from .connected_board_savers import capture_from_library

        return await self.connected._call(
            partial(
                capture_from_library,
                self.connected.repository,
                access,
                identity,
                message,
            ),
            read=True,
        )

    async def publish(self, row, admission, *, fence=None):
        from .publication_events import operation

        with operation(row["coordinator"]):
            await self._publish(row, admission, fence=fence)

    async def _publish(self, row, admission, *, fence=None):
        entered = False

        def current():
            nonlocal entered
            self.check_target(row, admission)
            entered = True

        from .publication_scope import PublicationScope, publication_scope

        original = None
        if row["durable"] and (
            "note_revision" in row
            or getattr(row["coordinator"], "virtual", False)
            or getattr(row["coordinator"], "retains_publication_original", False)
        ):
            original = (
                row["actor"].hex(),
                dict(row["receipt"], state="published"),
            )
        scope = PublicationScope(
            row["access"],
            preflight=lambda: self.check_target(row, admission),
            saver=row.get("saver"),
            original=original,
        )
        try:
            if row.get("required_source") is not None:
                access = row["access"]
                await self.capture_source_saver(access, row["required_source"], row["message"])
                self.check_target(row, admission)
            if row["durable"]:

                def reserve():
                    row["access"].check()
                    return self.history.retain_publication_original(
                        row["actor"].hex(),
                        dict(row["receipt"], state="uncertain"),
                        first=True,
                        before_commit=row["access"].check,
                    )

                old = await self.connected._call(reserve)
                if old is not None:
                    if (
                        old["actor"] != row["actor"].hex()
                        or old["receipt"]["permit"] != row["receipt"]["permit"]
                    ):
                        raise LibraryError("invalid_publication")
                    row["receipt"]["state"] = old["receipt"]["state"]
                    return
                row["reserved"] = True
            self.check_target(row, admission)
            with publication_scope(row["publisher"], scope):
                if "note_revision" in row:
                    await self._publish_reviewed_note(row, scope, fence, current)
                else:
                    await row["coordinator"].async_publish(
                        row["message"], admission=current, **row["options"]
                    )
            row["receipt"]["state"] = "published"
        except BaseException as error:
            from .publication_events import current as event_current

            if (attempt := event_current(row["coordinator"])) is not None:
                attempt.failure(error)
            # Once provider admission was entered, delivery may have occurred.
            row["receipt"]["state"] = "uncertain" if entered else "blocked"
        finally:
            state = row["receipt"]["state"]
            if row.get("reserved") and (
                state == "blocked" or state == "published" and original is None
            ):
                try:
                    await self.connected._call(
                        partial(
                            self.history.retain_publication_original,
                            row["actor"].hex(),
                            dict(row["receipt"]),
                            first=False,
                        )
                    )
                except LibraryError, LibraryStorageError, OSError:
                    if entered:
                        row["receipt"]["state"] = "uncertain"
            row.pop("message", None)
            row.pop("options", None)

    async def _publish_reviewed_note(self, row, scope, fence, current):
        from .activity import CONTEXT, publication_source

        def before_commit():
            scope.access.check()
            try:
                fence.claim()
            except ApprovalError:
                raise LibraryError("connected_unauthorized") from None
            scope.access.check()

        async def check():
            scope.preflight()

        receipt = row["receipt"]
        rotations = self.connected.library.connected_rotations
        send = partial(
            row["coordinator"].publication,
            dict(
                op="publish_execute",
                collection=receipt["collection"],
                operation=receipt["operation"],
                revision=row["note_revision"],
                frame=row["message"],
            ),
            row["actor"].hex(),
            check,
            publisher=row["publisher"],
            saver=scope.saver,
            permit_original=scope.original,
            admission=current,
            before_commit=before_commit,
            activity_source=publication_source() or "manual",
            activity_context=CONTEXT.get(),
            rotation_options=row["options"],
        )
        if rotations is None:
            # Note-only installations may have no connected Rotation host.
            from .rotation_run_records import RotationReplacement

            await send(replacement=RotationReplacement(VIRTUAL_NOTE_PLAYBACK_TARGET_ID, None))
        else:
            await rotations.publish_reviewed(
                VIRTUAL_NOTE_PLAYBACK_TARGET_ID, send, scope, check, virtual=True
            )

    async def prepare(self, access, request, admission):
        library = self.connected.library
        await self.connected._call(access.check)
        if (
            evaluate(
                access.principal,
                "Publish",
                Resource("LibraryItem", access.principal.group),
            )
            != "Allowed"
        ):
            raise LibraryError("connected_unauthorized")
        if library.shared_settings is None:
            loader = getattr(library, "connected_board_settings", None)
            if loader is None or await loader.load_existing() is None:
                raise LibraryError("shared_settings_unavailable")
        settings, private = library.shared_settings, library.board_provisioning
        settings_epoch = settings.host.execution_epoch
        role_epoch = self.connected.authority.store.execution_epoch
        value = await settings.host.read(admission)
        durable = "rotation_product" not in request
        product = request.get(
            "rotation_product",
            "Note" if type(request["message"]) is NoteMessage else "Flagship",
        )
        virtual_note = product == "Note" and request["target"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        if value.context[2] != request["collection"] or (
            not virtual_note and (private is None or self.resolve is None)
        ):
            raise LibraryError("publication_target_unavailable")
        policy = await self.connected._call(
            partial(self.connected.repository.query, access, {"op": "policy"})
        )
        if policy["collection"] != request["collection"]:
            raise LibraryError("connected_policy_changed")
        binding = None if virtual_note else private.host.current_bindings()
        target = request["target"]
        document = value.document()
        from .execution_targets import (
            capture,
            capture_virtual_note_target,
            publication_visibility_stamp,
            publication_visible,
        )

        target_binding = (
            await capture_virtual_note_target(library, target)
            if virtual_note
            else capture(library, document, binding, target, self.resolve, product=product)
        )
        native, coordinator = target_binding.native, target_binding.coordinator
        from .playground_presentation import AssistantPlaygroundTarget

        virtual_revision = (
            coordinator.current_revision
            if durable
            and not virtual_note
            and isinstance(target_binding.descriptor, AssistantPlaygroundTarget)
            else None
        )
        if not virtual_note and not publication_visible(library, native):
            raise LibraryError("publication_target_unavailable")
        visibility_stamp = None if virtual_note else publication_visibility_stamp(library, native)
        quiet = quiet_from_shared(document["quiet_hours"])
        zone = document["quiet_hours"]["time_zone"]
        blocked = is_quiet(quiet, self.clock(), zone)
        if (
            blocked
            and evaluate(
                access.principal,
                "ApproveQuietHoursOverride",
                Resource("SharedSettings"),
            )
            != "ConfirmationRequired"
        ):
            raise LibraryError("quiet_hours_active")
        fingerprint = command_fingerprint(
            target,
            request["message"],
            request["options"],
            source_id=request.get("source_id"),
            revision=request.get("note_revision"),
        )
        receipt = dict(
            collection=request["collection"],
            operation=request["operation"],
            target=target,
            name=target_binding.name,
            zone=zone,
            quiet_blocked=blocked,
            fingerprint=fingerprint,
            state="prepared",
        )
        source = request.get("source_id")
        saver = (
            await self.capture_source_saver(access, source, request["message"])
            if source is not None
            else None
        )
        row = dict(
            target_binding=target_binding,
            receipt=receipt,
            saver=saver,
            required_source=source if access.actor.controller else None,
            actor=access.actor.digest,
            access=access,
            publisher=content_actor(access.actor),
            settings=settings,
            settings_epoch=settings_epoch,
            role_epoch=role_epoch,
            private=private,
            binding=binding,
            native=native,
            visibility_stamp=visibility_stamp,
            coordinator=coordinator,
            quiet=quiet,
            message=request["message"],
            options=request["options"],
            durable=durable,
        )
        if "note_revision" in request:
            row["note_revision"] = request["note_revision"]
        if virtual_revision is not None:
            row["virtual_revision"] = virtual_revision
        # A competing prepare must not evict a settled permit while this one
        # awaits its durable read. Source capture and delivery stay independent.
        async with self._reservation_gate:
            original = await self._find_durable(access, request) if durable else None
            return self._reserve(row, original, admission)

    def _reserve(self, row, original, admission):
        """Compare identity, admit and reserve in one event-loop turn."""
        receipt = row["receipt"]
        if original is None:
            for previous in self.permits.values():
                if previous["receipt"]["operation"] == receipt["operation"]:
                    if previous["actor"] != row["actor"]:
                        raise LibraryError("connected_unauthorized")
                    self.expire_prepared(previous)
                    original = previous["receipt"]
                    break
        if original is not None:
            admission()
            if (
                original["collection"] != receipt["collection"]
                or original["fingerprint"] != receipt["fingerprint"]
            ):
                raise LibraryError("invalid_publication")
            return dict(original)

        row["expires"] = self.timer() + 30
        self.check_target(row, admission)
        if len(self.permits) >= 128:
            for permit, previous in self.permits.items():
                self.expire_prepared(previous)
                if (task := previous.get("task")) is not None and not task.done():
                    continue
                if previous["receipt"]["state"] in {"published", "expired", "blocked"}:
                    del self.permits[permit]
                    break
            else:
                raise LibraryError("publication_capacity")
        receipt["permit"] = str(uuid4())
        self.permits[receipt["permit"]] = row
        return dict(receipt)
