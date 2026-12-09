"""Record-oriented catalog lifecycle rules; no SQL, HA or collection cache.

This private candidate requires an owning transaction that rolls back every
failure and advances generation once after a changed command. Runtime receipts,
combined paging and deployment admission remain separate.
"""

from contextlib import contextmanager
from dataclasses import replace
from itertools import islice

from .catalog_library import CatalogReview
from .library import LibraryError, LibraryItem, _identity
from .library_mutations import LibraryMutations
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
        if not isinstance(message, NoteMessage) and self._original(name) is not None:
            raise LibraryError("catalog_confirmation_required")
        return super().create(name, category_id, message)

    def overwrite(self, identity, revision, message):
        if self.catalog.linked(identity) is not None:
            raise LibraryError("catalog_confirmation_required")
        return super().overwrite(identity, revision, message)

    def rename(self, identity, revision, name):
        item = self._expected(identity, revision, trashed=False)
        return self._edit(identity, revision, name, item.category_id, recapture=False)

    def _edit(self, identity, revision, name, category_id, *, recapture):
        """Edit one saved copy, including rename-away/link effects, atomically."""
        item = self._expected(identity, revision, trashed=False)
        if isinstance(item.message, NoteMessage):
            return super()._edit(identity, revision, name, category_id, recapture=recapture)
        self._category(category_id)
        normalized = saved_board_name(name)
        original, state = self._original(normalized), self.catalog.linked(identity)
        if original is not None and original.preset_key == "FullColorSolid":
            raise LibraryError("protected_name")
        if original is not None and (state is None or state.original_id != original.identity):
            raise LibraryError("duplicate_name")
        self._free_name(normalized, excluding=identity)
        if state is not None and normalized != item.name and original is None:
            self._restore_category(state.category_id)
            self.catalog.update(state, hidden=False, purged=False, replacement_id=None)
        result = super()._edit(identity, revision, normalized, category_id, recapture=recapture)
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
        return self._edit(identity, revision, previous.name, category_id, recapture=False)

    def restore(self, identity, revision):
        item = self._expected(identity, revision, trashed=True)
        if item.device_type == "Note":
            return LibraryMutations.restore(self, identity, revision)
        saved_board_name(item.name)
        state = self.catalog.linked(identity)
        self._restore_category(item.category_id)
        allowed = state.original_id if state is not None and state.hidden else None
        result = self._write(
            replace(
                item,
                name=self._recovered_name(item.name, allowed=allowed),
                trashed=False,
                deleted_utc=None,
                deleted_category_name=None,
                revision=item.revision + 1,
            )
        )
        if state is not None:
            self.catalog.update(state)
        return result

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

    def restore_selected(self, identities, generation):
        """Restore originals first, then user records, preserving both when linked."""
        self.catalog.guard()
        selected = self._recovery_selection(identities, generation)
        original_ids = {asset.identity for asset in self.catalog.catalog.assets}
        originals, items = [], []
        for identity in selected:
            if identity in original_ids:
                state = self.catalog.get(identity)
                if not state.hidden or state.purged:
                    raise LibraryError("invalid_recovery_selection")
                originals.append(state)
            else:
                item = self.records.item(identity)
                if not item.trashed:
                    raise LibraryError("invalid_recovery_selection")
                items.append(item)
        # Detach original associations before restoring selected user copies.
        # A selected linked copy then receives a free recovery name rather than
        # being restored and immediately archived again by its original.
        for state in originals:
            self.restore_original(state.original_id, state.revision, generation)
        with self.restore_name_batch():
            for item in items:
                self.restore(item.id, item.revision)
        return len(selected)

    def purge_original(self, identity, revision, generation):
        state = self.catalog._expected(identity, revision, generation)
        if not state.hidden:
            raise LibraryError("invalid_lifecycle")
        return state if state.purged else self.catalog.update(state, purged=True)

    def purge_selected(self, identities, generation):
        """Purge selected overlays/user payloads only, never active replacements."""
        self.catalog.guard()
        selected = self._recovery_selection(
            identities, generation, error_code="invalid_deleted_selection"
        )
        original_ids = {asset.identity for asset in self.catalog.catalog.assets}
        originals, items = [], []
        for identity in selected:
            if identity in original_ids:
                state = self.catalog.get(identity)
                if not state.hidden or state.purged:
                    raise LibraryError("invalid_deleted_selection")
                originals.append(state)
            else:
                item = self.records.item(identity)
                if not item.trashed:
                    raise LibraryError("invalid_deleted_selection")
                items.append(item)
        for state in originals:
            self.purge_original(state.original_id, state.revision, generation)
        for item in items:
            self.purge(item.id, item.revision)
        return len(selected)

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
        self._expected(identity, revision, trashed=False)
        category = self.add_category(name)
        return category, self.move(identity, revision, category.id)
