"""Immutable Library records and identity validation shared by the record owners."""

from dataclasses import dataclass
from uuid import UUID

from .hashtags import HashtagSet
from .message import LogicalMessage, NoteMessage


class LibraryError(ValueError):
    """Payload-free operation result; names/messages never enter exception text."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True, repr=False)
class LibraryCategory:
    """Stable category identity independent of display spelling."""

    id: str
    name: str
    revision: int = 1


@dataclass(frozen=True, slots=True, repr=False)
class LibraryItem:
    """An immutable complete logical item, active or recoverable."""

    id: str
    name: str
    category_id: str
    message: LogicalMessage | NoteMessage
    captured_utc: str
    order: int
    revision: int = 1
    trashed: bool = False
    deleted_utc: str | None = None
    device_type: str = "Flagship"
    deleted_category_name: str | None = None
    tags: HashtagSet = HashtagSet()


def _identity(value):
    if type(value) is not str:
        raise LibraryError("invalid_identity")
    try:
        identity = UUID(value)
        valid = str(identity) == value and identity.int != 0
    except ValueError:
        valid = False
    if not valid:
        raise LibraryError("invalid_identity")
    return value
