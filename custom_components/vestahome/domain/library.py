"""Pure in-memory Library command model; not durable storage or an HA API."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from ._library_names import SAVED_CATEGORY_ID
from .library_names import comparison_key, normalize_name, restored_name
from .message import LogicalMessage


class LibraryError(ValueError):
    """Payload-free operation result; names/messages never enter exception text."""

    def __init__(self, code):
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
    message: LogicalMessage
    captured_utc: str
    order: int
    revision: int = 1
    trashed: bool = False
    deleted_utc: str | None = None
    device_type: str = "Flagship"


def _identity(value):
    if type(value) is not str:
        raise LibraryError("invalid_identity")
    try:
        valid = str(UUID(value)) == value and UUID(value).int != 0
    except ValueError:
        valid = False
    if not valid:
        raise LibraryError("invalid_identity")
    return value


class MemoryLibrary:
    """Synchronous atomic reference model for fakes/prototypes, with no I/O.

    Returned records/messages are immutable. A persistence adapter must add
    transactional admission, operation receipts and cancellation ownership;
    this model alone is not a production repository or synchronization protocol.
    """

    def __init__(self, *, new_id=uuid4, now=lambda: datetime.now(UTC)):
        self._new_id, self._now = new_id, now
        self._categories = {SAVED_CATEGORY_ID: LibraryCategory(SAVED_CATEGORY_ID, "Saved")}
        self._items = {}
        self._markers = {}
        self._order = 0
        self.generation = 0

    def _allocate(self):
        identity = _identity(str(self._new_id()))
        if identity in self._items or identity in self._categories or identity in self._markers:
            raise LibraryError("identity_collision")
        return identity

    def _timestamp(self):
        timestamp = self._now()
        if not isinstance(timestamp, datetime) or timestamp.tzinfo is None:
            raise LibraryError("invalid_clock")
        return timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z")

    def _message(self, message):
        if not isinstance(message, LogicalMessage):
            raise LibraryError("invalid_message")
        return message

    def _category(self, identity):
        category = self._categories.get(_identity(identity))
        if category is None:
            raise LibraryError("category_missing")
        return category

    def get(self, identity):
        """Return one immutable item; purged identities cannot resolve by name."""
        item = self._items.get(_identity(identity))
        if item is None:
            raise LibraryError("item_gone" if identity in self._markers else "item_missing")
        return item

    def _expected(self, identity, revision, *, trashed):
        item = self.get(identity)
        if type(revision) is not int or item.revision != revision or item.trashed != trashed:
            raise LibraryError("stale_revision")
        return item

    def categories(self):
        """Return user categories then protected Saved, never mutable dictionaries."""
        return tuple(
            category for key, category in self._categories.items() if key != SAVED_CATEGORY_ID
        ) + (self._categories[SAVED_CATEGORY_ID],)

    def items(self, *, trashed=False):
        """Return a deterministic prototype view, not an unbounded production API."""
        if type(trashed) is not bool:
            raise LibraryError("invalid_lifecycle")
        return tuple(
            sorted(
                (item for item in self._items.values() if item.trashed == trashed),
                key=lambda item: (-item.order, item.id),
            )
        )

    def find_name(self, name, *, excluding=None):
        """Compare active names across categories within the Flagship collection."""
        key = comparison_key(name)
        return tuple(
            item
            for item in self._items.values()
            if not item.trashed and item.id != excluding and comparison_key(item.name) == key
        )

    def add_category(self, name):
        """Create a unique category; empty categories remain durable-adapter input."""
        normalized = normalize_name(name)
        if any(
            comparison_key(category.name) == comparison_key(normalized)
            for category in self._categories.values()
        ):
            raise LibraryError("duplicate_category")
        category = LibraryCategory(self._allocate(), normalized)
        self._categories = self._categories | {category.id: category}
        self.generation += 1
        return category

    def create(self, name, category_id, message):
        """Create a fresh logical item only after every input has been validated."""
        normalized = normalize_name(name)
        category = self._category(category_id)
        self._message(message)
        if self.find_name(normalized):
            raise LibraryError("duplicate_name")
        item = LibraryItem(
            self._allocate(), normalized, category.id, message, self._timestamp(), self._order + 1
        )
        self._items = self._items | {item.id: item}
        self._order += 1
        self.generation += 1
        return item

    def overwrite(self, identity, revision, message):
        """Replace the confirmed revision and retain its previous payload atomically."""
        item = self._expected(identity, revision, trashed=False)
        self._message(message)
        timestamp, recovery_id = self._timestamp(), self._allocate()
        recovery = replace(item, id=recovery_id, revision=1, trashed=True, deleted_utc=timestamp)
        replacement = replace(
            item, message=message, captured_utc=timestamp, revision=item.revision + 1
        )
        self._items = self._items | {recovery.id: recovery, item.id: replacement}
        self.generation += 1
        return replacement, recovery

    def rename(self, identity, revision, name):
        """Rename without changing identity, order, content or category."""
        item = self._expected(identity, revision, trashed=False)
        normalized = normalize_name(name)
        if self.find_name(normalized, excluding=item.id):
            raise LibraryError("duplicate_name")
        if normalized == item.name:
            return item
        return self._publish(replace(item, name=normalized, revision=item.revision + 1))

    def move(self, identity, revision, category_id):
        """Move one item by category identity, never by mutable display label."""
        item = self._expected(identity, revision, trashed=False)
        category = self._category(category_id)
        if category.id == item.category_id:
            return item
        return self._publish(replace(item, category_id=category.id, revision=item.revision + 1))

    def delete(self, identity, revision):
        """Archive complete content while preserving original identity and placement."""
        item = self._expected(identity, revision, trashed=False)
        return self._publish(
            replace(item, trashed=True, deleted_utc=self._timestamp(), revision=item.revision + 1)
        )

    def restore(self, identity, revision):
        """Restore by ID with a collision-safe name; never overwrite a newer item."""
        item = self._expected(identity, revision, trashed=True)
        self._category(item.category_id)
        occupied = {
            comparison_key(active.name) for active in self._items.values() if not active.trashed
        }
        name = restored_name(item.name, occupied)
        return self._publish(
            replace(item, name=name, trashed=False, deleted_utc=None, revision=item.revision + 1)
        )

    def purge(self, identity, revision):
        """Remove only a confirmed trashed payload and retain a minimal local marker."""
        item = self._expected(identity, revision, trashed=True)
        self._items = {key: value for key, value in self._items.items() if key != item.id}
        self._markers[item.id] = item.revision + 1
        self.generation += 1

    def _publish(self, item):
        self._items = self._items | {item.id: item}
        self.generation += 1
        return item
