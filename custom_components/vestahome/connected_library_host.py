"""Explicit owned-Library composition on the normal retained Library worker."""

import json
from functools import partial

from .connected_library_authority import ConnectedAuthority, ServerActor
from .connected_library_repository import is_connected_repository
from .connected_library_wire import (
    BoardSettingsRequest,
    HistoryRequest,
    ManagementRequest,
    MergeRequest,
    NativeBoardEditRequest,
    NoteRequest,
    PhysicalImportRequest,
    PublicationRequest,
    QuietRequest,
    ScheduleRequest,
    TargetRequest,
    dispatch,
)
from .connected_management_host import ConnectedManagement
from .connected_settings_policy import RoleFence
from .domain.library import LibraryError
from .domain.shared_settings import SharedSettings, SharedSettingsError
from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence
from .library_installation import InstallationRepository
from .library_read_timing import scheduled_read
from .library_receipts import REQUEST_BYTES
from .rotation_publication import RotationPublicationRequest


def read_only_request(payload):
    """Scheduling hint only; the worker still strictly parses and authorizes it."""
    try:
        request = json.loads(payload)
    except ValueError, TypeError:
        return False
    return (
        type(request) is dict
        and type(request.get("op")) is str
        and request["op"]
        in {
            "binding",
            "policy",
            "note_pair_current",
            "note_pair_original",
            "note_history_list",
            "note_history_get",
            "categories",
            "board_category_counts",
            "items",
            "get",
            "get_boards",
            "library_metadata",
            "library_peer_delta",
            "metadata_capabilities",
            "metadata_get",
            "metadata_items",
            "metadata_tags",
            "get_category",
            "get_original_variant",
            "deleted_originals",
            "find_name",
            "rotation_categories",
            "rotation_items",
            "rotation_metadata",
            "rotation_metadata_batch",
            "rotation_get",
            "rotation_get_batch",
            "rotation_blank_source",
        }
    )


def attach(service, store, before_commit):
    repository = service._repository
    if type(repository) is InstallationRepository:
        repository = repository.repository
    if not is_connected_repository(repository):
        raise LibraryError("unsupported_connected_library")
    if (
        store.path.parent != repository.database._path.parent
        or store.path.name != "roles.json"
        or not store.path.is_file()
    ):
        raise LibraryError("connected_unauthorized")
    store.read()
    from .connected_category_permissions import activate

    activate(store, before_commit)
    return repository, ConnectedAuthority(store)


