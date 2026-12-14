"""Strict immutable bundled artwork admission; no storage, HA or provider access."""

import json
from dataclasses import dataclass
from uuid import UUID

from ._library_names import SAVED_CATEGORY_ID
from .library_names import comparison_key, normalize_name
from .message import LogicalMessage

COLORS = ("Red", "Orange", "Yellow", "Green", "Blue", "Violet", "White", "Black")
MAX_CATALOG_CHARACTERS = 256 * 1024


class CatalogFormatError(ValueError):
    """Payload-free catalog rejection, never a signal to repair existing stores."""

    def __init__(self):
        super().__init__("invalid_graphic_catalog")


@dataclass(frozen=True, slots=True)
class CatalogCategory:
    """Stable registry identity and original display name."""

    identity: str
    name: str


@dataclass(frozen=True, slots=True, repr=False)
class CatalogAsset:
    """One immutable original and its complete, explicitly colored variants."""

    identity: str
    preset_key: str
    category_id: str
    name: str
    default_color: str
    message: LogicalMessage
    variants: tuple[tuple[str, LogicalMessage], ...]

    def colored_message(self, color):
        """Select an admitted variant, without guessing an artwork recoloring mask."""
        for candidate, message in self.variants:
            if candidate == color:
                return message
        raise CatalogFormatError()

    def frame_for(self, product, color=None):
        """Resolve a protected catalog frame in the authorized product scope."""
        if product == "Flagship":
            return self.message if color is None else self.colored_message(color)
        if product == "Note" and self.preset_key == "FullColorSolid":
            from .color_pattern import create_color_pattern

            return create_color_pattern(color or self.default_color, False, 1, 0, product=product)
        raise CatalogFormatError()


@dataclass(frozen=True, slots=True, repr=False)
class GraphicCatalog:
    """Ordered package data only; this is not an active combined Library view."""

    revision: int
    categories: tuple[CatalogCategory, ...]
    assets: tuple[CatalogAsset, ...]
    products: tuple[str, ...] = ("Flagship",)

    def asset(self, identity):
        """Resolve the assigned immutable identity, never a mutable display name."""
        for asset in self.assets:
            if asset.identity == identity:
                return asset
        raise CatalogFormatError()


def _require(condition):
    if not condition:
        raise CatalogFormatError()


def _object(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _constant(_value):
    raise CatalogFormatError()


def _keys(value, expected):
    _require(type(value) is dict and set(value) == set(expected.split()))


def _identity(value, occupied):
    _require(type(value) is str and value != SAVED_CATEGORY_ID)
    parsed = UUID(value)
    _require(parsed.int != 0 and str(parsed) == value and value not in occupied)
    occupied.add(value)
    return value


def _name(value, occupied):
    _require(normalize_name(value) == value)
    key = comparison_key(value)
    _require(key not in occupied)
    occupied.add(key)
    return value


def _asset(value, identities, names, keys, category_ids):
    _keys(
        value, "id presetKey categoryId name deviceType supportsColor defaultColor message variants"
    )
    identity = _identity(value["id"], identities)
    key = value["presetKey"]
    _require(type(key) is str and key.isascii() and key.isidentifier() and key not in keys)
    keys.add(key)
    _require(type(value["categoryId"]) is str and value["categoryId"] in category_ids)
    _require(value["deviceType"] == "Flagship" and type(value["supportsColor"]) is bool)
    _require(type(value["defaultColor"]) is str and value["defaultColor"] in COLORS)
    message = LogicalMessage.from_json(json.dumps(value["message"]))
    _require(type(value["variants"]) is list)
    variants = []
    for variant in value["variants"]:
        _keys(variant, "color message")
        _require(type(variant["color"]) is str)
        variants.append(
            (variant["color"], LogicalMessage.from_json(json.dumps(variant["message"])))
        )
    expected = COLORS if value["supportsColor"] else ()
    _require(tuple(color for color, _ in variants) == expected)
    if variants:
        _require(dict(variants)[value["defaultColor"]] == message)
    return CatalogAsset(
        identity,
        key,
        value["categoryId"],
        _name(value["name"], names),
        value["defaultColor"],
        message,
        tuple(variants),
    )


def parse_catalog(text):
    """Admit only the reviewed version-one manifest, preserving every logical cell."""
    try:
        _require(type(text) is str and 0 < len(text) <= MAX_CATALOG_CHARACTERS)
        document = json.loads(text, object_pairs_hook=_object, parse_constant=_constant)
        release = "products" in document
        _keys(
            document,
            "schemaVersion catalogId revision categories assets" + (" products" if release else ""),
        )
        if release:
            _require(document["products"] == ["Flagship", "Note"])
        _require(type(document["schemaVersion"]) is int and document["schemaVersion"] == 1)
        _require(type(document["revision"]) is int and document["revision"] == 1)
        _require(document["catalogId"] == "vestahome-flagship-graphics")
        _require(type(document["categories"]) is list and type(document["assets"]) is list)
        inventory = len(document["categories"]), len(document["assets"])
        _require(inventory == ((1, 1) if release else (7, 30)))
        identities, names, categories = set(), {comparison_key("Saved")}, []
        for category in document["categories"]:
            _keys(category, "id name")
            categories.append(
                CatalogCategory(
                    _identity(category["id"], identities),
                    _name(category["name"], names),
                )
            )
        category_ids = {category.identity for category in categories}
        names, keys = set(), set()
        assets = tuple(
            _asset(value, identities, names, keys, category_ids) for value in document["assets"]
        )
        _require({asset.category_id for asset in assets} == category_ids)
        if inventory == (1, 1):
            _require(
                assets[0].preset_key == "FullColorSolid"
                and assets[0].identity == "b34fa6e0-4d76-4fcb-9f82-51dad74b0001"
                and len(assets[0].variants) == 8
            )
        else:
            _require(sum(len(asset.variants) for asset in assets) == 48)
        return GraphicCatalog(
            1, tuple(categories), assets, ("Flagship", "Note") if release else ("Flagship",)
        )
    except ValueError, TypeError, KeyError, RecursionError:
        raise CatalogFormatError() from None
