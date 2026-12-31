"""User Library rules over transaction-scoped record primitives, never SQL or HA.

The caller owns atomic admission/commit/rollback. Unlike the memory reference,
this command owner requires only the affected records and indexed name probes.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime

from ._library_names import SAVED_CATEGORY_ID
from .library import LibraryCategory, LibraryError, LibraryItem, _identity
from .library_names import (
    comparison_key,
    mutable_board_identity,
    normalize_name,
    saved_board_name,
)
from .message import LogicalMessage, NoteMessage

MAX_RECOVERY_SELECTION = 64


@dataclass(frozen=True, slots=True, repr=False)
class BoardMutationRecord:
    """Exact Board metadata needed for edits and lifecycle settlement."""

    id: str
    name: str
    category_id: str
    captured_utc: str
    revision: int
    device_type: str
    trashed: bool
    deleted_utc: str | None
    deleted_category_name: str | None

    @classmethod
    def from_metadata(cls, row):
        return cls(**{key: value for key, value in row.items() if key in cls.__slots__})


class LibraryMutations:
    """Apply rules through a caller-owned unit of work; never report commit here."""

    def __init__(self, records, *, new_id, now):
        self.records, self.new_id, self.now = records, new_id, now

    def _allocate(self):
        identity = _identity(str(self.new_id()))
        mutable_board_identity(identity)
        if self.records.identity_exists(identity):
            raise LibraryError("identity_collision")
        return identity

    def set_tags(self, identity, revision, tags):
        from .hashtags import HashtagSet

        if not isinstance(tags, HashtagSet):
            raise LibraryError("invalid_hashtags")
        item = self._expected(identity, revision, trashed=False)
        updated = replace(item, revision=item.revision + 1, tags=tags)
        self.records.write_item(updated)
        return updated

    def _timestamp(self):
        value = self.now()
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise LibraryError("invalid_clock")
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")

    def _message(self, message):
        if isinstance(message, LogicalMessage):
            return "Flagship"
        if self.records.products and isinstance(message, NoteMessage):
            return "Note"
        raise LibraryError("invalid_message")

    def _expected(self, identity, revision, *, trashed):
        mutable_board_identity(identity)
        item = self.records.item(_identity(identity))
        if type(revision) is not int or revision != item.revision or item.trashed != trashed:
            raise LibraryError("stale_revision")
        return item

    def _category(self, identity, revision=None, *, editable=False):
        category = self.records.category(_identity(identity))
        if editable:
            if type(revision) is not int or revision != category.revision:
                raise LibraryError("stale_revision")
            if identity == SAVED_CATEGORY_ID:
                raise LibraryError("protected_category")
        return category

    def _free_name(self, name, *, product, excluding=None):
        normalized = saved_board_name(name)
        if self.records.name_exists(
            comparison_key(normalized), excluding=excluding, product=product
        ):
            raise LibraryError("duplicate_name")
        return normalized

    def _free_category_name(self, name, *, excluding=None):
        normalized = normalize_name(name)
        if self.records.name_exists(comparison_key(normalized), category=True, excluding=excluding):
            raise LibraryError("duplicate_category")
        return normalized

    def add_category(self, name):
        normalized = self._free_category_name(name)
        category = LibraryCategory(self._allocate(), normalized)
        self.records.activate_category(category)
        return category

    def rename_category(self, identity, revision, name):
        category = self._category(identity, revision, editable=True)
        normalized = self._free_category_name(name, excluding=identity)
        if normalized == category.name:
            return category
        renamed = replace(category, name=normalized, revision=category.revision + 1)
        self.records.rename_category(renamed)
        return renamed

    def create(self, name, category_id, message):
        name = saved_board_name(name)
        category = self._category(category_id)
        product = self._message(message)
        name = self._free_name(name, product=product)
        item = LibraryItem(
            self._allocate(),
            name,
            category.id,
            message,
            self._timestamp(),
            self.records.new_rank(),
            device_type=product,
        )
        self.records.write_item(item)
        return item

    def overwrite(self, identity, revision, message):
        item = self._expected(identity, revision, trashed=False)
        saved_board_name(item.name)
        if self._message(message) != item.device_type:
            raise LibraryError("invalid_message")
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
        self.records.write_item(recovery)
        self.records.write_item(replacement)
        return replacement, recovery

    def _apply_edit(self, item, normalized, category, *, recapture):
        """Settle metadata once after the appropriate catalog namespace checks."""
        timestamp = self._timestamp() if recapture else item.captured_utc
        if (normalized, category.id, timestamp) == (item.name, item.category_id, item.captured_utc):
            return item
        return self._write_metadata(
            item, name=normalized, category_id=category.id, captured_utc=timestamp
        )

    def delete(self, identity, revision):
        return self._delete_record(self._expected(identity, revision, trashed=False))

    def _delete_record(self, item):
        return self._write_lifecycle(
            item,
            trashed=True,
            deleted_utc=self._timestamp(),
            deleted_category_name=self._category(item.category_id).name,
        )

    def board_selection(self, identities, generation):
        """Validate a bounded Board selection against the transaction's generation."""
        if type(generation) is not int or generation != self.records.generation:
            raise LibraryError("stale_generation")
        if (
            type(identities) not in (list, tuple)
            or not 1 <= len(identities) <= MAX_RECOVERY_SELECTION
        ):
            raise LibraryError("invalid_recovery_selection")
        selected = tuple(_identity(identity) for identity in identities)
        if len(set(selected)) != len(selected):
            raise LibraryError("invalid_recovery_selection")
        return selected

    def purge(self, identity, revision):
        item = self._expected(identity, revision, trashed=True)
        self.records.purge(item.id, item.revision + 1)

    def _write(self, item):
        self.records.write_item(item)
        return item

    def _write_lifecycle(self, item, **fields):
        updated = replace(item, **fields, revision=item.revision + 1)
        self.records.write_item_lifecycle(updated, item.revision)
        return updated

    def _write_metadata(self, item, **fields):
        updated = replace(item, **fields, revision=item.revision + 1)
        self.records.write_item_metadata(item, updated)
        return updated

    def _order(self, identities, expected_count, generation):
        if type(generation) is not int or generation != self.records.generation:
            raise LibraryError("stale_generation")
        if type(identities) not in (tuple, list) or len(identities) != expected_count:
            raise LibraryError("invalid_order")
        order = tuple(_identity(value) for value in identities)
        if len(set(order)) != len(order):
            raise LibraryError("invalid_order")
        return order

    def reorder_categories(self, identities, generation):
        order = self._order(identities, self.records.namespace_count(category=True), generation)
        if order[-1] != SAVED_CATEGORY_ID:
            raise LibraryError("protected_category")
        changed = False
        for position, identity in enumerate(order):
            try:
                self._category(identity)
            except LibraryError:
                raise LibraryError("invalid_order") from None
            changed |= self.records.category_state(identity)[1] != position
        if changed:
            self.records.reorder_categories(order)
