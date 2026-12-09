"""Physical Note interop against real connected owners and a disposable provider."""

import json
from datetime import timedelta
from functools import partial
from inspect import isawaitable

from custom_components.vestahome.attribution_requests import history as attribute_history
from custom_components.vestahome.attribution_store import PUBLICATION_ACTOR, AttributionStore
from custom_components.vestahome.connected_library_product_upgrade import (
    ProductConnectedLibraryCandidate,
    copy_product_candidate,
)
from custom_components.vestahome.connected_publication import ConnectedPublication
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.publication_author import computer_actor
from custom_components.vestahome.publication_scope import PUBLICATION_SCOPE
from tests.note_history_fixture import prepare_offline_candidate
from tests.test_connected_library import live
from tests.test_rotation_publication import RotationPublicationTests
from tests.test_scheduling import NOW
from tests.test_shared_settings import BOARD


class PhysicalNoteFixture(RotationPublicationTests):
    def setUp(self):
        super().setUp()
        destination = self.directory / "mixed-library.sqlite3"
        copy_product_candidate(self.directory / "library.sqlite3", destination, self.text)
        self.repository = ProductConnectedLibraryCandidate(destination, self.text)
        self.repository.validate_startup()

    async def start(self, execute):
        await execute(self.setUp)
        await self.asyncSetUp()
        await self.physical_note()
        await self.reopen_publications()
        history, attribution = await self.worker(self.open_history)
        self.library.service._history = history
        self.library.service.attribution_store = attribution
        self.library.note_playground = NotePlayground(
            NoteHistoryStore(history, execute=self.worker)
        )
        policy = await self.send("alice", "policy")
        change = dict(
            product="Note",
            command="create",
            arguments=dict(
                name="Saved Note source",
                category_id=SAVED_CATEGORY_ID,
                message=NoteMessage.blank().to_data(),
                private=False,
            ),
            collection=policy["collection"],
            generation=policy["generation"],
        )
        prepared = await self.send("bob", "prepare", **change)
        created = await self.send(
            "bob", "execute", **change, token=prepared["token"], confirmed=False
        )
        source = created["references"][0][0]
        saved = await self.send("bob", "get", product="Note", identity=source)
        expected_saver = computer_actor("bob"), saved["captured_utc"]
        publish = self.target.async_publish
        self.saved_attribution = False
        capture = PublishHistory(None, "synthetic", lambda: "Physical Note", "physical")

        async def attributed_publish(message, *, admission, **options):
            scope = PUBLICATION_SCOPE.get()
            if scope is not None and not scope.scheduled:
                self.saved_attribution = (
                    PUBLICATION_ACTOR.get() == computer_actor("alice")
                    and scope.saver == expected_saver
                )
            record = capture.prepare(message)
            await publish(message, admission=admission, **options)
            await self.worker(
                partial(
                    attribute_history,
                    lambda: history.append(
                        record, PublishStatus.ACKNOWLEDGED, history.list_metadata()[0].revision
                    ),
                    attribution,
                    record,
                )
            )

        self.target.async_publish = attributed_publish
        return {
            "collection": policy["collection"],
            "target": BOARD,
            "source": source,
            "saved_utc": saved["captured_utc"],
        }

    def open_history(self):
        attribution = AttributionStore(self.directory / "publication-attribution.sqlite3")
        history = HistoryRepository(
            self.directory / "publication-history.sqlite3", attribution=attribution
        )
        history.create()
        prepare_offline_candidate(history)
        return history, attribution

    async def close(self):
        while self._cleanups:
            cleanup, args, kwargs = self._cleanups.pop()
            result = cleanup(*args, **kwargs)
            if isawaitable(result):
                await result

    async def reopen_publications(self):
        connected = self.library.connected_library
        if connected.publications is not None:
            await connected.publications.close()
        resolve = self.library.connected_rotations.publications.context.resolve
        connected.publications = ConnectedPublication(connected, resolve, clock=lambda: self.now)
        return {"reopened": True}

    async def tick(self):
        await self.library.scheduler.tick()
        self.now = NOW + timedelta(minutes=1)
        await self.library.scheduler.tick()
        await self.library.scheduler.tick()
        return {
            "frames": [frame.to_data() for frame in self.sends],
            "options": self.send_options,
            "saved_attribution": self.saved_attribution,
        }

    async def request(self, command):
        return (
            await self.library.connected_library.request(
                self.actors["alice"], json.dumps(command), live
            )
        ).encode()
