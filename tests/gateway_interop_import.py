"""Disposable paired import and browser Settings verification on the same HA owner."""

import asyncio
from inspect import isawaitable
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from custom_components.vestahome.board_settings_host import DATA_KEY, ERRORS
from custom_components.vestahome.domain.board_settings import BoardSettingsError, parse_request
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from tests.test_physical_import import PhysicalImportTests
from tests.test_schedule_authority import production_body


class ImportFixture(PhysicalImportTests):
    async def start(self, execute):
        await execute(self.setUp)
        await self.asyncSetUp()
        await self.setup_import()
        self.commits = 0
        self.originals = 0
        return {"collection": self.collection}

    async def close(self):
        while self._cleanups:
            cleanup, args, kwargs = self._cleanups.pop()
            result = cleanup(*args, **kwargs)
            if isawaitable(result):
                await result

    async def exchange(self, request):
        command = request.pop("op")
        request.pop("version")
        if command == "physical_board_import_original":
            self.originals += 1
        if command == "physical_board_import_commit":
            self.commits += 1
        with patch("custom_components.vestahome.board_native.apply_initial_settings"):
            return await self.send("alice", command, **request)

    async def prepare_retirement(self, target, note):
        frame = NoteMessage.blank() if note else LogicalMessage.blank()
        coordinator = self.coordinators["created-board"]
        coordinator.data, coordinator.last_update_success = frame, True

        async def publish(_frame, *, admission, **_options):
            admission()

        coordinator.async_publish = AsyncMock(side_effect=publish)
        coordinator.async_request_refresh = AsyncMock()
        self.retirement_coordinator = coordinator
        self.publication = dict(collection=self.collection, operation=str(uuid4()))
        prepared = await self.send(
            "alice",
            "publish_prepare",
            target=target,
            message=encode(frame),
            options={},
            **self.publication,
        )
        self.publication["permit"] = prepared["permit"]
        result = await self.send("alice", "publish_execute", confirmed=False, **self.publication)
        assert result["state"] == "published"
        self.library.connected_library.publications.permits.clear()
        return self.publication

    async def retire_actor(self):
        review = await self.send(
            "controller", "computer_review", kind="replace", source="alice", target="bob"
        )
        await self.send(
            "controller", "computer_commit", operation=str(uuid4()), review=review, confirmed=True
        )
        try:
            await self.send("bob", "publish_original", **self.publication)
        except LibraryError as error:
            assert error.code == "connected_unauthorized"
        else:
            raise AssertionError("Replacement computer accessed another actor's original.")
        self.retirement_coordinator.async_publish.assert_awaited_once()
        return {"replaced": True}

    async def read_browser_settings(self):
        root = Path(__file__).parents[1] / "custom_components/vestahome"
        namespace = dict(
            __package__="custom_components.vestahome",
            asyncio=asyncio,
            DATA_KEY=DATA_KEY,
            LEASE="lease",
            BoardSettingsError=BoardSettingsError,
            parse_request=parse_request,
            ERRORS=ERRORS,
        )
        settings = root / "board_settings_websocket.py"
        namespace["_Lease"] = production_body(settings, "_Lease", namespace)
        namespace["_error"] = production_body(settings, "_error", namespace)
        read = production_body(
            root / "board_management_websocket.py", "websocket_board_management", namespace
        )
        replies = []

        def refused(_id, _code, _message):
            raise AssertionError("Synthetic browser Settings read was refused.")

        client = SimpleNamespace(
            user=SimpleNamespace(is_admin=True, id="browser-admin"),
            subscriptions={},
            send_result=lambda _id, value: replies.append(value),
            send_error=refused,
        )
        await read(
            self.hardware.hass,
            client,
            {"id": 1, "type": "vestahome/board_management", "action": "read_workspace"},
        )
        assert client.subscriptions == {}
        return {
            "boards": replies[0]["boards"]["boards"],
            "creations": len(self.creations),
            "commits": self.commits,
            "originals": self.originals,
        }
