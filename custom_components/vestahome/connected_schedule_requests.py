"""Connected Schedule admission and response ownership for both product adapters."""

import json
from dataclasses import dataclass
from functools import partial
from hashlib import sha256

from .connected_library_authority import ServerActor
from .connected_role_store import canonical
from .domain.connected_scheduling import authorization_lapsed, quiet_from_shared, require
from .domain.library import LibraryError
from .domain.scheduling import ScheduleError, require_reviewed_zone


@dataclass(frozen=True, slots=True, repr=False)
class SchedulePolicyReview:
    library: object
    connected: object
    settings: object
    epoch: int
    value: object
    quiet: dict
    timezone: str
    roster: object = None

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


async def capture_schedule_policy(library, connected, settings, admission):
    admission()
    epoch = settings.host.execution_epoch
    value = await settings.host.read(admission)
    hours = value.document()["quiet_hours"]
    reviewed = SchedulePolicyReview(
        library, connected, settings, epoch, value, quiet_from_shared(hours), hours["time_zone"]
    )
    reviewed.demand_current()
    return reviewed


def capture_scheduled_actor(authority, roles, entry):
    """Require positive controller approval or the current linked computer at execution."""
    ownership = entry["ownership"]
    client = ownership["authorized_by"]
    if authorization_lapsed(entry, roles):
        raise ScheduleError("connected_unauthorized")
    if client is None:
        return authority.capture(ServerActor(None, "ha_scheduler", "ha_scheduler", True))
    computer = roles["computers"].get(client)
    if computer is None or canonical(roles, computer["group"]) != canonical(
        roles, ownership["group"]
    ):
        raise ScheduleError("connected_unauthorized")
    access = authority.capture(ServerActor(client, computer["user"], computer["token"]))
    require(access, "EditSchedule", entry)
    return access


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
        if request["op"] == "schedule_privacy_review":
            return await self._privacy_review(access, request, admission)
        scheduler = self.library.connected_schedules
        if scheduler is None:
            # A target journal can be provisioned before the executor handoff.
            # It still enters the same host and cannot initialize an executor.
            if "target_journal" not in request:
                raise LibraryError("schedules_unavailable")
            from .connected_schedule_host import ConnectedScheduleHost

            scheduler = ConnectedScheduleHost(self.library)
        result = await scheduler.request(access, request, admission, fence, register_check)
        return _snapshot_response(request, result)

    async def _privacy_review(self, access, request, admission):
        """Review exact sources without reconciling, claiming or changing a schedule."""
        from . import rotation_metadata
        from .domain.publication_content import decode
        from .domain.publication_content import product as content_product

        group = access.principal.group
        if group is None:
            raise ScheduleError("connected_unauthorized")
        # Virtual Note Board schedules can precede the ordinary executor handoff.
        repository, store = self.connected.repository, self.library.service._schedules
        collection, product = request["collection"], request["product"]
        kind, source = request["source_kind"], request["source_id"]

        def review(catalog):
            repository._collection(catalog, collection)
            if store is None:
                return []
            try:
                if kind == "board":
                    owner = next(catalog.records.active_rotation_sources([source], product))
                    if not owner.private or access.owner(owner.owner_group) != group:
                        return []
                else:
                    saved = rotation_metadata.read(catalog, access, source, product=product)
                    if (
                        saved["trashed"]
                        or not saved["private"]
                        or saved["ownership"]["owner_group"] != group
                    ):
                        return []
            except LibraryError as error:
                if error.code in {
                    "unavailable_rotation_source",
                    "unknown_rotation",
                    "connected_unauthorized",
                }:
                    return []
                raise
            state = store.read_privacy_candidates(access.owners(group), kind, source)
            if "connected" in state and state["connected"]["collection"] != collection:
                raise ScheduleError("connected_library_changed")
            # Both ledgers validate unique occurrence IDs, including across products.
            return sorted(
                row["id"]
                for key in ("entries", "note_entries")
                for row in state.get(key, ())
                if content_product(decode(row["message"])) == product
            )

        admission()
        affected = await self.connected._call(
            partial(repository._transaction, review, access=access), read=True
        )
        admission()
        if self.library.service._schedules is not store:
            raise ScheduleError("connected_policy_changed")
        return dict(
            collection=collection,
            policy_revision=str(access.revision),
            product=product,
            source_kind=kind,
            source_id=source,
            affected=affected,
        )

    async def target_policy(self, admission):
        settings = self.library.shared_settings
        if settings is None:
            loader = getattr(self.library, "connected_board_settings", None)
            if loader is not None:
                await loader.load_existing()
            settings = self.library.shared_settings
        if settings is None:
            raise ScheduleError("quiet_hours_unavailable")
        return await capture_schedule_policy(self.library, self.connected, settings, admission)

    async def review_virtual_note_execution(self, rows):
        """Reuse connected enrollment and group ownership before delivering an occurrence."""
        authority = self.connected.authority
        roles = authority.store
        policy = await self.target_policy(lambda: None)

        def review():
            epoch = roles.execution_epoch
            snapshot = roles.read()
            groups = {}
            for row in rows:
                try:
                    require_reviewed_zone(row, policy.timezone)
                    if "ownership" not in row:
                        groups[row["id"]] = None
                        continue
                    access = capture_scheduled_actor(authority, snapshot, row)
                except LibraryError, ScheduleError:
                    continue
                groups[row["id"]] = access.owner(row["ownership"]["group"])
            return epoch, groups

        epoch, groups = await self.connected._call(review)

        def check():
            if epoch != roles.execution_epoch:
                raise ScheduleError("connected_policy_changed")
            policy.demand_current()

        check()
        return groups, check, policy.quiet
