"""Normal role-bound board metadata over the existing settings/private participants."""

import asyncio
import hashlib
import json
from functools import partial
from uuid import uuid4

from .board_provisioning_host import BoardProvisioningHost
from .board_provisioning_store import BoardProvisioningStore
from .connected_settings_policy import SettingsFence
from .domain.board_provisioning import BoardProvisioning
from .domain.connected_access import Resource, evaluate
from .domain.library import LibraryError
from .domain.shared_settings import SharedSettings, SharedSettingsError
from .gateway_board_provisioning import BoardProvisioningGateway
from .gateway_commit_fence import CommitFence
from .gateway_shared_settings import SharedSettingsGateway
from .shared_settings_host import SharedSettingsHost
from .shared_settings_store import SharedSettingsStore


class ConnectedBoardSettings:
    """Trusted composition supplies native metadata/context; requests never assign bindings."""

    def __init__(
        self,
        library,
        directory,
        capture,
        context,
        zones,
        apply=None,
        rooms=None,
        native_revision=None,
    ):
        self.library, self.directory = library, directory
        self.capture, self.context, self.zones = capture, context, frozenset(zones)
        self.gate = asyncio.Lock()
        self.activation_gate = asyncio.Lock()
        self.apply = apply
        self.rooms = rooms
        self.native_revision = native_revision

    def review(self, context):
        return hashlib.sha256(
            json.dumps([context, self.capture()], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    async def load_existing(self):
        """Trusted native policy reads reuse the collection admitted at normal startup."""
        async with self.gate:

            def admission():
                if (
                    self.library._stop_task is not None
                    or self.library.service.state != "ready"
                    or self.library.service.backup_paused
                    or self.library.board_configuration.backup_held
                ):
                    raise LibraryError("shared_settings_unavailable")

            admission()

            def absent():
                for path in (
                    self.directory / "shared-settings",
                    self.directory / "board-provisioning",
                ):
                    try:
                        path.lstat()
                    except FileNotFoundError:
                        continue
                    return False
                return True

            if await self.library.connected_library._call(absent):
                admission()
                return None
            collection = self.library.service._startup_collection
            if collection is None:
                raise LibraryError("shared_settings_unavailable")
            context = (*self.context(), collection)
            return await self.open(context, admission)

    def current(self, admission, context, native=None):
        admission()
        self.check_context(context, native)

    def check_context(self, context, native=None):
        """Validate native participants after the caller's separate session admission."""
        if self.library._stop_task is not None or self.context() != context[:2]:
            raise LibraryError("shared_settings_unavailable")
        if native is not None and self.capture() != native:
            raise LibraryError("shared_board_registry_changed")

    async def open(self, context, admission):
        library = self.library
        if library.shared_settings is not None:
            await library.ensure_connected_execution(admission)
            return library.shared_settings
        store = SharedSettingsStore(self.directory / "shared-settings", context)
        private = BoardProvisioningStore(self.directory / "board-provisioning", context)

        def inspect():
            if not store.directory.exists() and not private.directory.exists():
                return None
            shared, provisioned = store.read(), private.read()
            if shared.document()["version"] != 2:
                raise SharedSettingsError("shared_settings_unavailable")
            if not {row["board"] for row in shared.document()["boards"]} <= set(
                provisioned.bindings
            ):
                raise SharedSettingsError("shared_settings_unavailable")
            return shared

        if await library.connected_library._call(inspect) is None:
            return None
        self.current(admission, context)
        native = frozenset(row["native"] for row in self.capture())
        private_host = BoardProvisioningHost(private, library._executor)
        try:
            await private_host.load_bindings(native, admission)
            self.current(admission, context)
            settings = SharedSettingsGateway(
                SharedSettingsHost(store, library._executor),
                private_host.current_bindings,
                self.zones,
            )
            library.board_provisioning = BoardProvisioningGateway(private_host)
            library.shared_settings = settings
            await library.ensure_connected_execution(admission)
            return settings
        except BaseException:
            await private_host.stop()
            raise

    async def initialize(
        self,
        access,
        context,
        admission,
        fence,
        review,
        register_check,
        *,
        automatic=False,
        quiet=None,
    ):
        if not access.actor.controller and not automatic:
            raise LibraryError("connected_unauthorized")
        native = self.capture()
        if self.review(context) != review:
            raise LibraryError("shared_board_registry_changed")
        register_check(lambda: self.check_native(native))
        boards, bindings = [], BoardProvisioning.empty(context)
        available_native = frozenset(row["native"] for row in native)
        for row in native:
            board = str(uuid4())
            boards.append(
                dict(board=board, **{key: value for key, value in row.items() if key != "native"})
            )
            bindings = bindings.bind(board, row["native"], available_native)
        zone = next(iter(sorted(self.zones)))
        shared = SharedSettings(
            json.dumps(
                dict(
                    version=2,
                    coordinator=context[0],
                    history=context[1],
                    collection=context[2],
                    revision="1",
                    boards=sorted(boards, key=lambda row: row["board"]),
                    preferred=None,
                    quiet_hours=quiet
                    or dict(
                        enabled=False,
                        time_zone=zone,
                        days=[
                            dict(day=day, enabled=False, start_minute=1380, end_minute=360)
                            for day in range(7)
                        ],
                    ),
                )
            ).encode()
        )
        store = SharedSettingsStore(self.directory / "shared-settings", context)
        private = BoardProvisioningStore(self.directory / "board-provisioning", context)
        before = CommitFence(lambda: self.current(admission, context, native))

        def create():
            access.check()
            if store.directory.exists() or private.directory.exists():
                raise SharedSettingsError("shared_settings_unavailable")
            private.initialize(SettingsFence(access, before), initial=bindings)
            store.initialize(
                shared,
                frozenset(bindings.bindings),
                self.zones,
                before_commit=SettingsFence(access, fence).claim,
            )

        try:
            await self.library.connected_library._call(create)
        finally:
            before.retire()
        return await self.open(context, admission)

    def check_native(self, native):
        if self.capture() != native:
            raise LibraryError("shared_board_registry_changed")

    async def request(
        self,
        access,
        request,
        admission,
        fence,
        register_check=lambda _check: None,
    ):
        async with self.gate:
            policy = await self.library.connected_library._call(
                partial(self.library.connected_library.repository.query, access, {"op": "policy"})
            )
            context = (*self.context(), policy["collection"])
            if policy["collection"] != request["collection"]:
                raise LibraryError("connected_library_changed")
            self.current(admission, context)
            if request["op"] == "board_settings_rooms":
                from .room_catalog import room_catalog

                if (
                    evaluate(access.principal, "ManageDevices", Resource("SharedSettings"))
                    != "Allowed"
                ):
                    raise LibraryError("connected_unauthorized")
                reader = self.rooms
                if reader is None:
                    raise LibraryError("shared_settings_unavailable")
                result = room_catalog(reader(), context[2])
                await self.library.connected_library._call(access.check)
                self.current(admission, context)
                if (
                    self.rooms is not reader
                    or room_catalog(reader(), context[2])["revision"] != result["revision"]
                ):
                    raise LibraryError("shared_board_registry_changed")
                return result
            participant = await self.open(context, admission)
            op = request["op"]
            if participant is None:
                if op == "board_settings_original":
                    return None
                if op not in {"board_settings", "board_settings_initialize"}:
                    raise LibraryError("shared_settings_unavailable")
                if op != "board_settings_initialize":
                    return dict(
                        collection=context[2],
                        state="uninitialized",
                        snapshot=None,
                        available=[],
                        can_initialize=access.actor.controller,
                        can_apply=False,
                        review=self.review(context),
                    )
                if request["confirmed"] is not True:
                    raise LibraryError("connected_confirmation_required")
                participant = await self.initialize(
                    access, context, admission, fence, request["review"], register_check
                )
            elif op == "board_settings_initialize":
                raise LibraryError("shared_settings_already_initialized")
            shared = await participant.host.read(admission)
            if shared.context != context or shared.document()["version"] != 2:
                raise LibraryError("shared_settings_unavailable")
            await self.library.board_provisioning.host.load_bindings(
                frozenset(row["native"] for row in self.capture()), admission
            )
            if op in {"board_settings_candidates", "board_settings_register"}:
                from .connected_board_registration import ConnectedBoardRegistration

                registered = await ConnectedBoardRegistration(self).request(
                    access, request, participant, shared, admission, fence, register_check
                )
                if op == "board_settings_candidates":
                    return registered
                shared = registered
            if op == "board_settings_apply":
                if (
                    not access.actor.controller
                    or request["confirmed"] is not True
                    or self.apply is None
                ):
                    raise LibraryError("connected_unauthorized")
                if shared.revision != request["revision"]:
                    raise LibraryError("stale_shared_settings")
                target = participant.bindings().native.get(request["board"])
                if target not in {row["native"] for row in self.capture()}:
                    raise LibraryError("shared_board_unavailable")
                result = await self.apply(target, admission)
                return dict(
                    collection=context[2], revision=str(shared.revision), application=result
                )
            if op == "board_settings_native":
                return self.native_profile(access, request, participant, shared, request["board"])
            if op in {"board_settings_update", "board_settings_original"}:
                shared = await self.change(
                    access,
                    request,
                    participant,
                    shared,
                    admission,
                    fence,
                    register_check,
                    sync=access.actor.controller or "entry_id" in request,
                )
                if shared is None:
                    return None
            self.current(admission, context)
            await self.library.connected_library._call(access.check)
            native = frozenset(row["native"] for row in self.capture())
            bindings = participant.bindings()
            profiles = {row["board"] for row in shared.document()["boards"]}
            return dict(
                collection=context[2],
                state="ready",
                snapshot=shared.document(),
                available=sorted(
                    board
                    for board, target in bindings.native.items()
                    if target in native and board in profiles
                ),
                can_initialize=False,
                can_apply=access.actor.controller and self.apply is not None,
                review=None,
            )

    def native_profile(self, access, request, participant, shared, board):
        """Only the native controller mirrors a completed edit. Paired edits are independent."""
        if (
            not access.actor.controller
            or evaluate(access.principal, "ManageDevices", Resource("SharedSettings")) != "Allowed"
        ):
            raise LibraryError("connected_unauthorized")
        target = participant.bindings().native.get(board)
        if (
            self.library.shared_settings is not participant
            or self.native_revision is None
            or request.get("native_revision") != self.native_revision()
            or not target
            or target != request.get("entry_id")
            or request["revision"] != shared.revision
        ):
            raise LibraryError("shared_board_registry_changed")
        rows = [row for row in self.capture() if row["native"] == target]
        old = next((row for row in shared.document()["boards"] if row["board"] == board), None)
        if (
            len(rows) != 1
            or old is None
            or rows[0]["board_id"] != old["board_id"]
            or rows[0]["device_type"] != old["device_type"]
        ):
            raise LibraryError("shared_board_registry_changed")
        return dict(
            board=board, **{key: value for key, value in rows[0].items() if key != "native"}
        )

    async def change(
        self, access, request, participant, shared, admission, fence, register_check, *, sync=False
    ):
        actor = "boards_" + access.actor.digest.hex()
        original = await participant.host.lookup(request["operation"], actor, admission)
        if request["op"] == "board_settings_original":
            return original
        if evaluate(access.principal, "ManageDevices", Resource("SharedSettings")) != "Allowed":
            raise LibraryError("connected_unauthorized")
        if request["confirmed"] is not True:
            raise LibraryError("connected_confirmation_required")
        if original is not None:
            if (
                original.revision != request["revision"] + 1
                or next(
                    (
                        row
                        for row in original.document()["boards"]
                        if row["board"] == request["profile"]["board"]
                    ),
                    None,
                )
                != request["profile"]
            ):
                raise LibraryError("shared_settings_operation_mismatch")
            return original
        if shared.revision != request["revision"]:
            raise LibraryError("stale_shared_settings")
        value, profile = shared.document(), request["profile"]
        old = next((row for row in value["boards"] if row["board"] == profile["board"]), None)
        if old is None or old["board_id"] != profile["board_id"]:
            raise LibraryError("shared_board_changed")
        target = participant.bindings().native.get(profile["board"])
        if target not in {row["native"] for row in self.capture()}:
            raise LibraryError("shared_board_unavailable")

        def current_target():
            if sync:
                if (
                    self.native_profile(access, request, participant, shared, profile["board"])
                    != profile
                ):
                    raise LibraryError("shared_board_registry_changed")
                return
            if self.library.shared_settings is not participant or target not in {
                row["native"] for row in self.capture()
            }:
                raise LibraryError("shared_board_unavailable")

        current_target()
        register_check(current_target)
        value["boards"] = [
            profile if row["board"] == profile["board"] else row for row in value["boards"]
        ]
        value["revision"] = str(shared.revision + 1)
        proposed = SharedSettings(json.dumps(value).encode())

        def check():
            admission()

        return await participant.host.update(
            request["operation"],
            actor,
            shared,
            proposed,
            frozenset(participant.bindings().available),
            participant.zones | {shared.document()["quiet_hours"]["time_zone"]},
            SettingsFence(access, fence),
            check,
        )
