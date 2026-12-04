"""One-use connected publication permits; never a timer, retry or native-code owner."""

import asyncio
import hashlib
import json
import time
from datetime import UTC, datetime
from functools import partial
from uuid import uuid4

from .attribution_store import PUBLICATION_ACTOR
from .domain.connected_access import Resource, evaluate
from .domain.connected_scheduling import quiet_from_shared
from .domain.library import LibraryError, _identity
from .domain.message import LogicalMessage, MessageFormatError
from .domain.scheduling import is_quiet
from .errors import InvalidTransition
from .publication_author import ASSISTANT_ACTOR, computer_actor
from .transition_options import validate_transition


def arguments(value):
    """Validate before capturing authority or touching the provider."""
    op = value["op"]
    required = {"version", "op", "collection", "operation"}
    if op == "publish_prepare":
        required |= {"target", "message", "options"}
        if "source_id" in value:
            required.add("source_id")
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
            result["message"] = LogicalMessage.from_json(json.dumps(value["message"]))
            options = value["options"]
            if type(options) is not dict or set(options) - {
                "strategy",
                "step_interval_ms",
                "step_size",
            }:
                raise ValueError()
            validate_transition(**options)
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
    """Bounded memory originals; missing originals never authorize another send."""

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
        from .execution_targets import publication_visibility_stamp, publication_visible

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
            or library.board_provisioning is not row["private"]
            or row["private"].host.current_bindings() is not row["binding"]
            or library.board_configuration.pending is not None
            or library.board_configuration.backup_held
            or self.resolve is None
            or self.resolve(row["native"]) is not row["coordinator"]
            or row["coordinator"].closed
            or not publication_visible(library, row["native"])
            or publication_visibility_stamp(library, row["native"]) != row["visibility_stamp"]
            or is_quiet(row["quiet"], self.clock(), row["receipt"]["zone"])
            != row["receipt"]["quiet_blocked"]
        ):
            raise LibraryError("publication_changed")

    def check_target(self, row, admission):
        self.check(row, admission)
        row["target_binding"].check(self.connected.library, self.resolve)

    async def request(self, access, request, admission):
        if request["op"] == "publish_prepare":
            return await self.prepare(access, request, admission)
        row = self.permits.get(request["permit"])
        if row is None:
            return None
        if (
            row["actor"] != access.actor.digest
            or row["receipt"]["operation"] != request["operation"]
            or row["receipt"]["collection"] != request["collection"]
        ):
            raise LibraryError("connected_unauthorized")
        receipt = row["receipt"]
        if request["op"] == "publish_original":
            return dict(receipt)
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

        token = PUBLICATION_ACTOR.set(row["publisher"])
        from .publication_scope import PUBLICATION_SCOPE, PublicationScope

        scope = PUBLICATION_SCOPE.set(
            PublicationScope(
                row["access"],
                preflight=lambda: self.check_target(row, admission),
                saver=row.get("saver"),
            )
        )
        try:
            self.check_target(row, admission)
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
            PUBLICATION_SCOPE.reset(scope)
            PUBLICATION_ACTOR.reset(token)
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
        if value.context[2] != request["collection"] or private is None or self.resolve is None:
            raise LibraryError("publication_target_unavailable")
        policy = await self.connected._call(
            partial(self.connected.repository.query, access, {"op": "policy"})
        )
        if policy["collection"] != request["collection"]:
            raise LibraryError("connected_policy_changed")
        binding = private.host.current_bindings()
        target = request["target"]
        document = value.document()
        from .execution_targets import capture, publication_visibility_stamp, publication_visible

        target_binding = capture(library, document, binding, target, self.resolve)
        native, coordinator = target_binding.native, target_binding.coordinator
        if not publication_visible(library, native):
            raise LibraryError("publication_target_unavailable")
        visibility_stamp = publication_visibility_stamp(library, native)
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
        for row in self.permits.values():
            if (
                row["actor"] == access.actor.digest
                and row["receipt"]["operation"] == request["operation"]
            ):
                if (
                    row["receipt"]["fingerprint"] != fingerprint
                    or row["receipt"]["collection"] != request["collection"]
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
        saver = None
        if "source_id" in request:
            from .connected_board_savers import capture

            saver = await self.connected._call(
                partial(
                    self.connected.repository._transaction,
                    lambda catalog: capture(
                        catalog, access, request["source_id"], request["message"]
                    ),
                    access=access,
                )
            )
        row = dict(
            target_binding=target_binding,
            receipt=receipt,
            saver=saver,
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
            expires=self.timer() + 30,
        )
        self.check_target(row, admission)
        self.permits[receipt["permit"]] = row
        return dict(receipt)
