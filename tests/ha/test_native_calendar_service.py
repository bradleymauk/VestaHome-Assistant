"""Registered native calendar service; isolated Linux HA only, no live devices.

Synthetic target discovery and scoped schedule reads are the data boundaries.
The SQL cases restore the real schedule reader over a disposable ledger.
HA services/entities, authority, retained worker and production projection stay real.
"""

import json
import threading
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import entity_registry
from homeassistant.util import dt as dt_util

from custom_components.vestahome.const import DOMAIN
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.scheduling import default_quiet
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.native_status import owner as status_owner
from tests.ha.test_playground import playground as playground


@pytest.fixture
async def native_calendar(hass, playground, monkeypatch):
    directory = Path(hass.config.config_dir).resolve()
    assert directory.is_relative_to(Path(__file__).resolve().parents[2] / "artifacts/ha-tests")
    library = hass.data[DATA_KEY]
    assert library.connected_library is not None
    # Drain startup reads before changing discovery. A late first refresh must
    # not race a calendar request or capture the fixture's replacement bindings.
    await hass.async_block_till_done()
    status = status_owner(hass, playground)
    await status.async_refresh()
    assert status.last_update_success
    target = str(uuid4())
    binding = NS(available=(), native={})
    virtual = NS(identity=target, native=playground.entry_id)
    state = NS(rows=[], workers=[], target=target)
    loop_thread = threading.get_ident()

    def read_active_targets(targets):
        assert threading.get_ident() != loop_thread
        assert targets == {target: virtual.native}
        state.workers.append(threading.get_ident())
        return dict(
            state="ready",
            connected=dict(collection=library.service._startup_collection),
            entries=state.rows,
        )

    forbidden = AsyncMock(side_effect=AssertionError("Calendar reads must not publish or refresh."))
    with monkeypatch.context() as changes:
        changes.setattr(library, "connected_schedules", NS(bindings=lambda: binding))
        changes.setattr(library, "assistant_playground", lambda: virtual, raising=False)
        changes.setattr(library.service._schedules, "read_active_targets", read_active_targets)
        changes.setattr(playground.runtime_data, "async_publish", forbidden)
        changes.setattr(playground.runtime_data, "async_request_refresh", forbidden)
        registry = entity_registry.async_get(hass)
        state.entity_id = registry.async_get_entity_id(
            "calendar", DOMAIN, f"{playground.entry_id}_schedule"
        )
        assert state.entity_id is not None
        await hass.async_block_till_done()
        assert hass.states.get(state.entity_id).state != "unavailable"
        yield state
        forbidden.assert_not_awaited()


def row(target, **changes):
    return (
        dict(
            id=str(uuid4()),
            target_id=target,
            local="2030-01-01T12:00",
            zone="UTC",
            repeat="once",
            state="active",
        )
        | changes
    )


async def events(hass, entity_id, start, end, *, user_id=None):
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        dict(entity_id=entity_id, start_date_time=start.isoformat(), end_date_time=end.isoformat()),
        blocking=True,
        return_response=True,
        context=Context(user_id=user_id),
    )
    assert set(result) == {entity_id}
    return result[entity_id]["events"]


async def test_calendar_service_enforces_real_ha_entity_permissions(hass, native_calendar):
    state = native_calendar
    state.rows[:] = [row(state.target)]
    start = datetime(2030, 1, 1, tzinfo=UTC)
    admin = hass.data["vestahome_test_principals"][True][0]
    viewer = hass.data["vestahome_test_principals"][False][0]
    with pytest.raises(Unauthorized):
        await events(hass, state.entity_id, start, start + timedelta(days=1), user_id=viewer.id)
    assert not state.workers
    result = await events(hass, state.entity_id, start, start + timedelta(days=1), user_id=admin.id)
    assert len(result) == 1 and len(state.workers) == 1


