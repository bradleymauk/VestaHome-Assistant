"""Native projection work stays bounded/coherent without authority reuse."""

import asyncio
import json
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from uuid import UUID, uuid4

from custom_components.vestahome import native_catalogue, rotation_records
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import SavedRotation
from custom_components.vestahome.library_metadata_pages import bounded_page
from custom_components.vestahome.native_projection import (
    next_scheduled_publication,
    schedule_statuses,
)
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_connected_library import ConnectedLibraryFixture, Fence
from tests.test_schedule_authority import production_body

ROOT = Path(__file__).parents[1] / "custom_components/vestahome"


class NativeCatalogueTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_native_rotation_choices_walk_real_product_cursors_with_a_fixed_budget(self):
        access = self.authority.capture(self.actors["alice"])
        expected = {"Flagship": [], "Note": []}
        pages = []
        worker = self.enterContext(ThreadPoolExecutor(max_workers=1))

        def insert(catalog):
            for prefix, (product, frame) in enumerate(
                (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())), 1
            ):
                definition = BoardRotation(
                    tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2)),
                    product=product,
                )
                for index in range(len(expected[product]), size):
                    row = SavedRotation(
                        str(UUID(int=10000 * prefix + index)),
                        f"{product} {index}",
                        definition,
                        owner_group=access.principal.group,
                        private=index % 10 == 1,
                        revision=1,
                    )
                    rotation_records.write(catalog.records, row, creator="alice", lineage=row.id)
                    expected[product].append(row)

        async def request(actor, payload, check):
            check()
            op = json.loads(payload)["op"]
            response = worker.submit(
                dispatch, self.repository, self.authority, actor, payload, Fence()
            ).result(timeout=5)
            data = json.loads(response)
            if op == "policy":
                data["result"]["note_library_version"] = 1
            elif op == "rotation_items":
                pages.append(len(data["result"]["entries"]))
                if stale and len(pages) == 2:
                    data["result"]["generation"] = "0"
            return json.dumps(data)

        library = NS(connected_library=NS(request=request), _stop_task=None)
        hass = NS(data={"vestahome_library": library})
        stale = False
        with asyncio.Runner(loop_factory=SocketFreeTestLoop) as runner:
            for size in (65, 513):
                self.repository._transaction(
                    insert, write=True, access=access, before_commit=access.check
                )
                pages.clear()
                boards, rotations = runner.run(native_catalogue.choices(hass))
                self.assertFalse(boards)
                self.assertEqual(pages, ([64, 1] if size == 65 else [64] * 8) * 2)
                self.assertEqual(
                    rotations,
                    [
                        dict(value=row.id, label=row.name + (" (Note)" if kind == "Note" else ""))
                        for kind, rows in expected.items()
                        for row in rows[:512]
                        if not row.private
                    ],
                )

            def short(rows, project, limit, **_kwargs):
                return bounded_page(rows, project, limit, page_bytes=3000)

            pages.clear()
            with patch("custom_components.vestahome.rotation_queries.bounded_page", short):
                _, rotations = runner.run(native_catalogue.choices(hass))
            self.assertEqual(len(pages), 16)
            self.assertTrue(all(0 < count < 64 for count in pages))
            self.assertEqual(
                [option["value"] for option in rotations],
                [
                    row.id
                    for rows, counts in zip(expected.values(), (pages[:8], pages[8:]), strict=True)
                    for row in rows[: sum(counts)]
                    if not row.private
                ],
            )
            stale = True
            pages.clear()
            with self.assertRaisesRegex(ValueError, "catalogue changed"):
                runner.run(native_catalogue.choices(hass))


class NativeEfficiencyTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def test_one_pass_matches_each_individual_status_for_current_targets(self):
        now = datetime(2026, 11, 25, tzinfo=UTC)
        rows = [
            dict(
                target_id=str(index % 4),
                state="active" if index % 3 else "missed",
                local=(now + timedelta(minutes=index))
                .replace(tzinfo=None)
                .isoformat(timespec="minutes"),
                zone="UTC",
            )
            for index in range(200)
        ]
        targets = {"0": "first", "1": "second", "2": "first"}
        projected = schedule_statuses(rows, targets, now)
        for native in ("first", "second", "unbound"):
            self.assertEqual(
                projected.get(native, (None, False, None))[0],
                next_scheduled_publication(rows, targets, native, now),
            )

    async def test_selector_timer_cannot_overlap_or_publish_after_stop(self):
        entered, release = asyncio.Event(), asyncio.Event()
        tasks, schemas, intervals, stops = [], [], [], []
        calls = 0

        async def choices(_hass, _cache):
            nonlocal calls
            calls += 1
            entered.set()
            await release.wait()
            return [], []

        def track(_hass, callback, _interval):
            intervals.append(callback)
            return lambda: None

        hass = NS(
            bus=NS(async_listen_once=lambda _kind, callback: stops.append(callback)),
            async_create_background_task=lambda coroutine, _name: tasks.append(
                asyncio.create_task(coroutine)
            ),
        )
        namespace = dict(
            choices=choices,
            timedelta=timedelta,
            DOMAIN="vestahome",
            _SelectorCache=native_catalogue._SelectorCache,
        )
        setup = production_body(ROOT / "native_catalogue.py", "setup", namespace)
        modules = {
            "homeassistant.const": NS(EVENT_HOMEASSISTANT_STOP="stop"),
            "homeassistant.helpers.event": NS(async_track_time_interval=track),
            "homeassistant.helpers.service": NS(
                async_set_service_schema=lambda *args: schemas.append(args)
            ),
        }
        with patch.dict(sys.modules, modules):
            setup(hass)
            await entered.wait()
            await intervals[0]()
            self.assertEqual(calls, 1)
            stops[0](None)
            release.set()
            await tasks[0]
            self.assertEqual(schemas, [])
            await intervals[0]()
            self.assertEqual(calls, 1)

    async def test_selector_capacity_is_disclosed_and_later_refresh_remains_fresh(self):
        tasks, schemas, intervals = [], [], []
        calls = 0

        async def choices(_hass, _cache):
            nonlocal calls
            calls += 1
            return [dict(value=str(calls), label="Synthetic")], []

        def track(_hass, callback, _interval):
            intervals.append(callback)
            return lambda: None

        hass = NS(
            bus=NS(async_listen_once=lambda *_args: None),
            async_create_background_task=lambda coroutine, _name: tasks.append(
                asyncio.create_task(coroutine)
            ),
        )
        setup = production_body(
            ROOT / "native_catalogue.py",
            "setup",
            dict(
                choices=choices,
                timedelta=timedelta,
                DOMAIN="vestahome",
                _SelectorCache=native_catalogue._SelectorCache,
            ),
        )
        with patch.dict(
            sys.modules,
            {
                "homeassistant.const": NS(EVENT_HOMEASSISTANT_STOP="stop"),
                "homeassistant.helpers.event": NS(async_track_time_interval=track),
                "homeassistant.helpers.service": NS(
                    async_set_service_schema=lambda *args: schemas.append(args[-1])
                ),
            },
        ):
            setup(hass)
            await tasks[0]
            await intervals[0]()
        self.assertEqual(calls, 2)
        field = schemas[-2]["fields"]["saved_board_id"]
        self.assertIn("512", field["description"])
        self.assertEqual(field["selector"]["select"]["options"][0]["value"], "2")

    async def test_selector_reuses_labels_only_after_current_policy_read(self):
        library = NS(connected_library=object(), _stop_task=None)
        hass = NS(data={"vestahome_library": library})
        cache = native_catalogue._SelectorCache()
        policy = dict(collection="catalogue", generation="1", policy_revision="1")
        calls = []

        async def request(_connected, _actor, check, op, **_fields):
            check()
            calls.append(op)
            if op == "policy":
                return dict(policy)
            cursor = "next" if op == "rotation_items" else "next_cursor"
            return dict(generation=policy["generation"], entries=[], **{cursor: None})

        with patch.object(native_catalogue, "request", request):
            initial = await native_catalogue.choices(hass, cache)
            self.assertEqual(calls, ["policy", "items", "rotation_items", "policy"])
            calls.clear()
            self.assertIs(await native_catalogue.choices(hass, cache), initial)
            self.assertEqual(calls, ["policy"])
            policy["policy_revision"] = "2"
            calls.clear()
            self.assertIsNot(await native_catalogue.choices(hass, cache), initial)
            self.assertEqual(calls, ["policy", "items", "rotation_items", "policy"])
            library.connected_library = object()
            calls.clear()
            await native_catalogue.choices(hass, cache)
            self.assertEqual(calls, ["policy", "items", "rotation_items", "policy"])
