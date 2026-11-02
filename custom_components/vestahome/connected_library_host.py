"""Explicit owned-Library composition on the normal retained Library worker."""

import asyncio
import json
from functools import partial

from .connected_library_authority import ConnectedAuthority, ServerActor
from .connected_library_repository import ConnectedLibraryRepository
from .connected_library_wire import (
    BoardSettingsRequest,
    HistoryRequest,
    ManagementRequest,
    MergeRequest,
    PublicationRequest,
    QuietRequest,
    ScheduleRequest,
    dispatch,
)
from .connected_management_host import ConnectedManagement
from .connected_settings_policy import RoleFence
from .domain.library import LibraryError
from .domain.shared_settings import SharedSettings, SharedSettingsError
from .gateway_commit_fence import CommitFence
from .library_installation import InstallationRepository
from .library_receipts import REQUEST_BYTES
from .rotation_publication import RotationPublicationRequest


def attach(service, store):
    repository = service._repository
    if type(repository) is InstallationRepository:
        repository = repository.repository
    if type(repository) is not ConnectedLibraryRepository:
        raise LibraryError("unsupported_connected_library")
    if (
        store.path.parent != repository.database._path.parent
        or store.path.name != "roles.json"
        or not store.path.is_file()
    ):
        raise LibraryError("connected_unauthorized")
    store.read()
    return repository, ConnectedAuthority(store)


