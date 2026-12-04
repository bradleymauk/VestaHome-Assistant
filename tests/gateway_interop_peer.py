"""Explicit test-only stdio peer: real candidate dispatcher, disposable stores.

The parent owns this process. No socket, installed HA, credential or application
data path is opened. Only transport/authentication and independent human review
are synthetic; candidate parsing, authorization, receipts and SQL are production.
"""

import asyncio
import base64
import json
import sys
import traceback
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.vestahome import content_backup
from custom_components.vestahome.board_provisioning_store import BoardProvisioningStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.shared_settings import SharedSettings
from custom_components.vestahome.gateway_client_host import _dispatch
from custom_components.vestahome.gateway_shared_settings import BoardBindings, SharedSettingsGateway
from custom_components.vestahome.library_adoption_receipts import FILENAME, AdoptionReceiptStore
from custom_components.vestahome.library_host import DATA_KEY as LIBRARY_KEY
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests.test_gateway_client_host import ClientTransportTests
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARD, BOARDS, ZONES, Permit, profile_state

MAX_FRAME = 768 * 1024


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
        receipts = AdoptionReceiptStore(fixture.root / "library" / FILENAME)
        self.adoption_store = receipts
        self.library = LibraryHost(
            InstallationRepository(fixture.root / "library" / "library.sqlite3"),
            fixture.execute,
            adoption_receipts=receipts,
        )
        fixture.hass.data[LIBRARY_KEY] = self.library
        await self.library.async_start()
        service = self.library.service

        def initialize_adoption():
            repository = service._repository.repository
            # Capture-time assertions must not depend on host clock resolution
            # or elapsed scheduling time between the cross-process commands.
            repository.now = lambda: datetime(2026, 10, 1, tzinfo=UTC)
            collection = repository._transaction(
                lambda catalog: catalog.connection.execute(
                    "SELECT collection_id FROM collection"
                ).fetchone()[0]
            )
            receipts.initialize(collection)

        await fixture.execute(initialize_adoption)
        token = await service.async_prepare(
            "create", "Interop original", SAVED_CATEGORY_ID, LogicalMessage.blank()
        )
        result = await service.async_execute(
            token, "create", "Interop original", SAVED_CATEGORY_ID, LogicalMessage.blank()
        )
        self.identity = result.references[0][0]
        self.original = await service.async_get(self.identity)
        return {
            "python": ".".join(map(str, sys.version_info[:3])),
            "origin": fixture.identity.origin,
            "coordinator": fixture.identity.coordinator,
            "history": fixture.identity.history,
            "identityRevision": str(fixture.identity.revision),
            "item": self.identity,
        }

    async def command(self, value):
        operation = value["op"]
        if value == {"op": "flagship-setup"}:
            from tests.gateway_interop_flagship import FlagshipFixture

            self.flagship = FlagshipFixture()
            return await self.flagship.start(self.fixture.execute)
        if operation == "flagship-reopen":
            await self.flagship.reopen()
            return {"reopened": True}
        if operation == "flagship-show":
            await self.flagship.show(value["target"])
            return {"shown": True}
        if operation == "flagship-state":
            return await self.flagship.state(value["minutes"])
        if (
            value == {"op": "connected-setup"}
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

            return await setup(self, value.get("delta_boards"), value.get("metadata_rotations", 0))
        fixture = self.fixture
        if value == {"op": "note-hide"}:
            note = self.library.note_playground
            current = await note.snapshot()
            favorite = await note.set_preferences(current["revision"], favorite=True)
            return await note.set_preferences(favorite["revision"], visible=False)
        if set(value) == {"op"} and operation in {
            "note-schedule-seed",
            "note-schedule-restart",
            "note-schedule-show",
            "note-schedule-resume",
            "note-schedule-due",
            "note-snapshot-restore",
            "note-snapshot-resume",
            "note-history-enable",
            "note-mixed-restore",
            "note-product-library-failed-cutover",
            "note-product-library-rollback",
            "note-product-library",
            "note-product-library-reopen",
            "note-page-seed",
            "note-page-peer-write",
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
        if operation == "peer-library-create" and self.peer_library_write is not None:
            if (
                set(value) != {"op", "index"}
                or type(value["index"]) is not int
                or value["index"] not in {1, 2, 3, 9}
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
            if hasattr(self, "flagship") and (
                request.get("op", "").startswith("native_board_edit_visibility_")
                or request.get("op", "").startswith("publish_")
                or request.get("op") in {"schedule_change", "schedule_original", "schedules"}
            ):
                result = await self.flagship.request(raw)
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

            async def observed(*args, **kwargs):
                nonlocal failure
                try:
                    return await _dispatch(*args, **kwargs)
                except Exception as error:
                    final = traceback.extract_tb(error.__traceback__)[-1]
                    failure = f"{type(error).__name__}:{final.name}:{final.lineno}"
                    raise

            if request.get("kind") == "shared-settings-request":
                with patch("custom_components.vestahome.gateway_client_host._dispatch", observed):
                    result = await fixture.send(raw=raw.decode("utf-8"))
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
        if operation == "concurrent-edit":
            item = await self.library.service.async_get(self.identity)
            token = await self.library.service.async_prepare(
                "rename", self.identity, item.revision, "Concurrent interop edit"
            )
            await self.library.service.async_execute(
                token, "rename", self.identity, item.revision, "Concurrent interop edit"
            )
            return {"changed": True}
        if operation == "advance-library-clock":

            def advance_clock():
                self.library.service._repository.repository.now = lambda: datetime(
                    2026, 10, 2, tzinfo=UTC
                )

            await fixture.execute(advance_clock)
            return {"advanced": True}
        if operation == "adoption-backup-restore":
            return await self.restore_adoption()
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
            await self.library.async_attach_board_provisioning(
                store, frozenset({"board-a"}), lambda: None
            )
            self.provisioning_enabled = True
            return {"ready": True}
        if operation == "provisioning-reopen":
            participant = self.library.board_provisioning
            await participant.host.stop()
            self.library.board_provisioning = None
            store = BoardProvisioningStore(
                participant.host.store.directory, participant.host.store.context
            )
            await self.library.async_attach_board_provisioning(
                store, frozenset({"board-a"}), lambda: None
            )
            return {
                "bound": dict(self.library.board_provisioning.host.current_bindings().native)
                == {BOARD: "board-a"}
            }
        if operation == "adoption-support":
            enabled = value["enabled"]
            if type(enabled) is not bool:
                raise ValueError("fixture_invalid_support")
            self.library.adoption_receipts = self.adoption_store if enabled else None
            return {"configured": enabled}
        if operation == "revoke":
            fixture.auth.revoke_token(fixture.token.id)
            return {"revoked": True}
        if operation == "inspect":
            item = await self.library.service.async_get(self.identity)
            return {
                "name": item.name,
                "revision": item.revision,
                "payloadPreserved": item.message == self.original.message,
                "capturePreserved": item.captured_utc == self.original.captured_utc,
                "counts": dict(self.counts),
            }
        raise ValueError("fixture_unknown_operation")

    async def restore_adoption(self):
        """Explicit stopped-content-host fixture; never restores installed HA."""
        fixture = self.fixture
        for callback in tuple(fixture.connection.subscriptions.values()):
            callback()
        await asyncio.sleep(0)
        fixture.connection.subscriptions.clear()
        settings = self.library.shared_settings
        await self.library.async_stop(None)
        directory = self.library.service._repository.database._path.parent
        archive, restored = fixture.root / "content-archive", fixture.root / "restored-library"

        def restore():
            expected = content_backup.backup(directory, archive, require_adoption=True)
            identity = content_backup.restore_backup(archive, restored)
            content_backup.activate_restore(restored, identity, confirm=True)
            if expected.adoption is None:
                raise ValueError("fixture_missing_adoption")
            return json.loads((archive / content_backup.COMPLETE).read_bytes())["version"]

        version = await fixture.execute(restore)
        self.library = LibraryHost(
            InstallationRepository(restored / "library.sqlite3"),
            fixture.execute,
            adoption_receipts=AdoptionReceiptStore(restored / FILENAME),
        )
        fixture.hass.data[LIBRARY_KEY] = self.library
        self.adoption_store = self.library.adoption_receipts
        await self.library.async_start()
        if settings is not None:
            self.library.shared_settings = SharedSettingsGateway(
                SharedSettingsHost(
                    SharedSettingsStore(restored / "shared-settings", settings.host.store.context),
                    fixture.execute,
                ),
                lambda: self.settings_binding,
                ZONES,
            )
        return {"restored": self.library.error is None, "version": version}

    async def close(self):
        # Library drains before the fixture shuts down its owned worker pool.
        try:
            if hasattr(self, "library"):
                await self.library.async_stop(None)
        finally:
            if hasattr(self, "flagship"):
                await self.flagship.close()
            await self.fixture.asyncTearDown()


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
    sys.addaudithook(deny_network)
    with asyncio.Runner(loop_factory=PollingWorkerLoop) as runner:
        runner.run(main())
