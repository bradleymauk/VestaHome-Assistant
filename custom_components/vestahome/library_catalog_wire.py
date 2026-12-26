"""Catalog-aware private worker adapter; not a shared sync or public HA protocol."""

import json

from . import library_wire as wire
from .domain.catalog_library import CatalogReview
from .domain.library import LibraryError, _identity
from .domain.message import LogicalMessage

MUTATIONS = wire.MUTATIONS | {
    "hide_original": ({"identity", "revision", "generation"}, set()),
    "purge_original": ({"identity", "revision", "generation"}, set()),
    "restore_original": ({"identity", "revision", "generation"}, set()),
    "move_original": ({"identity", "revision", "generation", "category_id"}, set()),
    "move_graphic_to_new_category": ({"identity", "revision", "generation", "name"}, set()),
}
REVIEW_FIELDS = {
    "original_id",
    "catalog_revision",
    "overlay_revision",
    "generation",
    "linked_id",
    "linked_revision",
    "target_id",
    "message",
}


def message(value):
    try:
        return LogicalMessage.from_json(json.dumps(value, ensure_ascii=False))
    except ValueError, TypeError, UnicodeError, RecursionError:
        raise LibraryError("invalid_message") from None


def decode_review(value):
    wire.fields(value, REVIEW_FIELDS)
    return CatalogReview(
        _identity(value["original_id"]),
        wire.counter(value["catalog_revision"], positive=True),
        wire.counter(value["overlay_revision"], positive=True),
        wire.counter(value["generation"]),
        _identity(value["linked_id"]) if value["linked_id"] is not None else None,
        wire.counter(value["linked_revision"], positive=True)
        if value["linked_revision"] is not None
        else None,
        _identity(value["target_id"]) if value["target_id"] is not None else None,
        message(value["message"]),
    )


def review(value):
    if value is None:
        return None
    return {
        "original_id": value.original_id,
        "catalog_revision": str(value.catalog_revision),
        "overlay_revision": str(value.overlay_revision),
        "generation": str(value.generation),
        "linked_id": value.linked_id,
        "linked_revision": str(value.linked_revision)
        if value.linked_revision is not None
        else None,
        "target_id": value.target_id,
        "message": json.loads(value.message.to_json()),
    }


def arguments(command, value):
    if command == "set_tags":
        return wire.arguments(command, value)
    if command == "replace_original":
        wire.fields(value, {"review", "message"})
        return {"review": decode_review(value["review"]), "message": message(value["message"])}
    return wire._arguments(command, value, MUTATIONS)


def original(value, color=None, *, product="Flagship"):
    asset, overlay = value
    colors = [name for name, _message in asset.variants]
    if color is not None and (type(color) is not str or color not in colors):
        raise LibraryError("invalid_library_request")
    frame = asset.frame_for(product, color)
    return {
        "id": asset.identity,
        "name": asset.name,
        "category_id": overlay.category_id,
        "revision": str(overlay.revision),
        "is_original": True,
        "device_type": product,
        "message": frame.to_data(),
        "colors": colors,
        "color": asset.default_color if colors and color is None else color,
        "color_pattern": asset.preset_key == "FullColorSolid",
        "hidden": overlay.hidden,
        "purged": overlay.purged,
        "replacement_id": overlay.replacement_id,
    }


def page(value, *, include_original_flag=True):
    return {
        "generation": str(value.generation),
        "entries": [
            {
                "id": entry.id,
                "name": entry.name,
                "revision": str(entry.revision),
                "category_id": entry.category_id,
                **({"is_original": entry.is_original} if include_original_flag else {}),
                **wire.summary_details(entry),
            }
            for entry in value.entries
        ],
        "next_cursor": wire.page_cursor(value.next_cursor),
        "previous_cursor": wire.page_cursor(value.previous_cursor),
    }
