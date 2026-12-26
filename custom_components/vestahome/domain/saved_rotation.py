"""Immutable saved rotation metadata; playback and publication contain no hashtags."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Self, cast

from . import rotation_json
from .hashtags import HashtagSet
from .library_names import normalize_name
from .rotations import BoardRotation

ROOT_ID = "0bf30c7e-1976-4e25-9a4d-2be193829da4"
MAX_CHARACTERS = 3 * 1024 * 1024


class SavedRotationError(ValueError):
    """Stable metadata rejection without echoing names, tags or captured messages."""

    def __init__(self) -> None:
        super().__init__("invalid_saved_rotation")


def _timestamp(value: object) -> datetime:
    if (
        type(value) is not str
        or re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,7})?(Z|[+-][0-9]{2}:[0-9]{2})",
            value,
        )
        is None
    ):
        raise SavedRotationError()
    result = datetime.fromisoformat(value)
    offset = result.utcoffset()
    if offset is None or abs(offset) > timedelta(hours=14):
        raise SavedRotationError()
    return result


def _timestamp_key(value: str) -> tuple[datetime, int]:
    # datetime retains six digits; preserve the seventh for native tick ordering.
    instant = _timestamp(value)
    fraction = re.search(r"\.([0-9]{7})", value)
    return instant, int(fraction[1][-1]) if fraction else 0


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True, slots=True, repr=False)
class SavedRotation:
    id: str
    name: str
    definition: BoardRotation
    category_id: str = ROOT_ID
    tags: HashtagSet = HashtagSet()
    private: bool = False
    owner_group: str | None = None
    revision: int = 0
    created_utc: str = field(default_factory=_now)
    deleted: bool = False
    deleted_utc: str | None = None

    def __post_init__(self) -> None:
        _validate_metadata(self)
        if type(self.definition) is not BoardRotation:
            raise SavedRotationError()
        try:
            rotation_json.to_json(self.definition)
        except ValueError, TypeError, OverflowError:
            raise SavedRotationError() from None

    @property
    def has_content(self) -> bool:
        return not self.deleted and self.definition.has_content

    def to_json(self) -> str:
        text = _document(self, rotation_json.to_data(self.definition))
        if len(text) > MAX_CHARACTERS:
            raise SavedRotationError()
        return text

    @classmethod
    def from_json(cls, text: object, *, product: str | None = "Flagship") -> Self:
        return _decode_saved_rotation(
            cls, text, lambda value: rotation_json.from_data(value, product=product)
        )


@dataclass(frozen=True, slots=True, repr=False)
class RotationMetadata:
    """Authoritative editable fields and bounded facts about the admitted content."""

    id: str
    name: str
    category_id: str
    tags: HashtagSet
    private: bool
    owner_group: str | None
    revision: int
    created_utc: str
    deleted: bool
    deleted_utc: str | None
    product: str
    entry_count: int
    definition_bytes: int

    def __post_init__(self) -> None:
        _validate_metadata(self)
        if (
            self.product not in ("Flagship", "Note")
            or self.entry_count < 0
            or not 0 < self.definition_bytes <= rotation_json.MAX_CHARACTERS
        ):
            raise SavedRotationError()

    def wire_size(self) -> int:
        # The wire codec emits ASCII. Substitute the exact stored definition size
        # for JSON null without reading any captured messages.
        return len(_document(self, None)) - len("null") + self.definition_bytes


def _document(value: SavedRotation | RotationMetadata, definition: object) -> str:
    return json.dumps(
        dict(
            version=1,
            id=value.id,
            name=value.name,
            categoryId=value.category_id,
            definition=definition,
            tags=list(value.tags.display),
            isPrivate=value.private,
            ownerGroupId=value.owner_group,
            revision=value.revision,
            createdUtc=value.created_utc,
            isDeleted=value.deleted,
            deletedUtc=value.deleted_utc,
        ),
        ensure_ascii=True,
        separators=(",", ":"),
    )


def _validate_metadata(value: SavedRotation | RotationMetadata) -> None:
    try:
        rotation_json.identity(value.id)
        rotation_json.identity(value.category_id)
        if value.owner_group is not None:
            rotation_json.identity(value.owner_group)
        if (
            type(value.name) is not str
            or normalize_name(value.name) != value.name
            or type(value.tags) is not HashtagSet
            or type(value.private) is not bool
            or type(value.revision) is not int
            or not 0 <= value.revision <= 2**63 - 1
            or type(value.created_utc) is not str
            or len(value.created_utc) > 64
            or _timestamp(value.created_utc).tzinfo is None
            or type(value.deleted) is not bool
            or value.deleted != (value.deleted_utc is not None)
            or (
                value.deleted_utc is not None
                and (
                    type(value.deleted_utc) is not str
                    or len(value.deleted_utc) > 64
                    or _timestamp_key(value.deleted_utc) < _timestamp_key(value.created_utc)
                )
            )
        ):
            raise SavedRotationError()
    except ValueError, TypeError, OverflowError:
        raise SavedRotationError() from None


def _decode_saved_rotation[T: SavedRotation](
    record_type: type[T],
    text: object,
    decode_definition: Callable[[object], BoardRotation],
) -> T:
    try:
        value = rotation_json.fields(
            rotation_json.object_from_json(text, MAX_CHARACTERS),
            (
                "version",
                "id",
                "name",
                "categoryId",
                "definition",
                "tags",
                "isPrivate",
                "ownerGroupId",
                "revision",
                "createdUtc",
                "isDeleted",
                "deletedUtc",
            ),
        )
        if type(value["version"]) is not int or value["version"] != 1:
            raise SavedRotationError()
        return record_type(
            cast(str, value["id"]),
            cast(str, value["name"]),
            decode_definition(value["definition"]),
            cast(str, value["categoryId"]),
            HashtagSet(value["tags"]),
            cast(bool, value["isPrivate"]),
            cast(str | None, value["ownerGroupId"]),
            cast(int, value["revision"]),
            cast(str, value["createdUtc"]),
            cast(bool, value["isDeleted"]),
            cast(str | None, value["deletedUtc"]),
        )
    except ValueError, TypeError, KeyError, RecursionError, OverflowError:
        raise SavedRotationError() from None


class SavedRotationDecoder:
    """Batch-local immutable definitions; every envelope still parses and validates."""

    MAX_ENTRIES = 64
    MAX_KEY_CHARACTERS = 256 * 1024
    PROBE_MISSES = 8

    def __init__(self, *, product: str | None = "Flagship") -> None:
        self._product = product
        self._definitions: dict[str, BoardRotation] = {}
        self._characters = 0
        self._misses = 0
        self._reused = False
        self._disabled = False

    def from_json(self, text: object) -> SavedRotation:
        if self._disabled:
            return SavedRotation.from_json(text, product=self._product)
        return _decode_saved_rotation(SavedRotation, text, self._definition)

    def definition(self, text: object) -> BoardRotation:
        """Parse standalone stored content with the same strict product and size bounds."""
        value = rotation_json.object_from_json(text)
        return self._decode(value) if self._disabled else self._definition(value)

    def _decode(self, value: object) -> BoardRotation:
        return rotation_json.from_data(value, product=self._product)

    def _definition(self, value: object) -> BoardRotation:
        # This private seam only receives the built-in JSON graph from the strict
        # outer parser, never arbitrary caller objects or previously admitted SQL.
        # Retain the former default-JSON nested length boundary before any reuse.
        document = rotation_json.RotationDocument(value)
        encoded = document.cache_key
        if (definition := self._definitions.get(encoded)) is not None:
            self._reused = True
            return definition
        definition = document.decode(self._product)
        self._misses += 1
        if self._misses >= self.PROBE_MISSES and not self._reused:
            # Unique-heavy batches keep the original decoder rather than paying
            # for a bounded pool that has shown no reusable definitions.
            self._definitions.clear()
            self._characters = 0
            self._disabled = True
            return definition
        if (
            len(self._definitions) < self.MAX_ENTRIES
            and self._characters + len(encoded) <= self.MAX_KEY_CHARACTERS
        ):
            self._definitions[encoded] = definition
            self._characters += len(encoded)
        return definition
