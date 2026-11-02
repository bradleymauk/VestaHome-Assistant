"""Disposable schema-seven data using the production connected host/browser adapter."""

import json
from types import SimpleNamespace

from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage


class ReviewOwnedLibrary:
    def __init__(self, runtime, directory):
        self.runtime = runtime
        self.repository = runtime.library.connected_library.repository

    async def start(self):
        self.host = self.runtime.library.connected_library
        message = json.loads(LogicalMessage.blank().to_json())
        for actor, name, private in (
            (
                ServerActor(None, "synthetic-admin", "synthetic-browser", True),
                "HA saved board",
                False,
            ),
            (
                ServerActor("Studio-desktop", "synthetic-user", "synthetic-Studio-desktop"),
                "Alex public board",
                False,
            ),
            (
                ServerActor("Studio-desktop", "synthetic-user", "synthetic-Studio-desktop"),
                "Alex private board",
                True,
            ),
        ):
            await self.seed(actor, name, private, message)

    async def seed(self, actor, name, private, message):
        policy = json.loads(
            await self.host.request(actor, '{"version":2,"op":"policy"}', self.current)
        )["result"]
        arguments = dict(name=name, category_id=SAVED_CATEGORY_ID, message=message, private=private)
        request = dict(
            version=2,
            op="prepare",
            collection=policy["collection"],
            generation=policy["generation"],
            command="create",
            arguments=arguments,
        )
        prepared = json.loads(await self.host.request(actor, json.dumps(request), self.current))[
            "result"
        ]
        await self.host.request(
            actor,
            json.dumps(request | dict(op="execute", token=prepared["token"], confirmed=False)),
            self.current,
        )

    def current(self):
        if self.runtime.closed:
            raise RuntimeError("Synthetic review is closed.")

    async def request(self, payload):
        from custom_components.vestahome.connected_library_browser import request

        return await request(
            self.runtime.hass,
            self.runtime.browser.connection,
            self.runtime.library,
            payload,
            SimpleNamespace(active=True),
            bind=self.runtime.browser.bind,
        )
