"""Native projection work stays bounded/coherent without authority reuse."""

import asyncio
import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

from custom_components.vestahome import native_catalogue
from custom_components.vestahome.native_projection import (
    next_scheduled_publication,
    next_scheduled_publications,
)
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_schedule_authority import production_body

ROOT = Path(__file__).parents[1] / "custom_components/vestahome"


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
        projected = next_scheduled_publications(rows, targets, now)
        for native in ("first", "second", "unbound"):
            self.assertEqual(
                projected.get(native), next_scheduled_publication(rows, targets, native, now)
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
            return dict(generation=policy["generation"], entries=[], next_cursor=None)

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
