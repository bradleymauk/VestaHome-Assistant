"""Immutable saved rotation metadata; playback and publication contain no hashtags."""

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from . import rotation_json
from .hashtags import HashtagSet
from .library_names import normalize_name
from .rotations import BoardRotation

ROOT_ID = "0bf30c7e-1976-4e25-9a4d-2be193829da4"
MAX_CHARACTERS = 3 * 1024 * 1024


class SavedRotationError(ValueError):
    """Stable metadata rejection without echoing names, tags or captured messages."""

    def __init__(self):
        super().__init__("invalid_saved_rotation")


def _timestamp(value):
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
    if result.utcoffset() is None or abs(result.utcoffset()) > timedelta(hours=14):
        raise SavedRotationError()
    return result


def _timestamp_key(value):
    # datetime retains six digits; preserve the seventh for native tick ordering.
    instant = _timestamp(value)
    fraction = re.search(r"\.([0-9]{7})", value)
    return instant, int(fraction[1][-1]) if fraction else 0


def _now():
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

    def __post_init__(self):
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
    def has_content(self):
        return not self.deleted and self.definition.has_content

    def to_json(self):
        text = json.dumps(
            dict(
                version=1,
                id=self.id,
                name=self.name,
                categoryId=self.category_id,
                definition=rotation_json.to_data(self.definition),
                tags=list(self.tags.display),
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
        if len(text) > MAX_CHARACTERS:
            raise SavedRotationError()
        return text

    @classmethod
    def from_json(cls, text):
        return cls._from_json(text, None)

    @classmethod
    def _from_json(cls, text, decoder):
        try:
            value = rotation_json.object_from_json(text, MAX_CHARACTERS)
            rotation_json.fields(
                value,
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
            return cls(
                value["id"],
                value["name"],
                rotation_json.from_data(value["definition"])
                if decoder is None
                else decoder._definition(value["definition"]),
                value["categoryId"],
                HashtagSet(value["tags"]),
                value["isPrivate"],
                value["ownerGroupId"],
                value["revision"],
                value["createdUtc"],
                value["isDeleted"],
                value["deletedUtc"],
            )
        except ValueError, TypeError, KeyError, RecursionError, OverflowError:
            raise SavedRotationError() from None


class SavedRotationDecoder:
    """Batch-local immutable definitions; every envelope still parses and validates."""

    MAX_ENTRIES = 64
    MAX_KEY_CHARACTERS = 256 * 1024
    PROBE_MISSES = 8

    def __init__(self):
        self._definitions = {}
        self._characters = 0
        self._misses = 0
        self._reused = False
        self._disabled = False

    def from_json(self, text):
        if self._disabled:
            return SavedRotation.from_json(text)
        return SavedRotation._from_json(text, self)

    def _definition(self, value):
        # This private seam only receives the built-in JSON graph from the strict
        # outer parser, never arbitrary caller objects or previously admitted SQL.
        # Retain the former default-JSON nested length boundary before any reuse.
        encoded = json.dumps(value)
        if len(encoded) > rotation_json.MAX_CHARACTERS:
            raise SavedRotationError()
        if (definition := self._definitions.get(encoded)) is not None:
            self._reused = True
            return definition
        definition = rotation_json._from_data(value)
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
