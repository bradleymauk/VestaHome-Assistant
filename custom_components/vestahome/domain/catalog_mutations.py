"""Record-oriented catalog lifecycle rules; no SQL, HA or collection cache.

This private candidate requires an owning transaction that rolls back every
failure and advances generation once after a changed command. Runtime receipts,
combined paging and deployment admission remain separate.
"""

from contextlib import contextmanager
from dataclasses import replace
from itertools import islice

from ._library_names import SAVED_CATEGORY_ID
from .catalog_library import CatalogReview
from .library import LibraryError, LibraryItem, _identity
from .library_mutations import BoardMutationRecord, LibraryMutations
from .library_names import (
    LibraryNameError,
    comparison_key,
    mutable_board_identity,
    normalize_name,
    recovery_candidates,
    revised_name,
    saved_board_name,
)
from .message import NoteMessage


class CatalogMutations(LibraryMutations):
    """Reuse user-record rules while guarding the immutable original namespace."""

    def __init__(self, catalog, *, new_id, now):
        super().__init__(catalog.records, new_id=new_id, now=now)
        self.catalog = catalog
        self._restore_hints = None

    @contextmanager
    def restore_name_batch(self):
        """Retain occupied-prefix proofs only while restores add active names."""
        if self._restore_hints is not None:
            raise LibraryError("invalid_operation")
        self._restore_hints = {}
        try:
            yield
        finally:
            self._restore_hints = None

    def _original(self, name):
        key = comparison_key(name)
        return next(
            (asset for asset in self.catalog.catalog.assets if comparison_key(asset.name) == key),
            None,
        )

    def _allocate(self):
        self.catalog.guard()
        identity = super()._allocate()
        if any(asset.identity == identity for asset in self.catalog.catalog.assets):
            raise LibraryError("identity_collision")
        return identity

    def _expected(self, identity, revision, *, trashed):
        self.catalog.guard()
        return super()._expected(identity, revision, trashed=trashed)

    def _category(self, identity, revision=None, *, editable=False):
        self.catalog.guard()
        return super()._category(identity, revision, editable=editable)

    def _restore_category(self, identity):
        category, position, active = self.records.category_state(identity)
        if not active:
            self.records.activate_category(
                replace(
                    category,
                    name=self._recovered_name(category.name, category=True),
                    revision=category.revision + 1,
                ),
                position=position,
            )

    def _recovered_name(self, name, *, category=False, allowed=None, product="Flagship"):
        if product == "Note":
            return super()._recovered_name(name, category=category, product=product)
        if category:
            return super()._recovered_name(name, category=True)
        reserved = {
            comparison_key(asset.name)
            for asset in self.catalog.catalog.assets
            if asset.identity != allowed
        }
        normalized = normalize_name(name)

        def occupied(key):
            return key in reserved or self.records.name_exists(key)

        # The count only bounds suffix allocation after a collision. Keep the
        # normal restore to one fresh, owner-scoped occupancy proof.
        if not occupied(comparison_key(normalized)):
            return normalized
        hint = (self.records.name_namespace, normalized, allowed)
        start = self._restore_hints.get(hint, 1) if self._restore_hints is not None else 1
        candidates = recovery_candidates(
            normalized, self.records.namespace_count() + len(reserved), start=start
        )
        next(candidates)  # The original name already has a fresh occupancy proof.
        number = start
        while block := list(islice(candidates, 8)):
            keys = [comparison_key(candidate) for candidate in block]
            query = [key for key in keys if key not in reserved]
            present = self.records.existing_name_keys(query) if query else frozenset()
            for candidate, key in zip(block, keys, strict=True):
                if key not in reserved and key not in present:
                    if self._restore_hints is not None:
                        # The successful candidate is not cached as occupied;
                        # the next restore must prove it again after the write.
                        self._restore_hints[hint] = number
                    return candidate
                number += 1
        raise LibraryNameError()

    def review_original(self, identity):
        state = self.catalog.get(identity)
        linked = self.records.item(state.replacement_id) if state.replacement_id else None
        target = linked if linked is not None and not linked.trashed else None
        return CatalogReview(
            identity,
            self.catalog.catalog.revision,
            state.revision,
            self.records.generation,
            state.replacement_id,
            linked.revision if linked else None,
            target.id if target else None,
            target.message if target else self.catalog.catalog.asset(identity).message,
        )

    def replace_original(self, review, message):
        if type(review) is not CatalogReview or review != self.review_original(review.original_id):
            raise LibraryError("stale_catalog_review")
        self._message(message)
        state = self.catalog.get(review.original_id)
        original = self.catalog.catalog.asset(review.original_id)
        saved_board_name(original.name)
        if original.preset_key == "FullColorSolid":
            raise LibraryError("protected_name")
        if review.target_id is None:
            if self.records.name_exists(comparison_key(original.name)):
                raise LibraryError("catalog_reconciliation_required")
            identity, timestamp = self._allocate(), self._timestamp()
            self._restore_category(state.category_id)
            item = LibraryItem(
                identity, original.name, state.category_id, message, timestamp, state.order
            )
            self.records.new_rank()
            self.records.write_item(item)
            backup = None
        else:
            item, backup = super().overwrite(review.target_id, review.linked_revision, message)
        self.catalog.update(state, hidden=True, purged=False, replacement_id=item.id)
        return item, backup

    def create(self, name, category_id, message):
        if not isinstance(message, NoteMessage) or self.catalog.note_color_field:
            original = self._original(name)
            if original is not None:
                if original.preset_key == "FullColorSolid" and self.catalog.note_color_field:
                    raise LibraryError("protected_name")
                raise LibraryError("catalog_confirmation_required")
        return super().create(name, category_id, message)

    def overwrite(self, identity, revision, message):
        if self.catalog.linked(identity) is not None:
            raise LibraryError("catalog_confirmation_required")
        return super().overwrite(identity, revision, message)

    def rename(self, identity, revision, name):
        item = self._expected(identity, revision, trashed=False)
        return self._edit_record(item, name, item.category_id, recapture=False)

    def edit_saved_metadata(self, identity, revision, *, name=None, category_id=None):
        """Edit the exact active Board with the same catalog rules as full records."""
        item = self._expected_active_metadata(identity, revision)
        return self._edit_record(
            item,
            item.name if name is None else name,
            item.category_id if category_id is None else category_id,
            recapture=name is not None and category_id is not None,
        )

    def _expected_active_metadata(self, identity, revision):
        mutable_board_identity(identity)
        row = self.records.item_metadata(identity)
        if row["trashed"] or type(revision) is not int or row["revision"] != revision:
            raise LibraryError("stale_revision")
        return BoardMutationRecord.from_metadata(row)

    def _edit_record(self, item, name, category_id, *, recapture):
        """Edit one saved copy, including rename-away/link effects, atomically."""
        if item.device_type == "Note":
            if self.catalog.note_color_field and self._original(name) is not None:
                raise LibraryError("protected_name")
            return super()._edit_record(item, name, category_id, recapture=recapture)
        self._category(category_id)
        normalized = saved_board_name(name)
        original = self._original(normalized)
        state = self.catalog.linked(item.id, metadata_only=isinstance(item, BoardMutationRecord))
        if original is not None and original.preset_key == "FullColorSolid":
            raise LibraryError("protected_name")
        if original is not None and (state is None or state.original_id != original.identity):
            raise LibraryError("duplicate_name")
        self._free_name(normalized, excluding=item.id)
        if state is not None and normalized != item.name and original is None:
            self._restore_category(state.category_id)
            self.catalog.update(state, hidden=False, purged=False, replacement_id=None)
        result = super()._edit_record(item, normalized, category_id, recapture=recapture)
        if state is not None and result != item and original is not None:
            self.catalog.update(state)
        return result

    def delete(self, identity, revision):
        state = self.catalog.linked(identity)
        result = super().delete(identity, revision)
        if state is not None:
            self.catalog.update(state)
        return result

    def move(self, identity, revision, category_id):
        previous = self._expected(identity, revision, trashed=False)
        return self._edit_record(previous, previous.name, category_id, recapture=False)

    def restore(self, identity, revision):
        item = self._expected(identity, revision, trashed=True)
        if item.device_type == "Note":
            return super()._restore_record(item)
        state = self.catalog.linked(identity)
        result = self._restore_catalog_record(item, state)
        if state is not None:
            self.catalog.update(state)
        return result

    def _restore_catalog_record(self, item, state=None):
        saved_board_name(item.name)
        self._restore_category(item.category_id)
        allowed = state.original_id if state is not None and state.hidden else None
        return self._write_lifecycle(
            item,
            name=self._recovered_name(item.name, allowed=allowed),
            trashed=False,
            deleted_utc=None,
            deleted_category_name=None,
        )

    def change_saved_lifecycle(self, command, metadata, revision, *, use_saved_category=False):
        """Mutate an admitted unlinked Board using its exact metadata row."""
        item = BoardMutationRecord.from_metadata(metadata)
        mutable_board_identity(item.id)
        if (
            type(revision) is not int
            or revision != item.revision
            or item.trashed != (command != "delete")
        ):
            raise LibraryError("stale_revision")
        if command == "delete":
            return self._delete_record(item)
        if command == "purge":
            self.records.purge(item.id, item.revision + 1)
            return None
        if command != "restore":
            raise LibraryError("invalid_operation")
        if use_saved_category:
            item = replace(item, category_id=SAVED_CATEGORY_ID)
        return (
            super()._restore_record(item)
            if item.device_type == "Note"
            else self._restore_catalog_record(item)
        )

    def purge(self, identity, revision):
        self._expected(identity, revision, trashed=True)
        state = self.catalog.linked(identity)
        if state is not None:
            self.catalog.update(state, replacement_id=None)
        super().purge(identity, revision)

    def restore_original(self, identity, revision, generation):
        state = self.catalog._expected(identity, revision, generation)
        if not state.hidden:
            return state
        if state.purged:
            raise LibraryError("original_gone")
        self._restore_category(state.category_id)
        linked = self.records.item(state.replacement_id) if state.replacement_id else None
        if linked is not None and not linked.trashed:
            saved_board_name(linked.name)
            reserved = {comparison_key(asset.name) for asset in self.catalog.catalog.assets}
            name = revised_name(
                linked.name,
                lambda key: key in reserved or self.records.name_exists(key),
                self.records.namespace_count() + len(reserved),
            )
            # Detach before renaming: catalog validation requires a linked
            # replacement to retain its reserved name until the link is gone.
            updated = self.catalog.update(state, hidden=False, purged=False, replacement_id=None)
            self._write(replace(linked, name=name, revision=linked.revision + 1))
            return updated
        return self.catalog.update(state, hidden=False, purged=False, replacement_id=None)

    def purge_original(self, identity, revision, generation):
        state = self.catalog._expected(identity, revision, generation)
        if not state.hidden:
            raise LibraryError("invalid_lifecycle")
        return state if state.purged else self.catalog.update(state, purged=True)

    def hide_original(self, identity, revision, generation):
        return self.catalog.hide_original(identity, revision, generation)

    def move_original(self, identity, revision, generation, category_id):
        return self.catalog.move_original(identity, revision, generation, category_id)

    def delete_category(self, identity, revision, generation, *, disposition="empty"):
        self.catalog.guard()
        if type(generation) is not int or generation != self.records.generation:
            raise LibraryError("stale_generation")
        category = self._category(identity, revision, editable=True)
        if type(disposition) is not str or disposition not in {"empty", "keep", "delete"}:
            raise LibraryError("invalid_disposition")
        count = self.records.member_count(identity)
        if disposition == "empty" and (count or self.catalog.visible_count(identity)):
            raise LibraryError("category_not_empty")
        timestamp = self._timestamp() if count and disposition == "delete" else None
        self.catalog.retire_category(category, disposition, timestamp)
        self.records.deactivate_category(replace(category, revision=category.revision + 1))
        return count

    def reorder_items(self, category_id, identities, generation):
        self._category(category_id)
        count = self.records.member_count(category_id) + self.catalog.visible_count(category_id)
        order = self._order(identities, count, generation)
        for identity in order:
            mutable_board_identity(identity)
        previous, changed = None, False
        for identity in order:
            key = self.catalog.member_key(category_id, identity)
            changed |= previous is not None and previous >= key
            previous = key
        if changed:
            self.catalog.reorder(order)

    def move_graphic_to_new_category(self, identity, revision, generation, name):
        self.catalog.guard()
        if type(generation) is not int or generation != self.records.generation:
            raise LibraryError("stale_generation")
        identity = _identity(identity)
        original = any(asset.identity == identity for asset in self.catalog.catalog.assets)
        if original:
            state = self.catalog._expected(identity, revision, generation)
            if state.hidden:
                raise LibraryError("invalid_lifecycle")
        else:
            self._expected(identity, revision, trashed=False)
        category = self.add_category(name)
        moved = (
            self.catalog.move_original(identity, revision, generation, category.id)
            if original
            else self.move(identity, revision, category.id)
        )
        return category, moved

    def move_to_new_category(self, identity, revision, name):
        item = self._expected_active_metadata(identity, revision)
        category = self.add_category(name)
        return category, self._edit_record(item, item.name, category.id, recapture=False)
