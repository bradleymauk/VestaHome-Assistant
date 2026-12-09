"""One-use connected publication permits; never a timer, retry or native-code owner."""

import asyncio
import hashlib
import json
import time
from contextlib import nullcontext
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
from .publication_author import ASSISTANT_ACTOR, computer_actor
from .publication_originals import PublicationOriginals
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
                if type(result["message"]) is not NoteMessage or options:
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
        self, connected, resolve=None, *, clock=lambda: datetime.now(UTC), timer=time.monotonic
    ):
        self.connected, self.resolve = connected, resolve
        self.clock, self.timer = clock, timer
        self.permits = {}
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
        from .execution_targets import NoteRotationTarget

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
        if isinstance(row.get("target_binding"), NoteRotationTarget):
            row["target_binding"].check(library, self.resolve)
        else:
            self._check_native(row, library)

    def _check_native(self, row, library):
        from .execution_targets import publication_visibility_stamp, publication_visible

        if (
            library.board_provisioning is not row["private"]
            or row["private"].host.current_bindings() is not row["binding"]
            or library.board_configuration.pending is not None
            or library.board_configuration.backup_held
            or self.resolve is None
            or self.resolve(row["native"]) is not row["coordinator"]
            or row["coordinator"].closed
            or not publication_visible(library, row["native"])
            or publication_visibility_stamp(library, row["native"]) != row["visibility_stamp"]
        ):
            raise LibraryError("publication_changed")

    def check_target(self, row, admission):
        self.check(row, admission)
        row["target_binding"].check(self.connected.library, self.resolve)

    async def request(self, access, request, admission, fence=None, register_check=None):
        if request.get("product") == "Note":
            if fence is None or register_check is None:
                raise LibraryError("connected_unauthorized")
            return await self._virtual(access, request, admission, fence, register_check)
        if request["op"] == "publish_prepare":
            return await self.prepare(access, request, admission)
        row = self.permits.get(request["permit"])
        if row is not None and (
            row["actor"] != access.actor.digest
            or row["receipt"]["operation"] != request["operation"]
            or row["receipt"]["collection"] != request["collection"]
        ):
            raise LibraryError("connected_unauthorized")
        if row is None or request["op"] == "publish_original":
            result = (
                await self._read_original(access, request) if row is None else dict(row["receipt"])
            )
            # A discarded role can still own a stored original. Delivery requires live authority.
            await self.connected._call(access.check, read=True)
            admission()
            return result
        receipt = row["receipt"]
        if "note_revision" in row:
            raise LibraryError("invalid_publication")
        if receipt["state"] != "prepared":
            return dict(receipt)
        if self.timer() >= row["expires"]:
            receipt["state"] = "expired"
            return dict(receipt)
        authorized = False
        try:
            self.check_target(row, admission)
            await self.connected._call(access.check)
            authorized = True
            self.check_target(row, admission)
            if receipt["state"] != "prepared":
                return dict(receipt)
            if receipt["quiet_blocked"] and not request["confirmed"]:
                raise LibraryError("publication_confirmation_required")
        except LibraryError as error:
            if receipt["state"] == "prepared":
                receipt["state"] = "blocked"
                if authorized:
                    from .publication_events import refused

                    refused(row["coordinator"], error)
            return dict(receipt)
        # No await between consuming the permit and retaining its only publisher.
        # A cancelled/lost request can read the original but cannot dispatch again.
        receipt["state"] = "publishing"
        task = asyncio.create_task(self.publish(row, admission), name="vestahome-connected-publish")
        row["task"] = task
        await asyncio.shield(task)
        return dict(receipt)

    @property
    def originals(self):
        return PublicationOriginals(self.connected.authority.store.path.parent)

    async def _find_durable(self, access, request):
        def read():
            access.check()
            original = self.originals.read(request["operation"])
            if original is None:
                return None
            if (
                original["actor"] != access.actor.digest.hex()
                or original["receipt"]["collection"] != request["collection"]
            ):
                raise LibraryError("connected_unauthorized")
            return original["receipt"]

        return await self.connected._call(read, read=True)

    async def _read_original(self, access, request):
        receipt = await self._find_durable(access, request)
        if receipt is not None and receipt["permit"] != request["permit"]:
            raise LibraryError("connected_unauthorized")
        return receipt

    async def _virtual(self, access, request, admission, fence, register_check):
        owner = getattr(self.connected.library, "note_playground", None)
        if owner is None:
            raise LibraryError("publication_target_unavailable")

        prepared = None

        def check_owner():
            if getattr(self.connected.library, "note_playground", None) is not owner:
                raise LibraryError("publication_target_unavailable")
            if (
                request["op"] in {"publish_execute", "board_settings_update"}
                and self.connected.library.service.backup_paused
            ):
                raise LibraryError("library_busy")
            if prepared is not None:
                self.check_target(prepared, lambda: None)

        if request["op"] == "publish_execute":
            prepared = self._reviewed_note_permit(access, request)
        register_check(check_owner)

        async def check():
            admission()
            policy = await self.connected._call(
                partial(self.connected.repository.query, access, {"op": "policy"})
            )
            admission()
            if policy["collection"] != request["collection"]:
                raise LibraryError("connected_library_changed")

        def before_commit():
            access.check()
            try:
                fence.claim()
            except ApprovalError:
                raise LibraryError("connected_unauthorized") from None
            access.check()

        try:
            check_owner()
            result = await owner.publication(
                request,
                access.actor.digest.hex(),
                check,
                publisher=access.actor.user
                if access.actor.controller
                else computer_actor(access.actor.client),
                saver=prepared["saver"] if prepared is not None else None,
                before_commit=before_commit,
            )
            if (
                request["op"] == "board_settings_original"
                and result["receipt"] is None
                and evaluate(access.principal, "ManageDevices", Resource("SharedSettings"))
                != "Allowed"
            ):
                raise LibraryError("connected_unauthorized")
            return result
        except LibraryError:
            raise
        except OSError, ValueError:
            raise LibraryError("publication_target_unavailable") from None
        finally:
            if prepared is not None:
                self.permits.pop(request["permit"], None)

    def _reviewed_note_permit(self, access, request):
        prepared = self.permits.get(request.get("permit"))
        if (
            prepared is None
            or prepared.get("note_revision") != request["revision"]
            or prepared["receipt"]["state"] != "prepared"
            or prepared["receipt"]["target"] != VIRTUAL_NOTE_PLAYBACK_TARGET_ID
            or prepared["receipt"]["operation"] != request["operation"]
            or prepared["receipt"]["collection"] != request["collection"]
            or prepared["actor"] != access.actor.digest
            or prepared["message"] != request["frame"]
        ):
            raise LibraryError("publication_changed")
        if prepared["receipt"]["quiet_blocked"] and not request["confirmed"]:
            raise LibraryError("publication_confirmation_required")
        prepared["receipt"]["state"] = "publishing"
        return prepared

    async def _source_saver(self, access, identity, message):
        from .connected_board_savers import capture

        repository = self.connected.repository

        def read():
            if type(message) is NoteMessage and not hasattr(repository, "note_scope"):
                raise LibraryError("unsupported_connected_library")
            scope = repository.note_scope() if type(message) is NoteMessage else nullcontext()
            with scope:
                return repository._transaction(
                    lambda catalog: capture(
                        catalog, access, identity, message, require_public=access.actor.controller
                    ),
                    access=access,
                )

        return await self.connected._call(read, read=True)

    async def publish(self, row, admission):
        from .publication_events import operation

        with operation(row["coordinator"]):
            await self._publish(row, admission)

    async def _publish(self, row, admission):
        entered = False

        def current():
            nonlocal entered
            self.check_target(row, admission)
            entered = True

        if row.get("required_source") is not None:
            access = row["access"]
            await self._source_saver(access, row["required_source"], row["message"])
            self.check_target(row, admission)

        from .publication_scope import PublicationScope, publication_scope

        scope = PublicationScope(
            row["access"],
            preflight=lambda: self.check_target(row, admission),
            saver=row.get("saver"),
        )
        try:
            if row["durable"]:

                def reserve():
                    row["access"].check()
                    return self.originals.retain(
                        row["actor"].hex(), dict(row["receipt"], state="uncertain"), first=True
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
            if row.get("reserved") and row["receipt"]["state"] in {"published", "blocked"}:
                try:
                    await self.connected._call(
                        partial(
                            self.originals.retain,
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

    async def prepare(self, access, request, admission):
        library = self.connected.library
        await self.connected._call(access.check)
        if (
            evaluate(access.principal, "Publish", Resource("LibraryItem", access.principal.group))
            != "Allowed"
        ):
            raise LibraryError("connected_unauthorized")
        if library.shared_settings is None:
            loader = getattr(library, "connected_board_settings", None)
            if loader is None or await loader.load_existing() is None:
                raise LibraryError("shared_settings_unavailable")
        settings, private = library.shared_settings, library.board_provisioning
        settings_epoch = settings.host.execution_epoch
        value = await settings.host.read(admission)
        durable = "rotation_product" not in request and "note_revision" not in request
        product = request.get(
            "rotation_product", "Note" if type(request["message"]) is NoteMessage else "Flagship"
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
            capture_note_rotation,
            publication_visibility_stamp,
            publication_visible,
        )

        target_binding = (
            await capture_note_rotation(library, target)
            if virtual_note
            else capture(library, document, binding, target, self.resolve, product=product)
        )
        native, coordinator = target_binding.native, target_binding.coordinator
        if not virtual_note and not publication_visible(library, native):
            raise LibraryError("publication_target_unavailable")
        visibility_stamp = None if virtual_note else publication_visibility_stamp(library, native)
        quiet = quiet_from_shared(document["quiet_hours"])
        zone = document["quiet_hours"]["time_zone"]
        blocked = is_quiet(quiet, self.clock(), zone)
        if (
            blocked
            and evaluate(access.principal, "ApproveQuietHoursOverride", Resource("SharedSettings"))
            != "ConfirmationRequired"
        ):
            raise LibraryError("quiet_hours_active")
        fingerprint = hashlib.sha256(
            json.dumps(
                [
                    target,
                    json.loads(request["message"].to_json()),
                    request["options"],
                    request.get("source_id"),
                ],
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        if durable and (original := await self._find_durable(access, request)) is not None:
            if original["fingerprint"] != fingerprint:
                raise LibraryError("invalid_publication")
            return original
        for row in self.permits.values():
            if (
                row["actor"] == access.actor.digest
                and row["receipt"]["operation"] == request["operation"]
            ):
                if (
                    row["receipt"]["fingerprint"] != fingerprint
                    or row["receipt"]["collection"] != request["collection"]
                    or row.get("note_revision") != request.get("note_revision")
                ):
                    raise LibraryError("invalid_publication")
                return dict(row["receipt"])
        # Only terminal, known outcomes may leave the bounded cache. An old
        # permit remains unusable after eviction; unknown outcomes stay retained.
        for permit, previous in list(self.permits.items()):
            if previous["receipt"]["state"] == "prepared" and self.timer() >= previous["expires"]:
                previous["receipt"]["state"] = "expired"
            if len(self.permits) >= 128 and previous["receipt"]["state"] in {
                "published",
                "expired",
                "blocked",
            }:
                del self.permits[permit]
        if len(self.permits) >= 128:
            raise LibraryError("publication_capacity")
        receipt = dict(
            collection=request["collection"],
            operation=request["operation"],
            permit=str(uuid4()),
            target=target,
            name=target_binding.name,
            zone=zone,
            quiet_blocked=blocked,
            fingerprint=fingerprint,
            state="prepared",
        )
        source = request.get("source_id")
        saver = (
            await self._source_saver(access, source, request["message"])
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
            publisher=ASSISTANT_ACTOR
            if access.actor.controller
            else computer_actor(access.actor.client),
            settings=settings,
            settings_epoch=settings_epoch,
            role_epoch=self.connected.authority.store.execution_epoch,
            private=private,
            binding=binding,
            native=native,
            visibility_stamp=visibility_stamp,
            coordinator=coordinator,
            quiet=quiet,
            message=request["message"],
            options=request["options"],
            durable=durable,
            expires=self.timer() + 30,
        )
        if "note_revision" in request:
            row["note_revision"] = request["note_revision"]
        self.check_target(row, admission)
        self.permits[receipt["permit"]] = row
        return dict(receipt)
