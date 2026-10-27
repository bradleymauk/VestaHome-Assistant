"""Explicit test-only stdio peer: real candidate dispatcher, disposable stores.

The parent owns this process. No socket, installed HA, credential or application
data path is opened. Only transport/authentication and independent human review
are synthetic; candidate parsing, authorization, receipts and SQL are production.
"""

import asyncio
import base64
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.vestahome import content_backup
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_adoption_receipts import FILENAME, AdoptionReceiptStore
from custom_components.vestahome.library_host import DATA_KEY as LIBRARY_KEY
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from tests.test_gateway_client_host import ClientTransportTests
from tests.test_gateway_guarded_ledger import PollingWorkerLoop

MAX_FRAME = 768 * 1024


class Peer:
    def __init__(self):
        self.fixture = ClientTransportTests()
        self.counts = {}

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
        fixture = self.fixture
        if operation == "exchange":
            raw = base64.b64decode(value["payload"], validate=True)
            if len(raw) > 384 * 1024:
                raise ValueError("fixture_frame_limit")
            request = json.loads(raw)
            key = request.get("phase", request.get("kind", "invalid"))
            self.counts[key] = self.counts.get(key, 0) + 1
            fixture.responses.clear()
            result = await fixture.send(raw=raw.decode("utf-8"))
            if result is None or len(result) != 2 or not isinstance(result[1], str):
                return {"error": "unconfirmed"}
            return {"payload": base64.b64encode(result[1].encode()).decode("ascii")}
        if operation == "approve":
            pending = fixture.manager.pending
            if pending is None:
                raise ValueError("fixture_no_pending_review")
            review = await fixture.manager.review(
                fixture.reviewer,
                pending.identity,
                scopes=frozenset({"content"}),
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
        if operation == "adoption-backup-restore":
            return await self.restore_adoption()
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
        await self.library.service.async_close()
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
        return {"restored": self.library.error is None, "version": version}

    async def close(self):
        # Library drains before the fixture shuts down its owned worker pool.
        try:
            if hasattr(self, "library"):
                await self.library.service.async_close()
        finally:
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


if __name__ == "__main__":
    with asyncio.Runner(loop_factory=PollingWorkerLoop) as runner:
        runner.run(main())
