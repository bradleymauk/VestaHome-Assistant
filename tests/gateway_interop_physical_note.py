"""Physical Note interop against real connected owners and a disposable provider."""

import json
from datetime import timedelta
from functools import partial
from inspect import isawaitable

from custom_components.vestahome.attribution_requests import history as attribute_history
from custom_components.vestahome.attribution_store import PUBLICATION_ACTOR, AttributionStore
from custom_components.vestahome.connected_publication import ConnectedPublication
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_capture import PublishHistory
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.publication_author import computer_actor
from custom_components.vestahome.publication_scope import PUBLICATION_SCOPE
from custom_components.vestahome.schedule_store import ScheduleStore
from tests.gateway_interop_current import seed_current
from tests.gateway_interop_publication_attribution import saved_publications
from tests.test_connected_library import live
from tests.test_rotation_publication import RotationPublicationTests
from tests.test_scheduling import NOW
from tests.test_shared_settings import BOARD


class PhysicalNoteFixture(RotationPublicationTests):
    async def start(self, execute):
        await execute(self.setUp)
        await self.asyncSetUp()
        await self.physical_note()
        seed_current(self.target, note=True)
        await self.reopen_publications()
        installation, history, attribution = await self.worker(self.open_history)
        self.library.service._history = installation
        self.library.service._schedules = ScheduleStore(
            self.library.service._schedules.path, history=installation
        )
        self.library.service.attribution_store = attribution
        adapter = NoteHistoryStore(history, self.library.service._schedules, execute=self.worker)
        await self.worker(adapter.initialize_note_target)
        self.library.note_playground = NotePlayground(adapter)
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
        self.expected_saver = expected_saver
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
            self.target.data = message
            await self.worker(
                partial(
                    attribute_history,
                    lambda: history.append(
                        record,
                        PublishStatus.ACKNOWLEDGED,
                        history.list_metadata()[0].revision,
                        original=scope.original if scope is not None else None,
                    ),
                    attribution,
                    record,
                )
            )

        self.target.async_publish = attributed_publish
        self.target.retains_publication_original = True
        return {
            "collection": policy["collection"],
            "target": BOARD,
            "source": source,
            "saved_utc": saved["captured_utc"],
        }

    def open_history(self):
        attribution = AttributionStore(self.directory / "publication-attribution.sqlite3")
        installation = HistoryInstallation(
            self.library.service._schedules.path, attribution=attribution
        )
        installation.validate_startup()
        return installation, installation.repository, attribution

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

    async def publication_attribution(self):
        return await self.worker(
            partial(
                saved_publications,
                self.library.service._history,
                self.library.service.attribution_store,
                computer_actor("alice"),
                self.expected_saver,
            )
        )

    async def request(self, command):
        return (
            await self.library.connected_library.request(
                self.actors["alice"], json.dumps(command), live
            )
        ).encode()