async def test_registered_calendar_shows_scheduler_and_filters_terminal_and_other_target(
    hass, native_calendar
):
    state = native_calendar
    public = row(
        state.target,
        ownership=dict(private=False, creator=None),
        repeat="weekly",
        message={"kind": "rotation"},
    )
    private = row(
        state.target,
        ownership=dict(private=True, creator="vestahome_assistant"),
        local="2030-01-01T13:00",
        repeat="daily",
        message={"kind": "rotation"},
    )
    other = row(str(uuid4()))
    terminal = row(state.target, state="missed")
    state.rows[:] = [public, private, other, terminal]
    start = datetime(2030, 1, 1, tzinfo=UTC)
    before = await events(hass, state.entity_id, start, start + timedelta(days=1))
    assert len(before) == 2
    assert before[0]["summary"] == "Scheduled board publication"
    assert dt_util.parse_datetime(before[0]["start"]) == start + timedelta(hours=12)
    assert dt_util.parse_datetime(before[0]["end"]) == start + timedelta(hours=12, minutes=1)
    description = "Target board: Playground Assistant\nScheduled by: VestaHome Assistant"
    assert before[0]["description"] == description + "\nRepeats: Weekly\nPublication type: Rotation"
    assert before[1]["summary"] == "Private scheduled publication"
    assert before[1]["description"] == "Target board: Playground Assistant\nRepeats: Daily"
    wire = json.dumps(before)
    assert all(value["id"] not in wire for value in (other, terminal))
    assert "ownership" not in wire and "target_id" not in wire
    registry = entity_registry.async_get(hass)
    prior = registry.async_get(state.entity_id)
    renamed = state.entity_id + "_review"
    registry.async_update_entity(state.entity_id, new_entity_id=renamed)
    await hass.async_block_till_done()
    assert registry.async_get(renamed).device_id == prior.device_id
    assert await events(hass, renamed, start, start + timedelta(days=1)) == before
    assert len(state.workers) == 2
    assert (
        await events(hass, renamed, start + timedelta(hours=11), start + timedelta(hours=12)) == []
    )
    assert (
        await events(
            hass, renamed, start + timedelta(hours=12, minutes=1), start + timedelta(hours=13)
        )
        == []
    )


@pytest.mark.parametrize(
    ("local", "start", "expected"),
    [
        (
            "2026-03-07T02:30",
            datetime(2026, 3, 7, tzinfo=UTC),
            [datetime(2026, 3, 7, 7, 30, tzinfo=UTC), datetime(2026, 3, 9, 6, 30, tzinfo=UTC)],
        ),
        (
            "2026-10-31T01:30",
            datetime(2026, 10, 31, tzinfo=UTC),
            [
                datetime(2026, 10, 31, 5, 30, tzinfo=UTC),
                datetime(2026, 11, 1, 5, 30, tzinfo=UTC),
                datetime(2026, 11, 2, 6, 30, tzinfo=UTC),
            ],
        ),
    ],
)
async def test_registered_calendar_uses_scheduler_gap_and_first_fold_policy(
    hass, native_calendar, local, start, expected
):
    state = native_calendar
    state.rows[:] = [row(state.target, local=local, zone="America/New_York", repeat="daily")]
    result = await events(hass, state.entity_id, start, start + timedelta(days=3))
    assert [dt_util.parse_datetime(value["start"]) for value in result] == expected
    assert all(
        dt_util.parse_datetime(value["end"]) - dt_util.parse_datetime(value["start"])
        == timedelta(minutes=1)
        for value in result
    )


async def test_registered_calendar_rejects_large_range_and_write_service(hass, native_calendar):
    state = native_calendar
    state.rows[:] = [row(state.target)]
    start = datetime(2030, 1, 1, tzinfo=UTC)
    with pytest.raises(HomeAssistantError) as failure:
        await events(hass, state.entity_id, start, start + timedelta(days=367))
    assert failure.value.translation_key == "schedule_calendar_unavailable"
    count = len(state.workers)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "calendar",
            "create_event",
            dict(
                entity_id=state.entity_id,
                summary="Synthetic disallowed write",
                start_date_time=start.isoformat(),
                end_date_time=(start + timedelta(hours=1)).isoformat(),
            ),
            blocking=True,
        )
    assert len(state.workers) == count
    assert hass.states.get(state.entity_id).attributes["supported_features"] == 0
    assert len(await events(hass, state.entity_id, start, start + timedelta(days=1))) == 1


