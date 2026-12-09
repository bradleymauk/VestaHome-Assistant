"""Real Library, schedule, execution and History paths with disposable fake I/O."""

import asyncio
import json
import unittest
from datetime import timedelta
from functools import partial
from uuid import UUID, uuid4

from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.rotation_execution import RunStatus
from tests import test_connected_rotations as metadata
from tests import test_rotation_publication as publication
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARD


class RotationEndToEndTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    worker = publication.RotationPublicationTests.worker
    send = publication.RotationPublicationTests.send
    rotation = publication.RotationPublicationTests.rotation
    api = publication.RotationPublicationTests.api
    asyncSetUp = publication.RotationPublicationTests.asyncSetUp
    definition = metadata.ConnectedRotationTests.definition
    save = metadata.ConnectedRotationTests.save
    query = metadata.ConnectedRotationTests.query
    retag = metadata.ConnectedRotationTests.retag

    async def test_saved_rotation_revision_is_rechecked_after_review_and_for_schedule(self):
        board = await self.worker(partial(self.create, "alice"))
        saved = await self.worker(partial(self.save, "alice", board))
        operation = str(uuid4())
        prepared = await self.api(
            "alice",
            "rotation_publish_prepare",
            operation=operation,
            target=BOARD,
            name=saved["name"],
            definition=saved["definition"],
            source_id=saved["id"],
            revision=saved["revision"],
        )
        await self.worker(partial(self.retag, "alice", saved, ["ReviewChanged"]))
        result = await self.api(
            "alice",
            "rotation_publish_execute",
            operation=operation,
            permit=prepared["permit"],
            confirmed=False,
        )
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(self.sends, [])
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            await self.schedule(
                "alice",
                saved["definition"],
                saved_rotation=dict(identity=saved["id"], revision=saved["revision"]),
            )

    async def test_saved_private_rotation_publish_retirement_schedule_and_history_keep_their_owners(
        self,
    ):
        private = await self.worker(partial(self.create, "alice", "Private", private=True))
        public = await self.worker(partial(self.create, "alice", "Public"))
        saved = await self.worker(
            partial(self.save, "alice", private, public, private, tags=["Independent"])
        )
        self.assertTrue(saved["private"])
        host = self.library.connected_rotations
        ticks = [0]
        host.clock = lambda: self.now
        host.runtime.clock = lambda: ticks[0]
        operation = str(uuid4())
        prepared = await self.api(
            "alice",
            "rotation_publish_prepare",
            operation=operation,
            target=BOARD,
            name=saved["name"],
            definition=saved["definition"],
            source_id=saved["id"],
            revision=saved["revision"],
        )
        self.assertEqual(self.sends, [])
        await self.api(
            "alice",
            "rotation_publish_execute",
            operation=operation,
            permit=prepared["permit"],
            confirmed=False,
        )
        await self.worker(partial(self.execute, "alice", "delete", self.item_arguments(private)))
        retired = await self.worker(
            partial(self.query, "alice", "rotation_get", identity=saved["id"])
        )
        self.assertEqual(retired["tags"], ["Independent"])
        self.assertTrue(retired["private"])
        self.assertEqual(
            [entry["board"] for entry in retired["definition"]["entries"]], [public["id"]]
        )
        deleted = await self.worker(partial(self.request, "alice", "get", identity=private["id"]))
        await self.worker(partial(self.execute, "alice", "restore", self.item_arguments(deleted)))
        ticks[0] = 2 * 600_000_000
        await self.library.scheduler.tick()
        run = await host.call(host.store.original, UUID(operation))
        self.assertEqual(run.last.entry_index, 0)
        self.assertEqual(run.status, RunStatus.INTERRUPTED)
        self.assertEqual(len(run.definition.entries), 3)
        with self.assertRaisesRegex(LibraryError, "invalid_schedule"):
            await self.schedule("alice", retired["definition"])
        await self.schedule("alice", self.definition(public, public))
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual(
            (await host.call(host.store.original, run.id)).status, RunStatus.INTERRUPTED
        )
        history = await self.api("alice", "rotation_history")
        self.assertEqual(len(history["entries"]), 2)
        self.assertEqual(len(self.sends), 2)
        for row in history["entries"]:
            evidence = await host.call(host.store.original, UUID(row["id"]))
            self.assertEqual(evidence.publisher, run.publisher)

    async def schedule(self, actor, definition, repeat="once", saved_rotation=None):
        page = await self.send(actor, "schedules")
        identity = str(uuid4())
        change = dict(
            op="create",
            store_id=page["store_id"],
            generation=page["generation"],
            request_id=str(uuid4()),
            id=identity,
            definition=dict(
                target_id=BOARD,
                local=(self.now + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M"),
                repeat=repeat,
                message=encode(rotation_json.from_json(json.dumps(definition))),
                options={},
            ),
        )
        source = {} if saved_rotation is None else {"saved_rotation": saved_rotation}
        await self.send(
            actor,
            "schedule_rotation_change",
            change=change,
            private=True,
            confirmed=False,
            **source,
        )
        await self.library.scheduler.tick()
        return identity

    async def test_foreign_recurring_rotation_conflict_is_missed_without_a_later_retry(self):
        host = self.library.connected_rotations
        host.clock = lambda: self.now
        host.runtime.clock = lambda: 0
        definition, access, _ = await self.rotation()
        first = await host.start(access, BOARD, definition, "Current", str(uuid4()), live)
        other, _, _ = await self.rotation("bob", private=True)
        identity = await self.schedule("bob", rotation_json.to_data(other), "daily")
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        page = await self.worker(self.store.snapshot)
        self.assertTrue(
            any(
                row["state"] == "missed" and row["reason"] == "rotation_conflict"
                for row in page["entries"]
            )
        )
        self.assertTrue(
            any(
                row["id"] == identity and row["state"] == "active" and row["repeat"] == "daily"
                for row in page["entries"]
            )
        )
        self.assertEqual((await host.call(host.store.original, first.id)).status, RunStatus.ACTIVE)
        self.assertEqual(len(self.sends), 1)
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_same_operation_cannot_compete_across_targets_before_initial_admission(self):
        host = self.library.connected_rotations
        host.clock = lambda: self.now
        definition, access, _ = await self.rotation()
        entered, release = asyncio.Event(), asyncio.Event()
        validate = host.validate_sources

        async def hold(*args):
            await validate(*args)
            entered.set()
            await release.wait()

        host.validate_sources = hold
        operation = str(uuid4())
        first = asyncio.create_task(
            host.start(access, BOARD, definition, "Original", operation, live)
        )
        try:
            await asyncio.wait_for(entered.wait(), 2)
            with self.assertRaisesRegex(LibraryError, "rotation_operation_in_progress"):
                await host.start(access, str(uuid4()), definition, "Competing", operation, live)
        finally:
            release.set()
            await first
        self.assertEqual(len(self.sends), 1)
        self.assertEqual((await host.call(host.store.original, UUID(operation))).name, "Original")

    async def test_revocation_while_waiting_for_target_refuses_admission_without_a_claim(self):
        host = self.library.connected_rotations
        host.clock = lambda: self.now
        definition, access, _ = await self.rotation()
        await host.runtime.initialize()
        gate = host.runtime.gate(UUID(BOARD))
        await gate.acquire()
        waiting = asyncio.Event()
        start = host.runtime.start

        async def observe(*args, **options):
            waiting.set()
            return await start(*args, **options)

        host.runtime.start = observe
        identity = str(uuid4())
        task = asyncio.create_task(host.start(access, BOARD, definition, "Refused", identity, live))
        try:
            await asyncio.wait_for(waiting.wait(), 2)

            def revoke():
                state = self.roles.read()
                self.roles.change(
                    state["revision"],
                    lambda value: value["computers"]["alice"].update(approved=False),
                    live,
                )

            await self.worker(revoke)
        finally:
            gate.release()
        with self.assertRaises(LibraryError):
            await task
        self.assertEqual(self.sends, [])
        self.assertIsNone(await host.call(host.store.original, UUID(identity)))

    async def test_peer_source_made_private_during_target_wait_cannot_be_published(self):
        host = self.library.connected_rotations
        host.clock = lambda: self.now
        definition, _, source = await self.rotation("bob")
        access = await self.worker(partial(host.connected.authority.capture, self.actors["alice"]))
        await host.runtime.initialize()
        gate = host.runtime.gate(UUID(BOARD))
        await gate.acquire()
        waiting = asyncio.Event()
        start = host.runtime.start

        async def observe(*args, **options):
            waiting.set()
            return await start(*args, **options)

        host.runtime.start = observe
        identity = str(uuid4())
        task = asyncio.create_task(host.start(access, BOARD, definition, "Refused", identity, live))
        try:
            await asyncio.wait_for(waiting.wait(), 2)
            await self.worker(
                partial(
                    self.execute,
                    "bob",
                    "set_privacy",
                    self.item_arguments(source) | {"private": True},
                )
            )
        finally:
            gate.release()
        with self.assertRaises(LibraryError):
            await task
        self.assertEqual(self.sends, [])
        self.assertIsNone(await host.call(host.store.original, UUID(identity)))
