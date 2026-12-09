"""Pure in-memory Library command model; not durable storage or an HA API."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from ._library_names import SAVED_CATEGORY_ID
from .hashtags import HashtagSet
from .library_names import (
    comparison_key,
    mutable_board_identity,
    normalize_name,
    restored_name,
    saved_board_name,
)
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


class MemoryLibrary:
    """Synchronous atomic reference model for fakes/prototypes, with no I/O.

    Returned records/messages are immutable. A persistence adapter must add
    transactional admission, operation receipts and cancellation ownership;
    this model alone is not a production repository or synchronization protocol.
    """

    def __init__(self, *, new_id=uuid4, now=lambda: datetime.now(UTC)):
        self._new_id, self._now = new_id, now
        self._categories = {SAVED_CATEGORY_ID: LibraryCategory(SAVED_CATEGORY_ID, "Saved")}
        self._category_order = (SAVED_CATEGORY_ID,)
        self._removed_categories = {}
        self._items = {}
        self._markers = {}
        self._order = 0
        self.generation = 0

    def _allocate(self):
        identity = _identity(str(self._new_id()))
        mutable_board_identity(identity)
        if (
            identity in self._items
            or identity in self._categories
            or identity in self._removed_categories
            or identity in self._markers
        ):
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
        mutable_board_identity(identity)
        item = self.get(identity)
        if type(revision) is not int or item.revision != revision or item.trashed != trashed:
            raise LibraryError("stale_revision")
        return item

    def categories(self):
        """Return user categories then protected Saved, never mutable dictionaries."""
        return tuple(self._categories[identity] for identity in self._category_order)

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
        self._category_order = (*self._category_order[:-1], category.id, SAVED_CATEGORY_ID)
        self.generation += 1
        return category

    def _generation(self, expected):
        if type(expected) is not int or expected != self.generation:
            raise LibraryError("stale_generation")

    def _editable_category(self, identity, revision):
        category = self._category(identity)
        if type(revision) is not int or revision != category.revision:
            raise LibraryError("stale_revision")
        if identity == SAVED_CATEGORY_ID:
            raise LibraryError("protected_category")
        return category

    def rename_category(self, identity, revision, name):
        """Rename metadata without rewriting item references or deleted snapshots."""
        category = self._editable_category(identity, revision)
        normalized = normalize_name(name)
        if any(
            other.id != identity and comparison_key(other.name) == comparison_key(normalized)
            for other in self._categories.values()
        ):
            raise LibraryError("duplicate_category")
        if normalized == category.name:
            return category
        renamed = replace(category, name=normalized, revision=category.revision + 1)
        self._categories = self._categories | {identity: renamed}
        self.generation += 1
        return renamed

    def delete_category(self, identity, revision, generation, *, disposition="empty"):
        """Atomically remove a confirmed category and keep or archive its active items.

        Generation fences membership changes after the confirmation was shown.
        Removed category metadata remains private recovery input, not a visible
        category or a sync tombstone. Already-deleted items retain their references.
        """
        self._generation(generation)
        category = self._editable_category(identity, revision)
        if type(disposition) is not str or disposition not in {"empty", "keep", "delete"}:
            raise LibraryError("invalid_disposition")
        members = tuple(
            item
            for item in self._items.values()
            if item.category_id == identity and not item.trashed
        )
        for item in members:
            mutable_board_identity(item.id)
        if members and disposition == "empty":
            raise LibraryError("category_not_empty")
        timestamp = self._timestamp() if members and disposition == "delete" else None
        changes = {}
        for item in members:
            if disposition == "keep":
                changes[item.id] = replace(
                    item, category_id=SAVED_CATEGORY_ID, revision=item.revision + 1
                )
            else:
                changes[item.id] = replace(
                    item,
                    trashed=True,
                    deleted_utc=timestamp,
                    deleted_category_name=category.name,
                    revision=item.revision + 1,
                )
        removed = replace(category, revision=category.revision + 1)
        position = self._category_order.index(identity)
        categories = {key: value for key, value in self._categories.items() if key != identity}
        items = self._items | changes
        order = tuple(key for key in self._category_order if key != identity)
        self._removed_categories = self._removed_categories | {identity: (removed, position)}
        self._categories, self._items, self._category_order = categories, items, order
        self.generation += 1
        return tuple(changes.values())

    @staticmethod
    def _permutation(identities, current):
        if type(identities) not in (tuple, list) or len(identities) != len(current):
            raise LibraryError("invalid_order")
        sequence = tuple(_identity(identity) for identity in identities)
        if len(set(sequence)) != len(sequence) or set(sequence) != set(current):
            raise LibraryError("invalid_order")
        return sequence

    def reorder_categories(self, identities, generation):
        """Apply a complete identity permutation; Saved must remain last."""
        self._generation(generation)
        order = self._permutation(identities, self._category_order)
        if order[-1] != SAVED_CATEGORY_ID:
            raise LibraryError("protected_category")
        if order == self._category_order:
            return
        self._category_order = order
        self.generation += 1

    def reorder_items(self, category_id, identities, generation):
        """Set an exact active category sequence using identities, never names.

        Category moves and reorders are separate operations. Generation rejects
        changes in membership or order since the visible sequence was captured.
        Recovery copies can share a slot; identity provides deterministic tie order.
        An explicit reorder gives the category fresh ranks in the prototype's
        flat Saved view; other categories retain their mutual relative order.
        """
        self._generation(generation)
        self._category(category_id)
        members = tuple(item for item in self.items() if item.category_id == category_id)
        current = tuple(item.id for item in members)
        order = self._permutation(identities, current)
        for identity in order:
            mutable_board_identity(identity)
        if order == current:
            return
        # Distinct slots are required when a recovery copy shares an existing
        # rank. Allocate fresh ranks only for this explicit ordering operation.
        changes = {
            identity: replace(
                self._items[identity],
                order=self._order + len(order) - index,
                revision=self._items[identity].revision + 1,
            )
            for index, identity in enumerate(order)
        }
        self._items = self._items | changes
        self._order += len(order)
        self.generation += 1

    def create(self, name, category_id, message):
        """Create a fresh logical item only after every input has been validated."""
        normalized = saved_board_name(name)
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
        saved_board_name(item.name)
        self._message(message)
        timestamp, recovery_id = self._timestamp(), self._allocate()
        recovery = replace(
            item,
            id=recovery_id,
            revision=1,
            trashed=True,
            deleted_utc=timestamp,
            deleted_category_name=self._category(item.category_id).name,
        )
        replacement = replace(
            item, message=message, captured_utc=timestamp, revision=item.revision + 1
        )
        self._items = self._items | {recovery.id: recovery, item.id: replacement}
        self.generation += 1
        return replacement, recovery

    def rename(self, identity, revision, name):
        """Rename without changing identity, order, content or category."""
        item = self._expected(identity, revision, trashed=False)
        normalized = saved_board_name(name)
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
            replace(
                item,
                trashed=True,
                deleted_utc=self._timestamp(),
                revision=item.revision + 1,
                deleted_category_name=self._category(item.category_id).name,
            )
        )

    def restore(self, identity, revision):
        """Restore by ID with a collision-safe name; never overwrite a newer item."""
        item = self._expected(identity, revision, trashed=True)
        saved_board_name(item.name)
        categories, order, removed = self._restored_category(item.category_id)
        name = self._recovery_name(item)
        restored = replace(
            item,
            name=name,
            trashed=False,
            deleted_utc=None,
            deleted_category_name=None,
            revision=item.revision + 1,
        )
        items = self._items | {item.id: restored}
        self._categories, self._category_order, self._removed_categories = (
            categories,
            order,
            removed,
        )
        self._items = items
        self.generation += 1
        return restored

    def _recovery_name(self, item):
        """Allow the catalog reference to add reserved names without duplicating restore."""
        occupied = {
            comparison_key(active.name) for active in self._items.values() if not active.trashed
        }
        return restored_name(item.name, occupied)

    def _restored_category(self, identity):
        if identity in self._categories:
            return self._categories, self._category_order, self._removed_categories
        previous = self._removed_categories.get(identity)
        if previous is None:
            raise LibraryError("category_missing")
        category, position = previous
        occupied = {comparison_key(value.name) for value in self._categories.values()}
        category = replace(
            category, name=restored_name(category.name, occupied), revision=category.revision + 1
        )
        categories = self._categories | {identity: category}
        position = min(position, len(self._category_order) - 1)
        order = (*self._category_order[:position], identity, *self._category_order[position:])
        removed = {key: value for key, value in self._removed_categories.items() if key != identity}
        return categories, order, removed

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