class ConnectedLibraryHost:
    def __init__(self, library, repository, authority):
        self.library, self.repository, self.authority = library, repository, authority
        self.backup_snapshot = None
        self.backup_participants = ()
        self.merge_recovery_reports = {}
        self.management = ConnectedManagement(self)
        from .connected_publication import ConnectedPublication

        self.publications = ConnectedPublication(self)
        library.service.history_author = self.history_author

    def history_author(self, actor):
        """History calls this on its retained worker; names grant no authority."""
        from .publication_author import resolve

        self._current()
        return resolve(actor, self.authority.store.read())

    async def _call(self, call, *, read=False, ready=None):
        """All connected phases borrow the one shared service scheduler."""
        return await self.library.service._scheduled(call, read=read, ready=ready)

    async def async_startup_read(self, call):
        """Startup uses the same service scheduling as normal connected work."""
        return await self._call(call)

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
        fence = CommitFence(lambda: self._current())

        def arm():
            value = self.authority.store.read()
            self.authority.store.change(
                value["revision"], lambda row: row.update(restore_pending=True), fence.claim
            )
            return value["restore_pending"]

        try:
            previous = await service._backup_call(arm)
            self.backup_snapshot = (previous,)
        finally:
            fence.retire()

    async def end_backup(self):
        if self.backup_snapshot is None:
            return
        previous = self.backup_snapshot[0]
        service = self.library.service
        fence = CommitFence(lambda: self._current())

        def disarm():
            value = self.authority.store.read()
            self.authority.store.change(
                value["revision"], lambda row: row.update(restore_pending=previous), fence.claim
            )

        try:
            await service._backup_call(disarm)
            self.backup_snapshot = None
            service.backup_paused = False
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

        def admitted():
            # HA principal callbacks stay on the loop, before SQL dispatch.
            try:
                current()
            except Exception:
                raise LibraryError("connected_unauthorized") from None

        try:
            result = await scheduled_read(
                self._call,
                partial(
                    dispatch,
                    self.repository,
                    self.authority,
                    actor,
                    payload,
                    fence,
                    service.attribution_store,
                ),
                payload,
                read=read_only_request(payload),
                ready=admitted,
            )
            if type(result) is str and json.loads(payload)["op"] == "policy":
                document = json.loads(result)
                if json.loads(payload).get("note_library") == 1 and callable(
                    getattr(self.repository, "query_product", None)
                ):
                    document["result"]["note_library_version"] = 1
                if library.connected_rotations is not None:
                    document["result"]["rotation_execution"] = 1
                if getattr(getattr(library, "refresh_changes", None), "enabled", False):
                    document["result"]["observation_version"] = 1
                if getattr(library, "physical_board_import", None) is not None:
                    document["result"]["physical_import_version"] = 1
                if getattr(library, "native_board_edit", None) is not None:
                    document["result"]["native_board_edit_version"] = 1
                result = json.dumps(document, separators=(",", ":"))
            if type(result) is PhysicalImportRequest:
                importer = getattr(library, "physical_board_import", None)
                if importer is None:
                    raise LibraryError("physical_import_unavailable")
                result = json.dumps(
                    dict(
                        version=2,
                        result=await importer.request(
                            result.access, result.request, current, fence, checks.append
                        ),
                    ),
                    separators=(",", ":"),
                )
            elif type(result) is NativeBoardEditRequest:
                editor = getattr(library, "native_board_edit", None)
                if editor is None:
                    raise LibraryError("native_board_edit_unavailable")
                result = json.dumps(
                    dict(
                        version=2,
                        result=await editor.request(
                            result.access, result.request, current, fence, checks.append
                        ),
                    ),
                    separators=(",", ":"),
                )
            elif type(result) is MergeRequest:
                from .owned_merge_host import request as merge_request

                result = await merge_request(self, result, current, fence)
            elif type(result) is HistoryRequest:
                from .connected_history import read

                provider = getattr(library, "assistant_playground", None)
                virtual = provider() if provider is not None else None
                result = await self._call(
                    partial(read, self, result, fence, virtual), ready=admitted
                )
                if (
                    getattr(library, "assistant_playground", None) is not provider
                    or provider is not None
                    and provider() != virtual
                ):
                    raise LibraryError("publication_target_unavailable")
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
            elif type(result) is NoteRequest:
                result = json.dumps(
                    dict(version=2, result=await self._note(result, current, fence)),
                    separators=(",", ":"),
                )
            elif type(result) is TargetRequest:
                from .connected_target_current import read as read_current
                from .connected_targets import read as read_targets

                if result.request["op"] == "targets_activate":
                    from .connected_target_activation import activate

                    await activate(
                        self, result.access, result.request, current, fence, checks.append
                    )
                read_target = (
                    read_current
                    if result.request["op"] in {"target_current", "target_observed"}
                    else read_targets
                )
                result = json.dumps(
                    dict(
                        version=2,
                        result=await read_target(self, result.access, result.request, current),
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
                            result.access, result.request, current, fence, checks.append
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

    async def _note(self, note, admission, fence):
        owner = getattr(self.library, "note_playground", None)
        if owner is None:
            raise LibraryError("publication_target_unavailable")

        async def check():
            admission()
            policy = await self._call(partial(self.repository.query, note.access, {"op": "policy"}))
            admission()
            if policy["collection"] != note.request["collection"]:
                raise LibraryError("connected_library_changed")
            if note.request["op"] == "note_pair_publish" and self.library.service.backup_paused:
                raise LibraryError("library_busy")

        def before_commit():
            note.access.check()
            try:
                fence.claim()
            except ApprovalError:
                raise LibraryError("connected_unauthorized") from None
            note.access.check()

        try:
            if note.request["op"].startswith("note_history_"):
                from .connected_history import read_note

                await check()
                result = await self._call(partial(read_note, self, note))
                await check()
                return result
            from .publication_author import computer_actor

            return await owner.paired(
                note.request,
                note.access.actor.digest.hex(),
                check,
                publisher=computer_actor(note.access.actor.client),
                before_commit=before_commit,
            )
        except LibraryError:
            raise
        except OSError, ValueError:
            raise LibraryError("publication_target_unavailable") from None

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
