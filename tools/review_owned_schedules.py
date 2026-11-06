"""Synthetic participants/records over the real connected schedule host; no timer or sends."""

import json
from datetime import UTC, datetime, timedelta
from functools import partial
from types import SimpleNamespace
from uuid import uuid4

from custom_components.vestahome.board_provisioning_store import BoardProvisioningStore
from custom_components.vestahome.connected_board_settings import ConnectedBoardSettings
from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.shared_settings import SharedSettings
from custom_components.vestahome.gateway_shared_settings import SharedSettingsGateway
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore


class _PhysicalTarget:
    """Fake physical I/O for the review's explicitly physical shared profile.

    This is a transport seam, not a Playground binding or a separate executor.
    The runtime retains its standalone synthetic Playground for other reviews.
    """

    virtual = False

    def __init__(self, runtime):
        self.runtime = runtime

    @property
    def closed(self):
        return self.runtime.closed

    async def async_publish(self, message, *, admission=None, **options):
        return await self.runtime.async_publish(message, admission=admission, **options)


async def start(runtime, directory, *, uninitialized=False):
    library, current = runtime.library, runtime.owned_review.current
    controller = ServerActor(None, "synthetic-admin", "synthetic-browser", True)

    async def request(actor, op, **fields):
        response = await library.connected_library.request(
            actor, json.dumps(dict(version=2, op=op, **fields)), current
        )
        return json.loads(response)["result"]

    collection = (await request(controller, "policy"))["collection"]
    target = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    document = dict(
        version=2,
        coordinator="11111111-1111-4111-8111-111111111111",
        history="22222222-2222-4222-8222-222222222222",
        collection=collection,
        revision="1",
        boards=[
            dict(
                board=target,
                board_id="SYNTHETIC-BOARD",
                name="Synthetic shared board",
                location="Synthetic Living room",
                endpoint="http://192.0.2.1",
                device_type="Flagship",
                provider="Local",
                appearance="Black",
                special_bit="Heart",
            )
        ],
        preferred=target,
        quiet_hours=dict(
            enabled=False,
            time_zone="UTC",
            days=[dict(day=day, enabled=False, start_minute=0, end_minute=0) for day in range(7)],
        ),
    )
    settings = SharedSettings(json.dumps(document).encode())
    store = SharedSettingsStore(directory / "shared-schedule-settings", settings.context)
    await runtime.execute(
        partial(store.initialize, settings, frozenset({target}), frozenset({"UTC"}))
    )
    library.shared_settings = SharedSettingsGateway(
        SharedSettingsHost(store, runtime.execute),
        lambda: library.board_provisioning.host.current_bindings(),
        {"UTC"},
    )
    private = BoardProvisioningStore(directory / "schedule-board-provisioning", settings.context)
    await runtime.execute(partial(private.initialize, SimpleNamespace(claim=current)))
    await runtime.execute(
        partial(
            private.bind,
            target,
            "demo-living",
            frozenset({"demo-living"}),
            SimpleNamespace(claim=current),
        )
    )
    await library.async_attach_board_provisioning(private, {"demo-living"}, current)
    metadata = document["boards"][0]
    library.connected_board_settings = ConnectedBoardSettings(
        library,
        directory,
        lambda: [
            dict(
                native="demo-living",
                **{key: value for key, value in metadata.items() if key != "board"},
            ),
            dict(
                native="demo-study",
                board_id="SYNTHETIC-ADDITIONAL-BOARD",
                name="Synthetic study board",
                location="Synthetic Study",
                endpoint="http://192.0.2.2",
                device_type="Flagship",
                provider="Local",
                appearance="White",
                special_bit="Degree",
            ),
        ],
        lambda: settings.context[:2],
        {"UTC"},
    )
    target_provider = _PhysicalTarget(runtime)
    runtime.scheduler.resolve = lambda native: target_provider if native == "demo-living" else None
    library.connected_library.publications.resolve = runtime.scheduler.resolve
    library.scheduler = runtime.scheduler
    await library.async_attach_connected_schedules(current)
    if uninitialized:
        return
    await runtime.execute(library.service._schedules.initialize)
    before = await request(controller, "schedules", collection=collection)
    page = await request(
        controller,
        "schedule_initialize",
        collection=collection,
        confirmed=True,
        store_id=before["store_id"],
        generation=before["generation"],
    )
    for index, (client, private) in enumerate(
        (("Studio-desktop", False), ("Studio-laptop", True), ("Office-desktop", False))
    ):
        actor = ServerActor(client, "synthetic-user", "synthetic-" + client)
        change = dict(
            op="create",
            request_id=str(uuid4()),
            store_id=page["store_id"],
            generation=page["generation"],
            id=str(uuid4()),
            definition=dict(
                target_id=target,
                local=(datetime.now(UTC) + timedelta(days=7, hours=index)).strftime(
                    "%Y-%m-%dT%H:%M"
                ),
                repeat="daily",
                message=json.loads(LogicalMessage.blank().to_json()),
                options={},
            ),
        )
        page = await request(
            actor,
            "schedule_change",
            collection=collection,
            change=change,
            private=private,
            confirmed=False,
        )
