"""Explicit test-only stdio peer: real candidate dispatcher, disposable stores.

The parent owns this process. No socket, installed HA, credential or application
data path is opened. Only transport/authentication and independent human review
are synthetic; candidate parsing, authorization, receipts and SQL are production.
"""

import asyncio
import base64
import hashlib
import json
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.board_provisioning_host import BoardProvisioningHost
from custom_components.vestahome.board_provisioning_store import BoardProvisioningStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.shared_settings import SharedSettings
from custom_components.vestahome.gateway_board_provisioning import BoardProvisioningGateway
from custom_components.vestahome.gateway_client_host import _dispatch
from custom_components.vestahome.gateway_shared_settings import BoardBindings, SharedSettingsGateway
from custom_components.vestahome.library_host import DATA_KEY as LIBRARY_KEY
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests.test_gateway_client_host import ClientTransportTests
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARD, BOARDS, ZONES, Permit, profile_state

MAX_FRAME = 768 * 1024
CURRENT_REQUESTS = {"target_current", "target_observed"}


async def original_lookup_read_only(request, call):
    if request.get("op") != "publish_original":
        return await call()
    with patch.object(
        AttributionStore, "write", side_effect=AssertionError("Original lookup wrote attribution.")
    ):
        return await call()


class Peer:
    def __init__(self):
        self.fixture = ClientTransportTests()
        self.counts = {}
        self.settings_binding = None
        self.provisioning_enabled = False
        self.peer_library_write = None
        self.peer_library_fault = None

    async def start(self):
        fixture = self.fixture
        await fixture.asyncSetUp()
        self.library = LibraryHost(
            InstallationRepository(fixture.root / "library" / "library.sqlite3"),
            fixture.execute,
        )
        fixture.hass.data[LIBRARY_KEY] = self.library
        await self.library.async_start()
        if self.library.error is not None:
            raise ValueError("fixture_library_unavailable")
        self.initial_library_digest = await fixture.execute(self.library_digest)

        return {
            "python": ".".join(map(str, sys.version_info[:3])),
            "origin": fixture.identity.origin,
            "coordinator": fixture.identity.coordinator,
            "history": fixture.identity.history,
            "identityRevision": str(fixture.identity.revision),
        }

    async def open_provisioning(self, store):
        # The protocol-only peer has a preconfigured settings participant
        # and no native Settings installation owner.
        host = BoardProvisioningHost(store, self.fixture.execute)
        await host.load_bindings(frozenset({"board-a"}), lambda: None)
        self.library.shared_settings.bindings = host.current_bindings
        self.library.board_provisioning = BoardProvisioningGateway(host)

    def library_digest(self):
        path = self.library.service._repository.database._path
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").digest()

    async def command(self, value):
        operation = value["op"]
        if value == {"op": "release-color-field-setup"}:
            from tests.gateway_interop_connected import setup_release_color_field

            return await setup_release_color_field(self)
        if operation == "library-acceptance-start" and type(value.get("note")) is bool:
            from tests.gateway_interop_library_acceptance import LibraryAcceptanceFixture

            self.library_acceptance = LibraryAcceptanceFixture()
            return await self.library_acceptance.start(self.fixture.execute, value["note"])
        if operation == "library-acceptance-actor" and value.get("actor") in {
            "alice",
            "bob",
            "owner",
            "admin",
            "controller",
        }:
            self.library_acceptance.actor = value["actor"]
            return {"selected": True}
        if operation == "library-acceptance-close":
            await self.library_acceptance.close()
            del self.library_acceptance
            return {"closed": True}
        if operation == "library-acceptance-trash-rotation":
            return await self.fixture.execute(self.library_acceptance.seed_deleted_rotation)
        if operation == "library-acceptance-restore":
            return await self.fixture.execute(
                lambda: self.library_acceptance.restore_as_controller(
                    value["identity"], value["revision"], value["rotation"]
                )
            )
        if value == {"op": "physical-note-setup"}:
            from tests.gateway_interop_physical_note import PhysicalNoteFixture

            self.physical_note = PhysicalNoteFixture()
            return await self.physical_note.start(self.fixture.execute)
        if value == {"op": "physical-note-reopen"}:
            return await self.physical_note.reopen_publications()
        if value == {"op": "physical-note-tick"}:
            return await self.physical_note.tick()
        if value == {"op": "physical-note-publication-attribution"}:
            return await self.physical_note.publication_attribution()
        if value == {"op": "flagship-setup"}:
            from tests.gateway_interop_flagship import FlagshipFixture

            self.flagship = FlagshipFixture()
            return await self.flagship.start(self.fixture.execute)
        if operation == "flagship-reopen":
            await self.flagship.reopen()
            return {"reopened": True}
        if value == {"op": "flagship-publication-reopen"}:
            await self.flagship.reopen_publication()
            return {"reopened": True}
        if operation == "flagship-show":
            await self.flagship.show(value["target"])
            return {"shown": True}
        if operation == "flagship-state":
            return await self.flagship.state(value["minutes"])
        if operation == "flagship-publication-attribution":
            return await self.flagship.publication_attribution(value["target"])
        if operation == "history-interop-start" and type(value.get("note")) is bool:
            from tests.gateway_interop_history import HistoryFixture

            self.mixed_history = HistoryFixture()
            return await self.mixed_history.start(self.fixture.execute, value["note"])
        if operation == "history-interop-seed":
            return await self.mixed_history.seed()
        if operation == "history-interop-browser-delete":
            return await self.mixed_history.browser_delete()
        if operation == "history-interop-browser-list":
            return await self.mixed_history.as_browser("rotation_history_mixed")
        if operation == "history-interop-counts":
            return {"writes": self.mixed_history.writes, "lookups": self.mixed_history.lookups}
        if operation == "import-interop-start":
            from tests.gateway_interop_import import ImportFixture

            self.native_import = ImportFixture()
            return await self.native_import.start(self.fixture.execute, self.fixture.identity)
        if operation == "import-interop-browser-read":
            return await self.native_import.read_browser_settings()
        if operation == "import-interop-prepare-retirement":
            return await self.native_import.prepare_retirement(value["target"], value["note"])
        if operation == "import-interop-retire-actor":
            return await self.native_import.retire_actor()
        if operation == "virtual-rotation-start" and type(value.get("note")) is bool:
            from tests.gateway_interop_virtual_rotation import VirtualRotationFixture

            self.virtual_rotation = VirtualRotationFixture()
            return await self.virtual_rotation.start(self.fixture.execute, value["note"])
        if operation == "virtual-rotation-interrupt":
            self.virtual_rotation.interrupt = True
            return {"armed": True}
        if operation == "virtual-rotation-state":
            return await self.virtual_rotation.read_run(value["operation"])
        if operation == "schedule-role-start" and type(value.get("note")) is bool:
            from tests.gateway_interop_schedule_roles import ScheduleRoleFixture

            self.schedule_roles = ScheduleRoleFixture()
            return await self.schedule_roles.start(self.fixture.execute, value["note"])
        if operation == "schedule-role-select-admin":
            self.schedule_roles.actor = "admin"
            return {"selected": True}
        if operation == "schedule-role-replace":
            return await self.schedule_roles.replace(value["identity"])
        if operation == "schedule-role-cancelled":
            return await self.schedule_roles.verify_cancelled(value["identity"])
        if operation == "virtual-schedule-start" and type(value.get("note")) is bool:
            from tests.gateway_interop_virtual_schedule import VirtualScheduleFixture

            self.virtual_schedule = VirtualScheduleFixture()
            return await self.virtual_schedule.start(self.fixture.execute, value["note"])
        if operation == "virtual-schedule-interrupt":
            return await self.virtual_schedule.interrupt_and_reopen(value["identity"])
        if operation == "recurring-rotation-start" and type(value.get("note")) is bool:
            from tests.gateway_interop_recurring_rotation import RecurringRotationFixture

            await self.virtual_schedule.close()
            self.virtual_schedule = RecurringRotationFixture()
            return await self.virtual_schedule.start(self.fixture.execute, value["note"])
        if operation == "recurring-rotation-restart":
            return await self.virtual_schedule.interrupt_first_run(value["identity"])
        if operation == "recurring-rotation-next":
            return await self.virtual_schedule.run_after_resume(value["identity"])
        if (
            value in ({"op": "connected-setup"}, {"op": "connected-current-setup"})
            or (
                operation == "connected-setup"
                and set(value) == {"op", "delta_boards"}
                and type(value["delta_boards"]) is int
                and value["delta_boards"] in {0, 256}
            )
            or (
                operation == "connected-setup"
                and set(value) == {"op", "metadata_rotations"}
                and type(value["metadata_rotations"]) is int
                and value["metadata_rotations"] == 96
            )
        ):
            from tests.gateway_interop_connected import setup

            return await setup(
                self,
                value.get("delta_boards"),
                value.get("metadata_rotations", 0),
                current_schema=operation == "connected-current-setup",
            )
        fixture = self.fixture
        if value == {"op": "note-hide"}:
            note = self.library.note_playground
            current = await note.snapshot()
            return await note.set_preferences(current["revision"], visible=False)
        if set(value) == {"op"} and operation in {
            "note-schedule-ready",
            "note-schedule-seed",
            "note-schedule-restart",
            "note-schedule-show",
            "note-schedule-resume",
            "note-schedule-due",
            "note-profile",
            "grant-client-admin",
            "note-library-reopen",
            "note-page-seed",
            "note-page-peer-write",
            "note-paired-inspect",
            "note-paired-move-back",
            "note-private-source",
        }:
            from tests.gateway_interop_note import step

            return await step(self, operation)
        if operation == "peer-library-hide" and self.peer_library_write is not None:
            if set(value) != {"op", "identity"} or type(value["identity"]) is not str:
                raise ValueError("fixture_peer_edit")
            return await fixture.execute(
                lambda: self.peer_library_write(
                    "other",
                    "set_privacy",
                    dict(identity=value["identity"], revision="1", private=True),
                )
            )
        if operation == "peer-library-edit" and self.peer_library_write is not None:
            names = {
                "rename": "renamed",
                "edit": "edited",
                "private-rename": "private renamed",
                "generation": "generation",
                "shape": "shape",
                "history": "history",
                "authority": "authority",
            }
            if (
                set(value) != {"op", "identity", "revision", "kind"}
                or type(value["identity"]) is not str
                or type(value["revision"]) is not str
                or type(value["kind"]) is not str
                or value["kind"] not in {*names, "tags"}
            ):
                raise ValueError("fixture_peer_edit")
            arguments = dict(identity=value["identity"], revision=value["revision"])
            command = (
                "set_tags"
                if value["kind"] == "tags"
                else "edit"
                if value["kind"] == "edit"
                else "rename"
            )
            arguments.update(tags=["PeerCatchup"]) if command == "set_tags" else arguments.update(
                name="Interop peer " + names[value["kind"]]
            )
            if command == "edit":
                arguments["category_id"] = SAVED_CATEGORY_ID
            return await fixture.execute(
                lambda: self.peer_library_write("other", command, arguments)
            )
        if operation == "peer-library-fault" and self.peer_library_fault is not None:
            if (
                set(value) != {"op", "kind"}
                or type(value["kind"]) is not str
                or value["kind"] not in {"history", "authority"}
            ):
                raise ValueError("fixture_peer_fault")
            return await fixture.execute(lambda: self.peer_library_fault(value["kind"]))
        if operation in {"bulk-move-seed", "bulk-move-peer"}:
            from tests.gateway_interop_bulk_moves import command

            return await command(self, value)
        if operation == "note-bulk-move-peer":
            from tests.gateway_interop_bulk_moves import move_note_as_browser

            return await move_note_as_browser(self, value)
        if operation == "peer-library-create" and self.peer_library_write is not None:
            if (
                set(value) != {"op", "index"}
                or type(value["index"]) is not int
                or value["index"] not in {1, 2, 3, 4, 9}
            ):
                raise ValueError("fixture_peer_edit")

            def create():
                return self.peer_library_write(
                    "other",
                    "create",
                    dict(
                        name=f"Interop peer edit {value['index']}",
                        category_id=SAVED_CATEGORY_ID,
                        message=json.loads(LogicalMessage.blank().to_json()),
                        private=value["index"] == 3,
                    ),
                )

            return await fixture.execute(create)
        if operation == "exchange":
            raw = base64.b64decode(value["payload"], validate=True)
            if len(raw) > 384 * 1024:
                raise ValueError("fixture_frame_limit")
            request = json.loads(raw)
            # Route all Library operations, including metadata checks before
            # a rename, to the active fixture. Resume still uses the carrier.
            if hasattr(self, "library_acceptance") and "op" in request:
                return await interop_reply(self.library_acceptance, request)
            if hasattr(self, "virtual_schedule") and (
                request.get("op") in {"policy", *CURRENT_REQUESTS}
                or request.get("op", "").startswith("schedule")
            ):
                return await interop_reply(self.virtual_schedule, request)
            if hasattr(self, "schedule_roles") and (
                request.get("op") == "policy" or request.get("op", "").startswith("schedule")
            ):
                return await interop_reply(self.schedule_roles, request)
            if hasattr(self, "virtual_rotation") and (
                request.get("op")
                in {
                    "policy",
                    "rotation_deliveries",
                    "rotation_execution",
                    *CURRENT_REQUESTS,
                }
                or request.get("op", "").startswith("rotation_publish_")
            ):
                return await interop_reply(self.virtual_rotation, request)
            if hasattr(self, "native_import") and (
                request.get("op")
                in {
                    "client_version",
                    "customization_get",
                    "policy",
                    "rotation_publish_pending",
                    "targets",
                    "board_settings",
                    *CURRENT_REQUESTS,
                    "publish_prepare",
                    "publish_execute",
                    "publish_original",
                }
                or request.get("op", "").startswith("physical_board_import_")
            ):
                result = await self.native_import.exchange(request)
                payload = json.dumps({"version": 2, "result": result}, separators=(",", ":"))
                return {"payload": base64.b64encode(payload.encode()).decode("ascii")}
            if hasattr(self, "mixed_history") and request.get("op") in {
                "policy",
                "history_list",
                "history_get",
                "rotation_history_mixed",
                "rotation_history_hide",
            }:
                result = await self.mixed_history.exchange(request)
                payload = json.dumps({"version": 2, "result": result}, separators=(",", ":"))
                return {"payload": base64.b64encode(payload.encode()).decode("ascii")}
            if hasattr(self, "physical_note") and (
                request.get("op", "").startswith(("publish_", "schedule"))
                or request.get("op")
                in {
                    "policy",
                    "rotation_publish_pending",
                    *CURRENT_REQUESTS,
                    "history_list",
                    "history_get",
                }
            ):
                payload = await original_lookup_read_only(
                    request, lambda: self.physical_note.request(request)
                )
                return {"payload": base64.b64encode(payload).decode("ascii")}
            if hasattr(self, "flagship") and (
                request.get("op", "").startswith(
                    ("native_board_edit_visibility_", "native_board_edit_name_")
                )
                or request.get("op", "").startswith("publish_")
                or request.get("op")
                in {
                    "policy",
                    "rotation_publish_pending",
                    *CURRENT_REQUESTS,
                    "schedule_change",
                    "schedule_original",
                    "schedules",
                }
            ):
                result = await original_lookup_read_only(
                    request, lambda: self.flagship.request(raw)
                )
                payload = json.dumps({"version": 2, "result": result}, separators=(",", ":"))
                return {"payload": base64.b64encode(payload.encode()).decode("ascii")}
            key = request.get("phase", request.get("kind", "invalid"))
            if request.get("kind") == "shared-settings-request":
                key = "settings-" + request["command"]
            if request.get("kind") == "board-credential-request":
                key = "credential-" + request["command"]
            self.counts[key] = self.counts.get(key, 0) + 1
            fixture.responses.clear()
            failure = None
            failure_code = None

            async def observed(*args, **kwargs):
                nonlocal failure, failure_code
                try:
                    return await _dispatch(*args, **kwargs)
                except Exception as error:
                    final = traceback.extract_tb(error.__traceback__)[-1]
                    failure = f"{type(error).__name__}:{final.name}:{final.lineno}"
                    failure_code = getattr(error, "code", None)
                    raise

            with patch("custom_components.vestahome.gateway_client_host._dispatch", observed):
                if (
                    value.get("expect_invalid_cursor") is True
                    and request.get("op") == "metadata_items"
                ):
                    # The desktop fixture deliberately submits the previous query's cursor.
                    # Assert its diagnostic without treating that expected refusal as peer stderr.
                    with fixture.assertLogs(
                        "custom_components.vestahome.gateway_request_diagnostics", level="WARNING"
                    ) as diagnostic:
                        result = await fixture.send(raw=raw.decode("utf-8"))
                    if failure_code != "stale_tag_cursor" or len(diagnostic.records) != 1:
                        raise ValueError("fixture_expected_stale_tag_cursor")
                elif (
                    value.get("expect_private_source_refusal") is True
                    and request.get("op") == "prepare"
                    and request.get("command") == "rotation_save"
                ):
                    with fixture.assertLogs(
                        "custom_components.vestahome.gateway_request_diagnostics", level="WARNING"
                    ) as diagnostic:
                        result = await fixture.send(raw=raw.decode("utf-8"))
                    if failure_code != "connected_unauthorized" or len(diagnostic.records) != 1:
                        raise ValueError("fixture_expected_private_source_refusal")
                elif (
                    value.get("expect_resolved_merge_refusal") is True
                    and request.get("op") == "merge_apply"
                ):
                    with fixture.assertLogs(
                        "custom_components.vestahome.gateway_request_diagnostics", level="WARNING"
                    ) as diagnostic:
                        result = await fixture.send(raw=raw.decode("utf-8"))
                    if failure_code != "operation_mismatch" or len(diagnostic.records) != 1:
                        raise ValueError("fixture_expected_resolved_merge_refusal")
                else:
                    result = await fixture.send(raw=raw.decode("utf-8"))
            if result is None or len(result) != 2 or not isinstance(result[1], str):
                return (
                    {"error": "unconfirmed", "failure": failure}
                    if failure
                    else {"error": "unconfirmed"}
                )
            return {"payload": base64.b64encode(result[1].encode()).decode("ascii")}
        if operation == "approve":
            pending = fixture.manager.pending
            if pending is None:
                raise ValueError("fixture_no_pending_review")
            review = await fixture.manager.review(
                fixture.reviewer,
                pending.identity,
                scopes=frozenset({"content", "board-profile", "credential"})
                if self.provisioning_enabled
                else frozenset({"content", "board-profile"})
                if self.settings_binding is not None
                else frozenset({"content"}),
                boards=frozenset({"board-a"}),
            )
            await fixture.manager.approve(
                fixture.reviewer, pending.identity, review["pending"]["confirmation"]
            )
            await fixture.coordinator.activate()
            return {"approved": True}
        if operation == "reconnect":
            for callback in tuple(fixture.connection.subscriptions.values()):
                callback()
            await asyncio.sleep(0)
            fixture.connection.subscriptions.clear()
            fixture.connection = SimpleNamespace(
                hass=fixture.hass,
                user=fixture.user,
                refresh_token_id=fixture.token.id,
                subscriptions={},
                send_result=lambda key, result: fixture.responses.append((key, result)),
                send_error=lambda key, code, message: fixture.responses.append(
                    (key, code, message)
                ),
            )
            return {"reconnected": True}
        if operation == "settings-setup":
            if self.library.shared_settings is not None:
                raise ValueError("fixture_settings_already_initialized")

            def initialize_settings():
                collection = self.library.service._repository.validate_startup().collection_id
                document = profile_state(collection=collection).document()
                document.update(
                    coordinator=fixture.identity.coordinator, history=fixture.identity.history
                )
                snapshot = SharedSettings(json.dumps(document).encode())
                store = SharedSettingsStore(
                    fixture.root / "library/shared-settings", snapshot.context
                )
                store.initialize(snapshot, BOARDS, ZONES)
                return store

            store = await fixture.execute(initialize_settings)
            self.settings_binding = BoardBindings({BOARD: "board-a"}, BOARDS)
            self.library.shared_settings = SharedSettingsGateway(
                SharedSettingsHost(store, fixture.execute), lambda: self.settings_binding, ZONES
            )
            return {"collection": store.context[2], "board": BOARD}
        if operation == "provisioning-setup":
            settings = self.library.shared_settings
            store = BoardProvisioningStore(
                fixture.root / "board-provisioning", settings.host.store.context
            )

            def initialize_provisioning():
                store.initialize(Permit())
                store.bind(BOARD, "board-a", frozenset({"board-a"}), Permit())

            await fixture.execute(initialize_provisioning)
            await self.open_provisioning(store)
            self.provisioning_enabled = True
            return {"ready": True}
        if operation == "provisioning-reopen":
            participant = self.library.board_provisioning
            await participant.host.stop()
            self.library.board_provisioning = None
            store = BoardProvisioningStore(
                participant.host.store.directory, participant.host.store.context
            )
            await self.open_provisioning(store)
            return {
                "bound": dict(self.library.board_provisioning.host.current_bindings().native)
                == {BOARD: "board-a"}
            }
        if operation == "revoke":
            fixture.auth.revoke_token(fixture.token.id)
            return {"revoked": True}
        if operation == "inspect":
            return {
                "counts": dict(self.counts),
                "libraryPreserved": await fixture.execute(self.library_digest)
                == self.initial_library_digest,
            }
        raise ValueError("fixture_unknown_operation")

    async def close(self):
        # Library drains before the fixture shuts down its owned worker pool.
        try:
            if hasattr(self, "library"):
                await self.library.async_stop(None)
        finally:
            if hasattr(self, "library_acceptance"):
                await self.library_acceptance.close()
            if hasattr(self, "virtual_schedule"):
                await self.virtual_schedule.close()
            if hasattr(self, "schedule_roles"):
                await self.schedule_roles.close()
            if hasattr(self, "virtual_rotation"):
                await self.virtual_rotation.close()
            if hasattr(self, "native_import"):
                await self.native_import.close()
            if hasattr(self, "mixed_history"):
                await self.mixed_history.close()
            if hasattr(self, "flagship"):
                await self.flagship.close()
            if hasattr(self, "physical_note"):
                await self.physical_note.close()
            await self.fixture.asyncTearDown()


