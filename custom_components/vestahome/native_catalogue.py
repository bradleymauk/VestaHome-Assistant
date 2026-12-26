"""Bounded public selector labels; never cached execution/permission evidence."""

from dataclasses import dataclass
from datetime import timedelta

from .connected_library_authority import ServerActor
from .const import DOMAIN
from .native_actions import request
from .publication_author import ASSISTANT_ACTOR


@dataclass
class _SelectorCache:
    owner: object = None
    connected: object = None
    policy: dict | None = None
    labels: list | None = None

    def clear(self):
        self.owner = self.connected = self.policy = self.labels = None


async def choices(hass, cache=None):
    from .library_host import DATA_KEY

    library = hass.data.get(DATA_KEY)
    connected = getattr(library, "connected_library", None)
    if connected is None:
        if cache is not None:
            cache.clear()
        return [], []

    def check():
        if (
            hass.data.get(DATA_KEY) is not library
            or library.connected_library is not connected
            or library._stop_task is not None
        ):
            raise ValueError("Native selector catalogue changed.")

    actor = ServerActor(None, ASSISTANT_ACTOR, ASSISTANT_ACTOR, True)
    policy = await request(connected, actor, check, "policy")
    if (
        cache is not None
        and cache.owner is library
        and cache.connected is connected
        and cache.policy == policy
    ):
        return cache.labels
    products = ({}, {"product": "Note"}) if policy.get("note_library_version") == 1 else ({},)
    result = []
    for rotation in (False, True):
        labels = []
        for product in products:
            labels.extend(
                await _product_choices(connected, actor, check, policy, rotation, product)
            )
        result.append(labels)
    if cache is not None:
        if await request(connected, actor, check, "policy") != policy:
            raise ValueError("Native selector catalogue changed.")
        cache.owner, cache.connected, cache.policy, cache.labels = (
            library,
            connected,
            policy,
            result,
        )
    return result


async def _product_choices(connected, actor, check, policy, rotation, product):
    labels, cursor = [], None
    for _ in range(8):
        fields = dict(limit=64, cursor=cursor, trashed=False, **product)
        if rotation:
            fields.update(collection=policy["collection"], tags=[], match_all=False)
        elif product:
            fields.update(include_permissions=True)
        else:
            fields.update(users_only=True, presentation=True)
        page = await request(
            connected, actor, check, "rotation_items" if rotation else "items", **fields
        )
        if page["generation"] != policy["generation"]:
            raise ValueError("Native selector catalogue changed.")
        for row in page["entries"]:
            if (
                not row.get("private")
                and not (row.get("ownership") or {}).get("private")
                and not row.get("trashed")
            ):
                label = row["name"] + (" (Note)" if product else "")
                labels.append(dict(value=row["id"], label=label))
        cursor = page["next" if rotation else "next_cursor"]
        if cursor is None:
            break
    return labels


def setup(hass):
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP
    from homeassistant.helpers.event import async_track_time_interval
    from homeassistant.helpers.service import async_set_service_schema

    closed = False
    refreshing = False
    cache = _SelectorCache()

    async def refresh(_now=None):
        nonlocal refreshing
        if closed or refreshing:
            return
        refreshing = True
        try:
            try:
                boards, rotations = await choices(hass, cache)
            except Exception:
                cache.clear()
                boards, rotations = [], []
        finally:
            refreshing = False
        if closed:
            cache.clear()
            return
        for service, field, label, values in (
            ("publish_saved_board", "saved_board_id", "Saved board", boards),
            ("start_rotation", "rotation_id", "Saved rotation", rotations),
        ):
            async_set_service_schema(
                hass,
                DOMAIN,
                service,
                dict(
                    name="Publish saved board"
                    if service == "publish_saved_board"
                    else "Start saved rotation",
                    description="Uses current VestaHome authorization and delivery recovery. Does not approve Quiet Hours overrides.",
                    fields={
                        "device_id": dict(
                            name="Board",
                            required=True,
                            selector={"device": {"integration": DOMAIN}},
                        ),
                        field: dict(
                            name=label,
                            description="Lists up to 512 public items per product. Enter an ID if the desired item is not listed.",
                            required=True,
                            selector={"select": {"custom_value": True, "options": values}},
                        ),
                    },
                ),
            )

    remove = async_track_time_interval(hass, refresh, timedelta(minutes=5))

    def stop(_event):
        nonlocal closed
        closed = True
        cache.clear()
        remove()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop)
    hass.async_create_background_task(refresh(), "VestaHome native selector catalogue")
