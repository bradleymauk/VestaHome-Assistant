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
        try:
            rotation_json.identity(self.id)
            rotation_json.identity(self.category_id)
            if self.owner_group is not None:
                rotation_json.identity(self.owner_group)
            if (
                type(self.name) is not str
                or normalize_name(self.name) != self.name
                or type(self.definition) is not BoardRotation
                or type(self.tags) is not HashtagSet
                or type(self.private) is not bool
                or type(self.revision) is not int
                or not 0 <= self.revision <= 2**63 - 1
                or type(self.created_utc) is not str
                or len(self.created_utc) > 64
                or _timestamp(self.created_utc).tzinfo is None
                or type(self.deleted) is not bool
                or self.deleted != (self.deleted_utc is not None)
                or (
                    self.deleted_utc is not None
                    and (
                        type(self.deleted_utc) is not str
                        or len(self.deleted_utc) > 64
                        or _timestamp_key(self.deleted_utc) < _timestamp_key(self.created_utc)
                    )
                )
            ):
                raise SavedRotationError()
            rotation_json.to_json(self.definition)
        except ValueError, TypeError, OverflowError:
            raise SavedRotationError() from None

    @property
    def has_content(self) -> bool:
        return not self.deleted and self.definition.has_content

    def to_json(self) -> str:
        return self._encode()

    def to_storage_json(self, *, limit: int = MAX_CHARACTERS) -> str:
        """Serialize SQLite fields while retaining the complete envelope size limit."""
        return self._encode(include_tags=False, limit=limit)

    def _encode(self, *, include_tags: bool = True, limit: int = MAX_CHARACTERS) -> str:
        text = json.dumps(
            dict(
                version=1,
                id=self.id,
                name=self.name,
                categoryId=self.category_id,
                definition=rotation_json.to_data(self.definition),
                **({"tags": list(self.tags.display)} if include_tags else {}),
                isPrivate=self.private,
                ownerGroupId=self.owner_group,
                revision=self.revision,
                createdUtc=self.created_utc,
                isDeleted=self.deleted,
                deletedUtc=self.deleted_utc,
            ),
            ensure_ascii=True,
            separators=(",", ":"),
        )
        tag_length = 0 if include_tags else len(',"tags":') + len(self.tags.to_json())
        if len(text) + tag_length > limit:
            raise SavedRotationError()
        return text

    @classmethod
    def from_json(cls, text: object, *, product: str | None = "Flagship") -> Self:
        return _decode_saved_rotation(
            cls, text, lambda value: rotation_json.from_data(value, product=product)
        )

    @classmethod
    def from_storage_json(cls, text: object, *, product: str, tags: HashtagSet) -> Self:
        """Decode a stored envelope and admit tags from its authoritative rows."""
        return _decode_saved_rotation(
            cls, text, lambda value: rotation_json.from_data(value, product=product), tags=tags
        )


def _decode_saved_rotation[T: SavedRotation](
    record_type: type[T],
    text: object,
    decode_definition: Callable[[object], BoardRotation],
    *,
    tags: HashtagSet | None = None,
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
                *(("tags",) if tags is None else ()),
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
            HashtagSet(value["tags"]) if tags is None else tags,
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

    def from_storage_json(self, text: object, *, tags: HashtagSet) -> SavedRotation:
        return _decode_saved_rotation(
            SavedRotation, text, self._definition if not self._disabled else self._decode, tags=tags
        )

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