async def interop_reply(fixture, request):
    try:
        result = await fixture.exchange(request)
    except LibraryError as error:
        # The public error deliberately hides whether a role check, a source
        # review or the commit fence declined. Keep synthetic failures locatable
        # without printing any arguments, exception messages or private values.
        denial = getattr(fixture, "worker_denial", None)
        sites = list(denial[1]) if denial and denial[0] == error.code else []
        cause = error
        while cause is not None and len(sites) < 4:
            frames = traceback.extract_tb(cause.__traceback__)
            if frames:
                sites.append(f"{frames[-1].name}:{frames[-1].lineno}")
            cause = cause.__context__
        return {"error": "unconfirmed", "failure": ":".join([error.code, *sites])}
    payload = json.dumps({"version": 2, "result": result}, separators=(",", ":"))
    return {"payload": base64.b64encode(payload.encode()).decode("ascii")}


def emit(value):
    data = json.dumps(value, separators=(",", ":"))
    if len(data.encode()) > MAX_FRAME:
        raise ValueError("fixture_frame_limit")
    print(data, flush=True)


async def main():
    peer = Peer()
    try:
        emit(await peer.start())
        while raw := sys.stdin.buffer.readline(MAX_FRAME + 1):
            if len(raw) > MAX_FRAME or not raw.endswith(b"\n"):
                raise ValueError("fixture_frame_limit")
            value = json.loads(raw)
            if value == {"op": "close"}:
                break
            emit(await peer.command(value))
    finally:
        await peer.close()


def deny_network(event, _arguments):
    if event.startswith("socket."):
        raise PermissionError("fixture_network_denied")


if __name__ == "__main__":
    if sys.argv[1:]:
        raise ValueError("invalid_peer_arguments")
    sys.addaudithook(deny_network)
    with asyncio.Runner(loop_factory=PollingWorkerLoop) as runner:
        runner.run(main())