class ConnectedLibraryHost:
    def __init__(self, library, repository, authority):
        self.library, self.repository, self.authority = library, repository, authority
        self.backup_snapshot = None
        self.backup_participants = ()
        self.management = ConnectedManagement(self)
        self._worker_gate = asyncio.Lock()
        from .connected_publication import ConnectedPublication

        self.publications = ConnectedPublication(self)
        library.service.history_author = self.history_author

    def history_author(self, actor):
        """History calls this on its retained worker; names grant no authority."""
        from .publication_author import resolve

        self._current()
        return resolve(actor, self.authority.store.read())

    async def _call(self, call):
        """Serialize connected read/change phases without holding a worker while waiting."""
        async with self._worker_gate:
            return await self.library.service._call(call)

    async def pause_without_computers(self):
        """The new host may precede legacy computer management during rollout."""
        self.library.board_configuration.begin_backup()
        await self.library.service.async_pause_for_backup()
        self.backup_participants = tuple(
            (key, getattr(self.library, key)) for key in ("shared_settings", "board_provisioning")
        )
        for _key, participant in self.backup_participants:
            if participant is not None:
                await participant.host.pause_for_backup()

    async def resume_without_computers(self):
        if self.backup_snapshot is None:
            return
        for key, participant in self.backup_participants:
            if getattr(self.library, key) is not participant:
                raise LibraryError("connected_policy_changed")
            if participant is not None:
                participant.host.resume_after_backup()
        await self.end_backup()
        self.library.board_configuration.end_backup()
        self.backup_participants = ()

    async def begin_backup(self):
        """Arm only this role participant; copied stores stay unavailable after restore."""
        if self.backup_snapshot is not None:
            raise LibraryError("connected_unauthorized")
        service = self.library.service
        service._retire_gateway_fences()
        if service._worker is not None:
            await service._wait(service._worker)
        fence = CommitFence(lambda: self._current())

        def arm():
            value = self.authority.store.read()
            self.authority.store.change(
                value["revision"], lambda row: row.update(restore_pending=True), fence.claim
            )
            return value["restore_pending"]

        try:
            previous = await service._call(arm)
            self.backup_snapshot = (previous,)
        finally:
            fence.retire()

    async def end_backup(self):
        if self.backup_snapshot is None:
            return
        previous = self.backup_snapshot[0]
        service = self.library.service
        service.backup_paused = False
        fence = CommitFence(lambda: self._current())

        def disarm():
            value = self.authority.store.read()
            self.authority.store.change(
                value["revision"], lambda row: row.update(restore_pending=previous), fence.claim
            )

        try:
            await service._call(disarm)
            self.backup_snapshot = None
        finally:
            fence.retire()

    def _current(self):
        if self.library.connected_library is not self or self.library._stop_task is not None:
            raise LibraryError("connected_unauthorized")

    async def request(self, actor, payload, admission):
        """Trusted adapter supplies the exact authenticated principal and live check."""
        library = self.library
        service = library.service
        if type(actor) is not ServerActor or not callable(admission):
            raise LibraryError("connected_unauthorized")
        if type(payload) is not str or not 1 <= len(payload) <= REQUEST_BYTES:
            raise LibraryError("invalid_library_request")
        checks = []

        def current():
            admission()
            for check in checks:
                check()
            if library.connected_library is not self or library._stop_task is not None:
                raise LibraryError("connected_unauthorized")

        current()
        fence = CommitFence(current)
        service._gateway_fences.add(fence)
        try:
            result = await self._call(
                partial(
                    dispatch,
                    self.repository,
                    self.authority,
                    actor,
                    payload,
                    fence,
                    service.attribution_store,
                )
            )
            if (
                type(result) is str
                and library.connected_rotations is not None
                and json.loads(payload)["op"] == "policy"
            ):
                document = json.loads(result)
                document["result"]["rotation_execution"] = 1
                result = json.dumps(document, separators=(",", ":"))
            if type(result) is MergeRequest:
                from .owned_merge_host import request as merge_request

                result = await merge_request(self, result, current, fence)
            elif type(result) is HistoryRequest:
                from .connected_history import read

                result = await self._call(partial(read, self, result, current))
            elif type(result) is BoardSettingsRequest:
                settings = getattr(library, "connected_board_settings", None)
                if settings is None:
                    raise LibraryError("shared_settings_unavailable")
                result = json.dumps(
                    dict(
                        version=2,
                        result=await settings.request(
                            result.access,
                            result.request,
                            current,
                            fence,
                            checks.append,
                        ),
                    ),
                    separators=(",", ":"),
                )
            elif type(result) is RotationPublicationRequest:
                rotations = library.connected_rotations
                if rotations is None:
                    raise LibraryError("rotation_execution_unavailable")
                result = json.dumps(
                    dict(
                        version=2,
                        result=await rotations.publications.request(
                            result.access, result.request, current, fence
                        ),
                    ),
                    separators=(",", ":"),
                )
            elif type(result) is PublicationRequest:
                result = json.dumps(
                    dict(
                        version=2,
                        result=await self.publications.request(
                            result.access, result.request, current
                        ),
                    ),
                    separators=(",", ":"),
                )
            elif type(result) is QuietRequest:
                result = await self._quiet(result, current, fence)
            elif type(result) is ScheduleRequest:
                scheduler = library.connected_schedules
                if scheduler is None:
                    raise LibraryError("schedules_unavailable")
                result = json.dumps(
                    dict(
                        version=2,
                        result=await scheduler.request(
                            result.access, result.request, current, fence
                        ),
                    ),
                    separators=(",", ":"),
                )
            elif type(result) is ManagementRequest:
                result = await self.management.request(
                    result.access, result.request, current, fence
                )
            current()
            return result
        finally:
            fence.retire()
            service._gateway_fences.discard(fence)

    async def _quiet(self, quiet, admission, fence):
        service = self.library.service
        policy = await service._call(partial(self.repository.query, quiet.access, {"op": "policy"}))
        participant = self.library.shared_settings
        if participant is None:
            loader = getattr(self.library, "connected_board_settings", None)
            if loader is not None:

                def loading():
                    admission()
                    if service.backup_paused or self.library.board_configuration.backup_held:
                        raise LibraryError("quiet_hours_unavailable")

                async with loader.gate:
                    loading()
                    participant = await loader.open(
                        (*loader.context(), policy["collection"]), loading
                    )
        if participant is None:
            raise LibraryError("quiet_hours_unavailable")
        current = await participant.host.read(admission)
        if (
            current.context[2] != policy["collection"]
            or self.library.shared_settings is not participant
        ):
            raise LibraryError("connected_policy_changed")
        request = quiet.request
        op = request["op"]
        if op == "quiet_hours_update" and request["collection"] != policy["collection"]:
            raise LibraryError("connected_library_changed")
        if op == "quiet_hours":
            result = dict(
                collection=policy["collection"],
                revision=str(current.revision),
                quiet_hours=current.document()["quiet_hours"],
            )
        else:
            actor = "quiet_" + quiet.access.actor.digest.hex()
            original = await participant.host.lookup(request["operation"], actor, admission)
            if original is not None:
                if op == "quiet_hours_update" and (
                    original.revision != request["revision"] + 1
                    or original.document()["quiet_hours"] != request["quiet_hours"]
                ):
                    raise SharedSettingsError("shared_settings_operation_mismatch")
                result = dict(
                    collection=policy["collection"],
                    operation=request["operation"],
                    revision=str(original.revision),
                    quiet_hours=original.document()["quiet_hours"],
                )
            elif op == "quiet_hours_original":
                result = None
            else:
                if current.revision != request["revision"]:
                    raise SharedSettingsError("stale_shared_settings")
                value = current.document()
                boards = frozenset(
                    row["board"] for row in value.get("boards", value.get("appearances", []))
                )
                value.update(revision=str(current.revision + 1), quiet_hours=request["quiet_hours"])
                proposed = SharedSettings(json.dumps(value).encode())
                committed = await participant.host.update(
                    request["operation"],
                    actor,
                    current,
                    proposed,
                    boards,
                    participant.zones,
                    RoleFence(quiet.access, fence),
                    admission,
                )
                result = dict(
                    collection=policy["collection"],
                    operation=request["operation"],
                    revision=str(committed.revision),
                    quiet_hours=committed.document()["quiet_hours"],
                )
        await service._call(quiet.access.check)
        if self.library.shared_settings is not participant:
            raise LibraryError("connected_policy_changed")
        return json.dumps(dict(version=2, result=result), separators=(",", ":"))
