"""Frozen explicit tag metadata, exact queries and distinct tag-edit permissions."""

import bisect
import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .connected_access import Resource, evaluate
from .connected_ownership import Ownership

_ROOT = Path(__file__).resolve().parents[1]
_CHARACTERS = json.loads((_ROOT / "hashtag-characters-v1.json").read_text(encoding="utf-8"))
_FOLDING = json.loads((_ROOT / "hashtag-casefold-v1.json").read_text(encoding="utf-8"))["fold"]
_STARTS = tuple(pair[0] for pair in _CHARACTERS["letterNumberRanges"])
_ENDS = tuple(pair[1] for pair in _CHARACTERS["letterNumberRanges"])
_WHITE = "".join(chr(number) for number in _CHARACTERS["whitespace"])
MAXIMUM_TAGS = 5


class HashtagError(ValueError):
    """Stable rejection without including private metadata."""

    def __init__(self):
        super().__init__("invalid_hashtags")


def _allowed(character):
    if character in "_-":
        return True
    number = ord(character)
    position = bisect.bisect_right(_STARTS, number) - 1
    return position >= 0 and number <= _ENDS[position]


@dataclass(frozen=True, slots=True, repr=False, init=False)
class Hashtag:
    """One NFC display spelling and frozen non-Turkic full-fold identity."""

    display: str
    key: str

    def __init__(self, value):
        if type(value) is not str or len(value) > 1024:
            raise HashtagError()
        display = value.strip(_WHITE).removeprefix("#")
        display = unicodedata.normalize("NFC", display)
        if not 1 <= len(display) <= 64 or not all(_allowed(char) for char in display):
            raise HashtagError()
        key = unicodedata.normalize(
            "NFC", "".join(_FOLDING.get(str(ord(char)), char) for char in display)
        )
        object.__setattr__(self, "display", display)
        object.__setattr__(self, "key", key)


@dataclass(frozen=True, slots=True, repr=False, init=False)
class HashtagSet:
    """Five unique keys; first spelling retained, UTF-16 ordinal ordering pinned."""

    tags: tuple[Hashtag, ...]

    def __init__(self, values: object = ()) -> None:
        if not isinstance(values, (tuple, list)):
            raise HashtagError()
        unique = {}
        for value in values:
            tag = Hashtag(value)
            unique.setdefault(tag.key, tag)
            if len(unique) > MAXIMUM_TAGS:
                raise HashtagError()
        object.__setattr__(
            self,
            "tags",
            tuple(sorted(unique.values(), key=lambda tag: tag.key.encode("utf-16-be"))),
        )

    @property
    def display(self) -> tuple[str, ...]:
        return tuple(tag.display for tag in self.tags)

    def to_json(self):
        return json.dumps(self.display, ensure_ascii=True, separators=(",", ":"))

    @classmethod
    def from_json(cls, text):
        if type(text) is not str or len(text) > 8192:
            raise HashtagError()
        try:
            return cls(json.loads(text))
        except ValueError, TypeError, RecursionError:
            raise HashtagError() from None


def matches(candidate, requested, match_all):
    """Exact any/all membership, not an authorization or full-text-search grant."""
    if (
        not isinstance(candidate, HashtagSet)
        or not isinstance(requested, HashtagSet)
        or type(match_all) is not bool
    ):
        raise HashtagError()
    if not requested.tags:
        return True
    keys = {tag.key for tag in candidate.tags}
    answers = (tag.key in keys for tag in requested.tags)
    return all(answers) if match_all else any(answers)


def can_view(principal, source, *, bundled=False, deleted=False):
    if bundled or not isinstance(source, Ownership):
        return False
    return (
        evaluate(
            principal, "View", Resource("LibraryItem", source.owner_group, source.private, deleted)
        )
        == "Allowed"
    )


def can_edit(principal, source, *, bundled=False, deleted=False):
    return edit_access(principal, source, bundled=bundled, deleted=deleted) in {
        "Allowed",
        "ConfirmationRequired",
    }


def edit_access(principal, source, *, bundled=False, deleted=False):
    """Reuse saved-content overwrite roles, privacy and warned edits without a parallel role matrix."""
    if bundled or not isinstance(source, Ownership):
        return "Denied"
    return evaluate(
        principal, "Overwrite", Resource("LibraryItem", source.owner_group, source.private, deleted)
    )
