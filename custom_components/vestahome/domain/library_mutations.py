"""User Library rules over transaction-scoped record primitives, never SQL or HA.

The caller owns atomic admission/commit/rollback. Unlike the memory reference,
this command owner requires only the affected records and indexed name probes.
"""

from dataclasses import replace
from datetime import UTC, datetime

from ._library_names import SAVED_CATEGORY_ID
from .library import LibraryCategory, LibraryError, LibraryItem, _identity
from .library_names import (
    comparison_key,
    mutable_board_identity,
    normalize_name,
    recovery_name,
    saved_board_name,
)
from .message import LogicalMessage, NoteMessage

MAX_RECOVERY_SELECTION = 64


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

    def _free_name(self, name, *, category=False, excluding=None, product="Flagship"):
        normalized = normalize_name(name) if category else saved_board_name(name)
        if self.records.name_exists(
            comparison_key(normalized), category=category, excluding=excluding, product=product
        ):
            raise LibraryError("duplicate_category" if category else "duplicate_name")
        return normalized

    def add_category(self, name):
        normalized = self._free_name(name, category=True)
        category = LibraryCategory(self._allocate(), normalized)
        self.records.activate_category(category)
        return category

    def rename_category(self, identity, revision, name):
        category = self._category(identity, revision, editable=True)
        normalized = self._free_name(name, category=True, excluding=identity)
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

    def rename(self, identity, revision, name):
        item = self._expected(identity, revision, trashed=False)
        normalized = self._free_name(name, excluding=identity, product=item.device_type)
        if normalized == item.name:
            return item
        return self._write(replace(item, name=normalized, revision=item.revision + 1))

    def move(self, identity, revision, category_id):
        item = self._expected(identity, revision, trashed=False)
        category = self._category(category_id)
        if item.category_id == category.id:
            return item
        return self._write(replace(item, category_id=category.id, revision=item.revision + 1))

    def edit(self, identity, revision, name, category_id):
        """Commit a Saved edit and its WPF-compatible date as one revision."""
        return self._edit(identity, revision, name, category_id, recapture=True)

    def _edit(self, identity, revision, name, category_id, *, recapture):
        item = self._expected(identity, revision, trashed=False)
        category = self._category(category_id)
        normalized = self._free_name(name, excluding=identity, product=item.device_type)
        timestamp = self._timestamp() if recapture else item.captured_utc
        if (normalized, category.id, timestamp) == (item.name, item.category_id, item.captured_utc):
            return item
        return self._write(
            replace(
                item,
                name=normalized,
                category_id=category.id,
                captured_utc=timestamp,
                revision=item.revision + 1,
            )
        )

    def delete(self, identity, revision):
        item = self._expected(identity, revision, trashed=False)
        return self._write(
            replace(
                item,
                trashed=True,
                deleted_utc=self._timestamp(),
                deleted_category_name=self._category(item.category_id).name,
                revision=item.revision + 1,
            )
        )

    def move_to_new_category(self, identity, revision, name):
        """Create and move in the caller's single transaction, or change neither."""
        item = self._expected(identity, revision, trashed=False)
        category = self.add_category(name)
        moved = self._write(replace(item, category_id=category.id, revision=item.revision + 1))
        return category, moved

    def _recovered_name(self, name, *, category=False, product="Flagship"):
        return recovery_name(
            name,
            lambda key: self.records.name_exists(key, category=category, product=product),
            self.records.namespace_count(category=category),
        )

    def restore(self, identity, revision):
        item = self._expected(identity, revision, trashed=True)
        saved_board_name(item.name)
        category, position, active = self.records.category_state(item.category_id)
        if not active:
            category = replace(
                category,
                name=self._recovered_name(category.name, category=True),
                revision=category.revision + 1,
            )
            self.records.activate_category(category, position=position)
        restored = replace(
            item,
            name=self._recovered_name(item.name, product=item.device_type),
            trashed=False,
            deleted_utc=None,
            deleted_category_name=None,
            revision=item.revision + 1,
        )
        return self._write(restored)

    def _recovery_selection(
        self, identities, generation, *, error_code="invalid_recovery_selection"
    ):
        if type(generation) is not int or generation != self.records.generation:
            raise LibraryError("stale_generation")
        if (
            type(identities) not in (list, tuple)
            or not 1 <= len(identities) <= MAX_RECOVERY_SELECTION
        ):
            raise LibraryError(error_code)
        selected = tuple(_identity(identity) for identity in identities)
        if len(set(selected)) != len(selected):
            raise LibraryError(error_code)
        return selected

    def restore_selected(self, identities, generation):
        """Restore exactly a bounded captured selection in the owning transaction."""
        selected = self._recovery_selection(identities, generation)
        items = [self.records.item(identity) for identity in selected]
        if any(not item.trashed for item in items):
            raise LibraryError("invalid_recovery_selection")
        for item in items:
            self.restore(item.id, item.revision)
        return len(items)

    def delete_selected(self, identities, generation):
        """Archive exactly the reviewed active user records, never originals."""
        selected = self._recovery_selection(
            identities, generation, error_code="invalid_saved_selection"
        )
        items = [self.records.item(identity) for identity in selected]
        if any(item.trashed for item in items):
            raise LibraryError("invalid_saved_selection")
        # Admit the entire batch before the first write. Catalog subclasses keep
        # each linked overlay change inside this same receipted transaction.
        for item in items:
            self.delete(item.id, item.revision)
        return len(items)

    def purge(self, identity, revision):
        item = self._expected(identity, revision, trashed=True)
        self.records.purge(item.id, item.revision + 1)

    def purge_selected(self, identities, generation):
        """Purge only an admitted Deleted selection in the caller's transaction."""
        selected = self._recovery_selection(
            identities, generation, error_code="invalid_deleted_selection"
        )
        items = [self.records.item(identity) for identity in selected]
        if any(not item.trashed for item in items):
            raise LibraryError("invalid_deleted_selection")
        for item in items:
            self.purge(item.id, item.revision)
        return len(items)

    def delete_category(self, identity, revision, generation, *, disposition="empty"):
        if type(generation) is not int or generation != self.records.generation:
            raise LibraryError("stale_generation")
        category = self._category(identity, revision, editable=True)
        if type(disposition) is not str or disposition not in {"empty", "keep", "delete"}:
            raise LibraryError("invalid_disposition")
        count = self.records.member_count(identity)
        if count and disposition == "empty":
            raise LibraryError("category_not_empty")
        timestamp = self._timestamp() if count and disposition == "delete" else None
        self.records.retire_members(category, disposition, timestamp)
        self.records.deactivate_category(replace(category, revision=category.revision + 1))
        return count

    def _write(self, item):
        self.records.write_item(item)
        return item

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

    def reorder_items(self, category_id, identities, generation):
        self._category(category_id)
        order = self._order(identities, self.records.member_count(category_id), generation)
        for identity in order:
            mutable_board_identity(identity)
        previous, changed = None, False
        for identity in order:
            key = self.records.member_key(category_id, identity)
            changed |= previous is not None and previous >= key
            previous = key
        if changed:
            self.records.reorder_items(order)