@pytest.fixture
async def sql_calendar(hass, native_calendar, monkeypatch):
    """Replace only the prior data seam with the real disposable schedule ledger.

    Trusted fixture seeding is not native mutation-admission coverage. The actual
    service, entity, authority, retained worker, SQL validation and projection are
    composed here; target discovery remains the fixture's synthetic boundary.
    """
    library = hass.data[DATA_KEY]
    store = library.service._schedules
    assert store.path.resolve().is_relative_to(Path(hass.config.config_dir).resolve())
    monkeypatch.setattr(
        store, "read_active_targets", type(store).read_active_targets.__get__(store)
    )

    def seed():
        def populate(value):
            # Installed Note setup already registered the shared ledger. Bind
            # that empty ledger in place before adding connected occurrences.
            assert "connected" not in value and not value["entries"] and not value["receipts"]
            value["connected"] = dict(
                collection=library.service._startup_collection,
                executor=str(uuid4()),
                zone="UTC",
            )
            value["quiet"] = default_quiet()
            for private, local in ((False, "2030-01-01T12:00"), (True, "2030-01-01T13:00")):
                identity = str(uuid4())
                value["entries"].append(
                    dict(
                        id=identity,
                        series_id=identity,
                        revision=1,
                        target_id=native_calendar.target,
                        local=local,
                        repeat="once",
                        message=json.loads(LogicalMessage.blank().to_json()),
                        options={},
                        zone="UTC",
                        state="active",
                        reason="",
                        claim=None,
                        ownership=dict(
                            group=str(uuid4()),
                            creator=None,
                            authorized_by=None,
                            private=private,
                            approval=None,
                        ),
                    )
                )
            value["generation"] += 1

        store._run(populate, write=True)
        return store.snapshot()

    before = await library.service._read(seed)
    return NS(state=native_calendar, library=library, store=store, before=before)


async def test_registered_calendar_composes_real_sql_privacy_and_retains_ledger(hass, sql_calendar):
    fixture = sql_calendar
    start = datetime(2030, 1, 1, tzinfo=UTC)
    result = await events(hass, fixture.state.entity_id, start, start + timedelta(days=1))
    assert len(result) == 2
    assert dt_util.parse_datetime(result[0]["start"]) == start + timedelta(hours=12)
    assert result[1]["summary"] == "Private scheduled publication"
    assert result[1]["description"] == "Target board: Playground Assistant"
    assert "message" not in json.dumps(result)
    assert await fixture.library.service._read(fixture.store.snapshot) == fixture.before
    assert not fixture.library.service._gateway_fences


async def test_registered_calendar_corrupt_sql_is_refused_without_repair(hass, sql_calendar):
    fixture = sql_calendar

    def damage():
        with closing(fixture.store._connect(readonly=False)) as connection:
            connection.execute("UPDATE schedule_state SET digest=?", ("0" * 64,))
            return connection.execute("SELECT payload,digest FROM schedule_state").fetchone()

    damaged = await fixture.library.service._read(damage)
    start = datetime(2030, 1, 1, tzinfo=UTC)
    with pytest.raises(HomeAssistantError) as failure:
        await events(hass, fixture.state.entity_id, start, start + timedelta(days=1))
    assert failure.value.translation_key == "schedule_calendar_unavailable"

    def raw():
        with closing(fixture.store._connect(readonly=True)) as connection:
            return connection.execute("SELECT payload,digest FROM schedule_state").fetchone()

    assert await fixture.library.service._read(raw) == damaged
    assert fixture.library.service.state == "ready"
