"""Catalog-aware private worker adapter; not a shared sync or public HA protocol."""

import json

from . import library_wire as wire
from .domain.catalog_library import CatalogReview
from .domain.library import LibraryError, _identity
from .domain.message import LogicalMessage
from .library_database import LibraryStorageError, _off_loop
from .library_receipts import REQUEST_BYTES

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


def original(value, color=None):
    asset, overlay = value
    colors = [name for name, _message in asset.variants]
    if color is not None and (type(color) is not str or color not in colors):
        raise LibraryError("invalid_library_request")
    return {
        "id": asset.identity,
        "name": asset.name,
        "category_id": overlay.category_id,
        "revision": str(overlay.revision),
        "is_original": True,
        "device_type": "Flagship",
        "message": json.loads(
            (asset.message if color is None else asset.colored_message(color)).to_json()
        ),
        "colors": colors,
        "color": asset.default_color if colors and color is None else color,
        "color_pattern": asset.preset_key == "FullColorSolid",
        "hidden": overlay.hidden,
        "purged": overlay.purged,
        "replacement_id": overlay.replacement_id,
    }


def page(value):
    return {
        "generation": str(value.generation),
        "entries": [
            {
                "id": entry.id,
                "name": entry.name,
                "revision": str(entry.revision),
                "category_id": entry.category_id,
                "is_original": entry.is_original,
                **wire.summary_details(entry),
            }
            for entry in value.entries
        ],
        "next_cursor": wire.page_cursor(value.next_cursor),
        "previous_cursor": wire.page_cursor(value.previous_cursor),
    }


def dispatch(repository, payload):
    """An explicit allowlist; all parse/hash/SQL/serialization stays on the worker."""
    _off_loop()
    request = wire.parse(payload)
    wire.fields(
        request,
        {"op"},
        {
            "identity",
            "name",
            "limit",
            "cursor",
            "category_id",
            "trashed",
            "command",
            "arguments",
            "token",
            "include_counts",
            "color",
            "users_only",
            "include_details",
            "backwards",
            "recent",
        },
    )
    op = request["op"]
    if op in ("prepare", "execute"):
        wire.fields(
            request, {"op", "command", "arguments"} | ({"token"} if op == "execute" else set())
        )
        command = request["command"]
        values = arguments(command, request["arguments"])
        if op == "prepare":
            reserved = repository.prepare(command, **values)
            result = {
                "collection_id": reserved.collection_id,
                "sequence": str(reserved.sequence),
                "nonce": reserved.nonce,
            }
        else:
            result = wire.committed(
                repository.execute(wire.token(request["token"]), command, **values)
            )
    elif op == "reconcile":
        wire.fields(request, {"op", "token"})
        result = wire.committed(repository.reconcile(wire.token(request["token"])))
    elif op == "deleted_originals":
        wire.fields(request, {"op"})
        generation, entries = repository.deleted_originals()
        result = {
            "generation": str(generation),
            "entries": [
                {
                    "id": identity,
                    "name": name,
                    "revision": str(revision),
                    "category_id": category,
                    "is_original": True,
                }
                for identity, name, revision, category in entries
            ],
        }
    elif op in ("get", "get_category", "get_original", "get_original_variant", "review_original"):
        wire.fields(
            request, {"op", "identity"} | ({"color"} if op == "get_original_variant" else set())
        )
        identity = _identity(request["identity"])
        if op == "get":
            result = wire.item(repository.get(identity)) | {"is_original": False}
        elif op == "get_original":
            result = original(repository.get_original(identity))
        elif op == "get_original_variant":
            if request["color"] is None:
                raise LibraryError("invalid_library_request")
            result = original(repository.get_original(identity), request["color"])
        elif op == "review_original":
            result = review(repository.review_original(identity))
        else:
            category = repository.get_category(identity)
            result = {"id": category.id, "name": category.name, "revision": str(category.revision)}
    elif op in ("find_name", "find_original"):
        wire.fields(request, {"op", "name"})
        if type(request["name"]) is not str or len(request["name"]) > 320:
            raise LibraryError("invalid_library_request")
        result = (
            review(repository.find_original(request["name"]))
            if op == "find_original"
            else wire.item(repository.find_name(request["name"]))
        )
        if op == "find_name" and result is not None:
            result["is_original"] = False
    elif op in ("page_items", "page_categories"):
        wire.fields(
            request,
            {"op"},
            {"limit", "cursor", "users_only"}
            | (
                {"category_id", "trashed", "include_details", "backwards", "recent"}
                if op == "page_items"
                else {"include_counts"}
            ),
        )
        values = {
            "limit": request.get("limit", 32),
            "cursor": wire._cursor(
                request.get("cursor"),
                (
                    "catalog-items",
                    "catalog-items-recent",
                    "catalog-categories",
                    "catalog-user-items",
                    "catalog-user-items-recent",
                    "catalog-user-categories",
                ),
            ),
            "users_only": request.get("users_only", False),
        }
        if op == "page_items":
            result = page(
                repository.page_items(
                    **values,
                    category_id=request.get("category_id"),
                    trashed=request.get("trashed", False),
                    include_details=request.get("include_details", False),
                    backwards=request.get("backwards", False),
                    recent=request.get("recent", False),
                )
            )
        else:
            result = wire.page(
                repository.page_categories(
                    **values, include_counts=request.get("include_counts", False)
                )
            )
    else:
        raise LibraryError("invalid_library_request")
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > REQUEST_BYTES:
        raise LibraryStorageError("invalid_library_store")
    return encoded
