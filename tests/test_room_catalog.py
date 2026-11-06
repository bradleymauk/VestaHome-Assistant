"""Read-only native room metadata boundaries, without HA or real registry data."""

import unittest
from copy import deepcopy

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.room_catalog import room_catalog

COLLECTION = "11111111-1111-4111-8111-111111111111"


def projection():
    return dict(
        floors=[dict(id="floor", name="First floor", icon="mdi:home-floor-1", level=1)],
        rooms=[dict(id="room", name="Office", icon="mdi:desk", floor="floor")],
    )


class RoomCatalogTests(unittest.TestCase):
    def test_registry_order_and_same_named_rooms_retain_distinct_local_identities(self):
        value = projection()
        value["rooms"].append(dict(id="other", name="Office", icon=None, floor=None))
        result = room_catalog(value, COLLECTION)
        self.assertEqual([row["id"] for row in result["rooms"]], ["room", "other"])
        self.assertEqual(result["revision"], room_catalog(deepcopy(value), COLLECTION)["revision"])
        value["rooms"].reverse()
        self.assertNotEqual(result["revision"], room_catalog(value, COLLECTION)["revision"])
        self.assertEqual(result["rooms"][0]["id"], "room")

    def test_duplicate_identity_missing_floor_and_untrusted_icon_or_fields_are_refused(self):
        changes = [
            dict(floor=[]),
            dict(floor="missing"),
            dict(icon="https://example.invalid/icon"),
            dict(name="bad\nname"),
            dict(name="\ud800"),
            dict(name="😀" * 129),
            dict(extra="unrecognized"),
        ]
        for change in changes:
            with self.subTest(change=repr(change)):
                value = projection()
                value["rooms"][0].update(change)
                with self.assertRaises(LibraryError):
                    room_catalog(value, COLLECTION)
        value = projection()
        value["rooms"].append(deepcopy(value["rooms"][0]))
        with self.assertRaises(LibraryError):
            room_catalog(value, COLLECTION)

    def test_oversized_catalog_is_rejected_without_truncating_rooms(self):
        value = dict(
            floors=[],
            rooms=[
                dict(id=f"room_{index}", name="é" * 256, icon=None, floor=None)
                for index in range(1024)
            ],
        )
        with self.assertRaises(LibraryError):
            room_catalog(value, COLLECTION)
        self.assertEqual(len(value["rooms"]), 1024)
