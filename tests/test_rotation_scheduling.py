"""Actual typed schedule carrier, ledger, runtime and Assistant ownership."""

import json
import unittest
from datetime import timedelta
from functools import partial
from unittest.mock import Mock, call, patch
from uuid import uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.rotation_execution import RunStatus
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.publication_author import ASSISTANT_ACTOR, assistant_group
from tests import test_connected_rotation_host as fixture
from tests.rotation_evidence import recent_runs
from tests.test_connected_library import ConnectedLibraryFixture
from tests.test_scheduling import definition, request
from tests.test_shared_settings import BOARD


class RotationSchedulingTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    # Reuse the real authority and worker fixture without discovering its
    # standalone Rotation tests again under Schedule.
    loop_factory = fixture.ConnectedRotationTests.loop_factory
    asyncSetUp = fixture.ConnectedRotationTests.asyncSetUp
    worker = fixture.ConnectedRotationTests.worker
    send = fixture.ConnectedRotationTests.send
    rotation = fixture.ConnectedRotationTests.rotation

    async def test_color_field_schedule_is_refused_before_installing_a_job(self):
        from uuid import UUID

        from custom_components.vestahome.domain.connected_access import COLOR_FIELD
        from custom_components.vestahome.domain.message import LogicalMessage

        _, _, change = await self.add_rotation()
        current = await self.send("alice", "schedules")
        change.update(id=str(uuid4()), request_id=str(uuid4()), generation=current["generation"])
        invalid = BoardRotation(
            tuple(
                RotationEntry(uuid4(), UUID(COLOR_FIELD), LogicalMessage.blank()) for _ in range(2)
            )
        )
        change["definition"]["message"] = encode(invalid)
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule"):
            await self.send(
                "alice", "schedule_rotation_change", change=change, private=True, confirmed=False
            )
        after = await self.send("alice", "schedules")
        self.assertEqual(after["generation"], current["generation"])
        self.assertEqual(len(after["entries"]), len(current["entries"]))
        self.assertEqual(self.sends, [])

    async def test_long_history_pages_repeat_occurrences_without_payload_growth_or_replay(self):
        from dataclasses import replace

        from custom_components.vestahome.domain.rotation_execution import SlotOutcome
        from custom_components.vestahome.domain.rotations import RotationTiming

        definition, access, _ = await self.rotation()
        definition = replace(definition, timing=RotationTiming(5, 240))
        run = await self.library.connected_rotations.start(
            access, BOARD, definition, "Synthetic", str(uuid4()), lambda: None
        )
        store = self.library.connected_rotations.store
        for slot in range(1, 48):
            await self.library.connected_rotations.call(store.claim, run.id, slot * 5 * 600_000_000)
            await self.library.connected_rotations.call(
                store.settle, run.id, slot, SlotOutcome.PUBLISHED
            )
        run = await self.library.connected_rotations.call(store.original, run.id)
        identities = []
        for cursor in (0, 16, 32):
            point = await self.send(
                "alice",
                "rotation_history_get",
                collection=self.snapshot["collection"],
                identity=str(run.id),
                revision=str(run.revision),
                cursor=cursor,
            )
            self.assertLess(len(json.dumps(point).encode()), 262144)
            self.assertEqual(len(point["definition"]["entries"]), 16)
            identities.extend(entry["id"] for entry in point["definition"]["entries"])
        self.assertEqual(len(set(identities)), 48)
        self.assertEqual(len(self.sends), 1)
        self.assertEqual(replace(run, slots=()).definition, run.definition)

    async def test_history_contains_only_acknowledged_slots_and_retains_original_author(self):
        self.library.service._history = self.store.history
        definition, access, _ = await self.rotation()
        definition = BoardRotation(
            (
                *definition.entries,
                RotationEntry(
                    uuid4(), definition.entries[0].board_id, definition.entries[0].message
                ),
            )
        )
        run = await self.library.connected_rotations.start(
            access, BOARD, definition, "Synthetic", str(uuid4()), lambda: None
        )
        page = await self.send("alice", "history_list", collection=self.snapshot["collection"])
        self.assertEqual(len(page["entries"]), 1)
        self.assertEqual(page["entries"][0]["kind"], "rotation")
        self.assertEqual(page["entries"][0]["id"], str(run.id))
        point = await self.send(
            "alice",
            "rotation_history_get",
            collection=self.snapshot["collection"],
            identity=str(run.id),
            revision=page["entries"][0]["rotation_revision"],
        )
        self.assertEqual(len(point["definition"]["entries"]), 1)
        self.assertEqual(len(point["slots"]), 1)
        self.assertEqual(
            point["definition"]["entries"][0]["message"],
            json.loads(definition.entries[0].message.to_json()),
        )

    async def merge_rotation(self):
        self.library.connected_rotations.clock = lambda: self.now
        collection = self.snapshot["collection"]
        source, identity = str(uuid4()), str(uuid4())
        board = await self.send(
            "alice",
            "merge_metadata_apply",
            collection=collection,
            source=source,
            kind="board",
            identity=identity,
            operation=str(uuid4()),
            entry=dict(
                name="Incoming rotation board",
                category="Saved",
                category_origin=None,
                captured_utc="2026-10-01T12:00:00.0000000Z",
                deleted=False,
                deleted_utc=None,
                creator="self",
                message=self.message,
                tags=[],
            ),
        )
        from uuid import UUID

        from custom_components.vestahome.domain.message import LogicalMessage

        content = encode(
            BoardRotation(
                tuple(
                    RotationEntry(uuid4(), UUID(identity), LogicalMessage.blank()) for _ in range(2)
                )
            )
        )
        context = await self.send("alice", "merge_schedule_prepare", collection=collection)
        operation = str(uuid4())
        request = dict(
            collection=collection,
            source=source,
            kind="schedule",
            identity=str(uuid4()),
            operation=operation,
            entry=dict(
                name="Imported rotation",
                target=BOARD,
                local=(self.now + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M"),
                repeat="once",
                message=content,
                missed=False,
                store=context["store_id"],
                executor=context["executor"],
                zone=context["time_zone"],
                fence=operation,
            ),
        )
        with patch("custom_components.vestahome.owned_merge_schedule.datetime") as clock:
            clock.now.return_value = self.now
            receipt = await self.send("alice", "merge_metadata_apply", **request)
        imported = next(
            row
            for row in (await self.worker(self.store.snapshot))["entries"]
            if row["id"] == receipt["canonical"]
        )
        self.assertEqual("active", imported["state"])
        self.assertTrue(imported["ownership"]["private"])
        original = {
            key: request[key] for key in ("collection", "source", "kind", "identity", "operation")
        }
        # Establish the running executor before the due instant. A cold first
        # tick after due is intentionally Missed under the startup no-replay rule.
        await self.library.scheduler.tick()
        self.assertEqual([], self.sends)
        return receipt, original, board["canonical"]

    async def test_auto_import_runs_through_actual_scheduler_and_retains_original_publisher(self):
        receipt, original, _ = await self.merge_rotation()
        self.assertEqual([], self.sends)
        self.assertEqual(receipt, await self.send("alice", "merge_metadata_original", **original))
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual(1, len(self.sends))
        runs = await self.library.connected_rotations.call(
            recent_runs, self.library.connected_rotations.store, 100
        )
        self.assertEqual(1, len(runs))
        from custom_components.vestahome.publication_author import computer_actor

        self.assertEqual(computer_actor("alice"), runs[0].publisher)
        self.assertEqual(receipt, await self.send("alice", "merge_metadata_original", **original))
        await self.library.scheduler.tick()
        self.assertEqual(1, len(self.sends))

    async def test_auto_import_source_deletion_becomes_missed_before_dispatch(self):
        receipt, _, canonical = await self.merge_rotation()

        def remove():
            item = self.request("alice", "get", identity=canonical)
            self.execute("alice", "delete", self.item_arguments(item))

        await self.worker(remove)
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual([], self.sends)
        row = next(
            row
            for row in (await self.worker(self.store.snapshot))["entries"]
            if row["id"] == receipt["canonical"]
        )
        self.assertEqual("missed", row["state"])
        self.assertEqual("rotation_empty", row["reason"])

    async def test_auto_import_due_during_foreign_rotation_does_not_override_it(self):
        receipt, _, _ = await self.merge_rotation()
        definition, access, _ = await self.rotation("bob")
        run = await self.library.connected_rotations.start(
            access, BOARD, definition, "Other rotation", str(uuid4()), lambda: None
        )
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual(1, len(self.sends))
        row = next(
            row
            for row in (await self.worker(self.store.snapshot))["entries"]
            if row["id"] == receipt["canonical"]
        )
        self.assertEqual("missed", row["state"])
        current = await self.library.connected_rotations.call(
            self.library.connected_rotations.store.original, run.id
        )
        self.assertEqual(run.id, current.id)

    async def test_auto_import_uncertain_member_never_replays_on_tick_or_original_lookup(self):
        receipt, original, _ = await self.merge_rotation()
        self.uncertain = True
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual(1, len(self.sends))
        self.assertEqual(receipt, await self.send("alice", "merge_metadata_original", **original))
        await self.library.scheduler.tick()
        self.assertEqual(1, len(self.sends))

    async def add_rotation(
        self,
        actor="alice",
        private_source=False,
        mixed=False,
        *,
        local=None,
        confirmed=False,
        private=True,
    ):
        self.library.connected_rotations.clock = lambda: self.now
        definition, _, _ = await self.rotation(actor, private=private_source)
        if mixed:
            other, _, _ = await self.rotation(actor)
            first = definition.entries[0]
            definition = BoardRotation(
                (first, other.entries[0], RotationEntry(uuid4(), first.board_id, first.message))
            )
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
                local=local or (self.now + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M"),
                repeat="once",
                message=encode(definition),
                options={},
            ),
        )
        page = await self.send(
            actor, "schedule_rotation_change", change=change, private=private, confirmed=confirmed
        )
        await self.library.scheduler.tick()
        return identity, page, change

    async def test_public_rotation_schedule_is_visible_and_tightened_board_stops_dispatch(self):
        identity, page, change = await self.add_rotation(private=False)
        self.assertFalse(page["entries"][0]["private"])
        peer = await self.send("admin", "schedules")
        self.assertFalse(peer["entries"][0]["redacted"])
        point = await self.send(
            "admin", "schedule_rotation_get", id=identity, generation=peer["generation"]
        )
        self.assertEqual(point["entry"]["message"], change["definition"]["message"])

        def tighten():
            source = change["definition"]["message"]["definition"]["entries"][0]["board"]
            item = self.request("alice", "get", identity=source)
            self.execute("alice", "set_privacy", self.item_arguments(item) | {"private": True})

        await self.worker(tighten)
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])

    async def test_private_source_rejects_public_schedule_before_commit(self):
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.add_rotation(private_source=True, private=False)
        self.assertEqual((await self.send("alice", "schedules"))["entries"], [])

    async def test_public_assistant_schedule_is_visible_to_linked_groups_and_runs_once(self):
        _, page, _ = await self.add_rotation("controller", private=False)
        self.assertFalse(page["entries"][0]["private"])
        row = (await self.send("alice", "schedules"))["entries"][0]
        self.assertFalse(row["redacted"])
        self.assertEqual(row["author"], "VestaHome Assistant")
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_private_next_source_cannot_be_replaced_by_a_public_sibling_on_tick(self):
        from custom_components.vestahome.domain.rotations import TICKS_PER_MINUTE

        elapsed = [0]
        self.library.connected_rotations.runtime.clock = lambda: elapsed[0]
        _, _, change = await self.add_rotation(private=False, mixed=True)
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

        def tighten():
            source = change["definition"]["message"]["definition"]["entries"][1]["board"]
            item = self.request("alice", "get", identity=source)
            self.execute("alice", "set_privacy", self.item_arguments(item) | {"private": True})

        await self.worker(tighten)
        self.now += timedelta(minutes=5)
        elapsed[0] = 5 * TICKS_PER_MINUTE
        await self.library.scheduler.tick()
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_optional_private_rotation_retains_its_floor_and_only_exposes_timing(self):
        _, page, change = await self.add_rotation(private=True)
        for actor in ("admin", "controller"):
            row = (await self.send(actor, "schedules"))["entries"][0]
            self.assertTrue(row["redacted"])
            self.assertEqual(row["local"], change["definition"]["local"])
            self.assertFalse({"message", "frame_fingerprint", "content_kind"}.intersection(row))
            for key in ("author", "author_accent", "creator_computer"):
                self.assertIsNone(row[key])
        change.update(
            op="edit",
            request_id=str(uuid4()),
            generation=page["generation"],
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send(
                "alice", "schedule_rotation_change", change=change, private=False, confirmed=False
            )

    async def test_schedule_quiet_hours_approval_admits_only_the_initial_rotation_slot(self):
        from custom_components.vestahome.domain.rotation_execution import SlotOutcome
        from custom_components.vestahome.domain.rotations import TICKS_PER_MINUTE
        from tests import test_connected_scheduling as fixture

        await fixture.ConnectedScheduleTests.enable_quiet(self)
        host = self.library.connected_rotations
        elapsed = [0]
        host.runtime.clock = lambda: elapsed[0]
        _, page, change = await self.add_rotation("admin", confirmed=True)
        self.assertTrue(page["entries"][0]["quiet_approved"])
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        (run,) = await host.call(recent_runs, host.store, 100)
        self.assertEqual(run.last.outcome, SlotOutcome.PUBLISHED)
        self.assertEqual(len(self.sends), 1)

        self.now += timedelta(minutes=5)
        elapsed[0] = 5 * TICKS_PER_MINUTE
        await self.library.scheduler.tick()
        original = await self.send(
            "admin",
            "rotation_publish_original",
            collection=self.library.service._startup_collection,
            operation=str(run.id),
        )
        self.assertEqual((original["state"], original["acknowledged_slots"]), ("blocked", 1))
        schedule = await self.send(
            "admin",
            "schedule_original",
            store_id=change["store_id"],
            operation=change["request_id"],
        )
        self.assertEqual(schedule["outcome"], "committed")
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_retirement_prunes_all_pending_occurrences_and_restore_cannot_reenroll(self):
        identity, _, change = await self.add_rotation(mixed=True)
        sources = change["definition"]["message"]["definition"]["entries"]
        source = sources[0]["board"]

        def remove():
            item = self.request("alice", "get", identity=source)
            self.execute("alice", "delete", self.item_arguments(item))
            return self.request("alice", "get", identity=source)

        deleted = await self.worker(remove)
        page = await self.send("alice", "schedules")
        point = await self.send(
            "alice", "schedule_rotation_get", id=identity, generation=page["generation"]
        )
        self.assertEqual(
            [row["board"] for row in point["entry"]["message"]["definition"]["entries"]],
            [sources[1]["board"]],
        )
        await self.worker(partial(self.execute, "alice", "restore", self.item_arguments(deleted)))
        await self.library.connected_schedules.reconcile_pending()
        restored = await self.worker(self.store.snapshot)
        self.assertEqual(len(restored["entries"][0]["message"]["definition"]["entries"]), 1)
        self.assertEqual(restored["entries"][0]["reason"], "rotation_minimum")
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 0)

    async def test_empty_pending_rotation_is_retained_without_a_send_or_automatic_reactivation(
        self,
    ):
        identity, _, change = await self.add_rotation()
        source = change["definition"]["message"]["definition"]["entries"][0]["board"]

        def remove():
            item = self.request("alice", "get", identity=source)
            self.execute("alice", "delete", self.item_arguments(item))

        await self.worker(remove)
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        row = next(
            row
            for row in (await self.worker(self.store.snapshot))["entries"]
            if row["id"] == identity
        )
        self.assertEqual((row["state"], row["reason"]), ("missed", "rotation_empty"))
        self.assertEqual(row["message"]["definition"]["entries"], [])
        self.assertEqual(self.sends, [])

    async def test_empty_source_retirement_obeys_existing_missed_capacity_without_blocking_the_ledger(
        self,
    ):
        identity, _, change = await self.add_rotation()
        source = change["definition"]["message"]["definition"]["entries"][0]["board"]

        def seed_and_delete():
            def seed(state):
                template = state["entries"][0]
                for _ in range(100):
                    state["entries"].append(
                        {
                            **template,
                            "id": str(uuid4()),
                            "series_id": str(uuid4()),
                            "local": (self.now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
                            "state": "missed",
                            "reason": "late",
                        }
                    )
                state["generation"] += 1

            self.store._run(seed, write=True)
            item = self.request("alice", "get", identity=source)
            self.execute("alice", "delete", self.item_arguments(item))

        await self.worker(seed_and_delete)
        await self.library.connected_schedules.reconcile_pending()
        state = await self.worker(self.store.snapshot)
        self.assertEqual(len(state["entries"]), 100)
        row = next(row for row in state["entries"] if row["id"] == identity)
        self.assertEqual(row["reason"], "rotation_empty")
        self.assertEqual(self.sends, [])

    async def test_rotation_schedule_uses_saver_captured_before_overwrite(self):
        from custom_components.vestahome.publication_author import computer_actor

        identity, _, change = await self.add_rotation()
        board_id = change["definition"]["message"]["definition"]["entries"][0]["board"]

        def overwrite():
            source = self.request("alice", "get", identity=board_id)
            self.execute(
                "controller",
                "overwrite",
                self.item_arguments(source) | {"message": self.message},
                confirmed=True,
            )
            return source

        source = await self.worker(overwrite)
        state = await self.worker(self.store.snapshot)
        row = next(item for item in state["entries"] if item["id"] == identity)
        self.assertEqual(
            set(tuple(value) for value in row["rotation_savers"].values()),
            {(computer_actor("alice"), source["captured_utc"])},
        )
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)
        host = self.library.connected_rotations
        run = (await host.call(recent_runs, host.store, 1))[0]
        actors = await host.call(
            host.transaction,
            lambda records: records.connection.execute(
                "SELECT DISTINCT actor,saved_utc FROM rotation_history_savers WHERE run=?",
                (str(run.id),),
            ).fetchall(),
        )
        self.assertEqual(actors, [(computer_actor("alice"), source["captured_utc"])])

    async def test_typed_schedule_is_private_and_executes_once_without_flattening(self):
        identity, page, change = await self.add_rotation(private_source=True)
        row = next(row for row in page["entries"] if row["id"] == identity)
        self.assertTrue(row["private"])
        self.assertEqual(row["content_kind"], "rotation")
        point = await self.send(
            "alice", "schedule_rotation_get", id=identity, generation=page["generation"]
        )
        self.assertEqual(point["entry"]["message"], change["definition"]["message"])
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_once_rotation_wins_when_a_daily_board_converges_on_its_target(self):
        first_due = self.now + timedelta(minutes=1)
        collision_due = first_due + timedelta(days=1)
        state = await self.worker(self.store.snapshot)
        await self.send(
            "alice",
            "schedule_change",
            change=request(
                state,
                id=str(uuid4()),
                definition=definition(
                    target=BOARD, local=first_due.strftime("%Y-%m-%dT%H:%M"), repeat="daily"
                ),
            ),
            private=False,
            confirmed=False,
        )
        await self.add_rotation(local=collision_due.strftime("%Y-%m-%dT%H:%M"))
        self.now = first_due
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)
        self.now = collision_due
        self.target.publication_events = Mock()
        await self.library.scheduler.tick()
        self.assertCountEqual(
            self.target.publication_events.notify.call_args_list,
            [
                call("schedule_skipped", source="schedule", reason="schedule_conflict"),
                call("rotation_started", source="rotation"),
            ],
        )
        rows = (await self.worker(self.store.snapshot))["entries"]
        missed = next(row for row in rows if row["state"] == "missed")
        self.assertEqual(missed["reason"], "schedule_conflict")
        self.assertEqual(missed["local"], collision_due.strftime("%Y-%m-%dT%H:%M"))
        self.assertEqual(len(self.sends), 2)
        host = self.library.connected_rotations
        self.assertEqual(len(await host.call(recent_runs, host.store, 1)), 1)

    async def test_assistant_schedule_has_fixed_private_owner_and_author(self):
        identity, page, _ = await self.add_rotation("controller")
        entry = next(
            row
            for row in (await self.worker(self.store.snapshot))["entries"]
            if row["id"] == identity
        )
        self.assertEqual(entry["ownership"]["group"], str(assistant_group(page["collection"])))
        self.assertEqual(entry["ownership"]["creator"], ASSISTANT_ACTOR)
        self.assertIsNone(entry["ownership"]["authorized_by"])
        self.assertEqual(page["entries"][0]["author"], "VestaHome Assistant")
        self.now += timedelta(minutes=5)
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_legacy_schedule_cannot_admit_rotation(self):
        _, _, change = await self.add_rotation()
        page = await self.send("alice", "schedules")
        change.update(id=str(uuid4()), request_id=str(uuid4()), generation=page["generation"])
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_request"):
            await self.send(
                "alice", "schedule_change", change=change, private=True, confirmed=False
            )

    async def test_claimed_rotation_does_not_reenroll_a_source_restored_before_run_admission(self):
        from uuid import UUID

        identity, _, change = await self.add_rotation(mixed=True)
        sources = change["definition"]["message"]["definition"]["entries"]
        retired = sources[0]["board"]
        runtime = self.library.scheduler
        original = runtime.start_rotation
        claims = []

        def retire_restore():
            item = self.request("alice", "get", identity=retired)
            self.execute("alice", "delete", self.item_arguments(item))
            deleted = self.request("alice", "get", identity=retired)
            self.execute("alice", "restore", self.item_arguments(deleted))

        async def pause(captured, definition, **options):
            claims.append(captured["claim"])
            await self.worker(retire_restore)
            return await original(captured, definition, **options)

        runtime.start_rotation = pause
        self.now += timedelta(minutes=5)
        await runtime.tick()
        self.assertEqual(len(claims), 1)
        host = self.library.connected_rotations
        run = await host.call(host.store.original, UUID(claims[0]))
        self.assertIsNone(run.last)
        self.assertEqual(run.status, RunStatus.INTERRUPTED)
        self.assertEqual(len(run.definition.entries), 3)
        self.assertEqual(len(self.sends), 0)
        self.assertEqual(
            {entry.board_id for entry in run.definition.entries},
            {UUID(retired), UUID(sources[1]["board"])},
        )
