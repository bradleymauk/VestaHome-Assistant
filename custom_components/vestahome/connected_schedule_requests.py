"""Connected Schedule admission and response ownership for both product adapters."""

import json
from dataclasses import dataclass
from functools import partial
from hashlib import sha256

from .connected_library_authority import ServerActor
from .domain.connected_scheduling import quiet_from_shared
from .domain.library import LibraryError
from .domain.scheduling import ScheduleError
from .gateway_approvals import ApprovalError


@dataclass(frozen=True, slots=True, repr=False)
class SchedulePolicyReview:
    library: object
    connected: object
    settings: object
    epoch: int
    value: object
    quiet: dict
    timezone: str

    def is_current(self):
        host = self.settings.host
        return (
            self.library.connected_library is self.connected
            and self.library.shared_settings is self.settings
            and self.library._stop_task is None
            and not host.closed
            and not host.paused
            and host.execution_epoch == self.epoch
        )

    def demand_current(self):
        if not self.is_current():
            raise ScheduleError("connected_policy_changed")


async def capture_schedule_policy(library, connected, settings, admission, collection=None):
    admission()
    epoch = settings.host.execution_epoch
    value = await settings.host.read(admission)
    hours = value.document()["quiet_hours"]
    reviewed = SchedulePolicyReview(
        library, connected, settings, epoch, value, quiet_from_shared(hours), hours["time_zone"]
    )
    reviewed.demand_current()
    if collection is not None and value.context[2] != collection:
        raise ScheduleError("connected_policy_changed")
    return reviewed


def require_schedule_collection(connected, access, collection):
    policy = connected.repository.query(access, {"op": "policy"})
    if policy["collection"] != collection:
        raise ScheduleError("connected_library_changed")


def _snapshot_response(request, response):
    """Compare only the metadata already projected for this approved caller."""
    if request["op"] != "schedules" or "snapshot_tag" not in request:
        return response
    canonical = json.dumps(response, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    tag = sha256(canonical.encode("ascii")).hexdigest()
    if request["snapshot_tag"] == tag:
        return dict(collection=response["collection"], snapshot_tag=tag, unchanged=True)
    return dict(response, snapshot_tag=tag)


class ConnectedScheduleRequests:
    """Own the connected protocol for both the browser and paired clients."""

    def __init__(self, connected):
        self.connected = connected
        self.library = connected.library

    async def request(self, access, request, admission, fence, register_check):
        if request.get("product") == "Note":
            result = await self._request_virtual_note(
                access, request, admission, fence, register_check
            )
        else:
            scheduler = self.library.connected_schedules
            if scheduler is None:
                raise LibraryError("schedules_unavailable")
            result = await scheduler.request(access, request, admission, fence, register_check)
        return _snapshot_response(request, result)

    async def _request_virtual_note(self, access, request, admission, fence, register_check):
        from .connected_board_savers import capture_from_library
        from .domain.message import NoteMessage
        from .note_schedule_request import (
            connected_note_snapshot,
            execute_note_schedule,
            virtual_note_schedule_command,
        )

        owner = getattr(self.library, "note_playground", None)
        scheduler = self.library.scheduler
        if owner is None or scheduler is None or scheduler.closed:
            raise LibraryError("schedules_unavailable")
        collection = request["collection"]
        await self.connected._call(
            partial(require_schedule_collection, self.connected, access, collection)
        )
        change = request["op"] in ("schedule_change", "schedule_retime")
        original_read = request["op"] == "schedule_original"
        if original_read:
            review, quiet, timezone = None, None, scheduler.timezone()
        else:
            review = await self._read_note_schedule_policy(collection, admission)
            quiet, timezone = review.quiet, review.timezone

        saver = None
        source_read = None
        if (source := request.get("source_id")) is not None:
            frame = NoteMessage.from_data(request["change"]["definition"]["message"])
            source_read = partial(
                capture_from_library, self.connected.repository, access, source, frame
            )
            saver = await self.connected._call(source_read, read=True)

        def check():
            if (
                getattr(self.library, "note_playground", None) is not owner
                or self.library.scheduler is not scheduler
                or scheduler.closed
            ):
                raise LibraryError("connected_policy_changed")
            if review is not None:
                review.demand_current()
            if change and self.library.service.backup_paused:
                raise LibraryError("library_busy")

        def commit():
            access.check()
            if source_read is not None and source_read() != saver:
                raise LibraryError("publication_changed")
            try:
                fence.claim()
            except ApprovalError:
                raise LibraryError("connected_unauthorized") from None
            access.check()

        register_check(check)
        result = await execute_note_schedule(
            owner,
            virtual_note_schedule_command(request, policy_revision=access.revision),
            timezone,
            admission,
            actor_id=f"paired-schedule:{collection}:{access.actor.digest.hex()}",
            before_commit=commit if change else None,
            access=access,
            private=request.get("private"),
            confirmed=request.get("confirmed", False),
            quiet=quiet,
            board_saver=saver,
        )
        await self.connected._call(access.check)
        admission()
        response = connected_note_snapshot(result, request["op"])
        if original_read:
            return (
                None
                if response is None
                else response
                | {
                    "collection": collection,
                    "policy_revision": str(access.revision),
                }
            )
        return response | {
            "collection": collection,
            "time_zone": timezone,
            "policy_revision": str(access.revision),
        }

    async def _read_note_schedule_policy(self, collection, admission):
        settings = self.library.shared_settings
        if settings is None:
            loader = getattr(self.library, "connected_board_settings", None)
            if loader is not None:
                await loader.load_existing()
            settings = self.library.shared_settings
        if settings is None:
            raise ScheduleError("quiet_hours_unavailable")
        return await capture_schedule_policy(
            self.library, self.connected, settings, admission, collection
        )

    async def review_virtual_note_execution(self, rows):
        """Reuse connected enrollment and group ownership before delivering an occurrence."""
        from .domain.note_scheduling import permissions

        roles = self.connected.authority.store
        policy = await self._read_note_schedule_policy(None, lambda: None)

        def review():
            epoch = roles.execution_epoch
            computers = roles.read()["computers"]
            denied = set()
            for row in rows:
                client = row["ownership"]["authorized_by"]
                record = computers.get(client)
                if record is None:
                    denied.add(row["id"])
                    continue
                try:
                    access = self.connected.authority.capture(
                        ServerActor(client, record["user"], record["token"])
                    )
                except LibraryError:
                    denied.add(row["id"])
                    continue
                if not permissions(row, access)["can_edit"] or row["zone"] != policy.timezone:
                    denied.add(row["id"])
            return epoch, denied

        epoch, denied = await self.connected._call(review)

        def check():
            if epoch != roles.execution_epoch or not policy.is_current():
                raise ScheduleError("connected_policy_changed")

        check()
        return denied, check, policy.quiet
