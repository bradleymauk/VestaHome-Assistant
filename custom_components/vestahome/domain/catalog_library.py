"""Synchronous catalog lifecycle reference, not a SQL repository or installed API.

The user-only memory owner remains authoritative for shared user operations. This
extension has no I/O, tasks or side effects outside its owned immutable records.
Replacement and category reference cases are admitted with explicit consumer
scope, not complete cross-platform/runtime parity. Persistent admission must
prove outcomes independently before runtime wiring; never serialize this model.
"""

from dataclasses import dataclass, replace

from ._library_names import SAVED_CATEGORY_ID
from .graphic_catalog import GraphicCatalog
from .library import LibraryCategory, LibraryError, LibraryItem, MemoryLibrary, _identity
from .library_names import (
    comparison_key,
    mutable_board_identity,
    normalize_name,
    restored_name,
    revised_name,
    saved_board_name,
)
from .message import LogicalMessage


@dataclass(frozen=True, slots=True)
class CatalogOverlay:
    """Reference visibility/association metadata; no mutable original payload."""

    original_id: str
    revision: int = 1
    hidden: bool = False
    purged: bool = False
    replacement_id: str | None = None
    category_id: str | None = None
    order: int | None = None


@dataclass(frozen=True, slots=True, repr=False)
class CatalogGraphic:
    """Complete immutable memory-reference view, never a production page/cache."""

    id: str
    name: str
    category_id: str
    message: LogicalMessage
    revision: int
    order: int
    is_original: bool


@dataclass(frozen=True, slots=True, repr=False)
class CatalogReview:
    """Fence a complete existing preview, link and collection snapshot."""

    original_id: str
    catalog_revision: int
    overlay_revision: int
    generation: int
    linked_id: str | None
    linked_revision: int | None
    target_id: str | None
    message: LogicalMessage

    def __post_init__(self):
        _identity(self.original_id)
        for revision in (self.catalog_revision, self.overlay_revision):
            if type(revision) is not int or revision < 1:
                raise LibraryError("invalid_catalog_review")
        if type(self.generation) is not int or self.generation < 0:
            raise LibraryError("invalid_catalog_review")
        if self.linked_id is None:
            if self.linked_revision is not None or self.target_id is not None:
                raise LibraryError("invalid_catalog_review")
        else:
            _identity(self.linked_id)
            if type(self.linked_revision) is not int or self.linked_revision < 1:
                raise LibraryError("invalid_catalog_review")
            if self.target_id is not None and self.target_id != self.linked_id:
                raise LibraryError("invalid_catalog_review")
        if not isinstance(self.message, LogicalMessage):
            raise LibraryError("invalid_message")


class MemoryCatalogLibrary(MemoryLibrary):
    """Fresh, isolated reference collection with immutable package originals.

    Existing-store adoption and catalog upgrades are deliberately not implemented.
    There is no import/reset/repair fallback or runtime storage admission.
    The private SQL/HA owners do not instantiate this model.
    """

    def __init__(self, catalog, **kwargs):
        if not isinstance(catalog, GraphicCatalog):
            raise LibraryError("invalid_catalog")
        super().__init__(**kwargs)
        self.catalog = catalog
        self._originals = {asset.identity: asset for asset in catalog.assets}
        self._overlays = {identity: CatalogOverlay(identity) for identity in self._originals}
        self._categories = self._categories | {
            category.identity: LibraryCategory(category.identity, category.name)
            for category in catalog.categories
        }
        self._category_order = (
            *[category.identity for category in catalog.categories],
            SAVED_CATEGORY_ID,
        )
        self._slots = {
            asset.identity: len(catalog.assets) - index
            for index, asset in enumerate(catalog.assets)
        }
        self._order = len(catalog.assets)

    def _allocate(self):
        identity = super()._allocate()
        if identity in self._originals:
            raise LibraryError("identity_collision")
        return identity

    def overlay(self, original_id):
        """Return immutable state for an assigned original identity, never its label."""
        state = self._overlays.get(_identity(original_id))
        if state is None:
            raise LibraryError("original_missing")
        return state

    def original_name_match(self, name):
        """Reserved original lookup includes hidden and purged originals."""
        key = comparison_key(name)
        return next(
            (asset for asset in self.catalog.assets if comparison_key(asset.name) == key), None
        )

    def _linked_original(self, identity):
        return next(
            (state for state in self._overlays.values() if state.replacement_id == identity), None
        )

    def _put_overlay(self, state, **changes):
        updated = replace(state, revision=state.revision + 1, **changes)
        self._overlays = self._overlays | {state.original_id: updated}
        return updated

    def review_original(self, original_id):
        """Capture the existing original or active user replacement for confirmation."""
        state = self.overlay(original_id)
        linked = self.get(state.replacement_id) if state.replacement_id else None
        target = linked if linked is not None and not linked.trashed else None
        return CatalogReview(
            original_id,
            self.catalog.revision,
            state.revision,
            self.generation,
            state.replacement_id,
            linked.revision if linked else None,
            target.id if target else None,
            target.message if target else self._originals[original_id].message,
        )

    def replace_original(self, review, message):
        """Confirm one captured snapshot; retain prior replacement payload atomically."""
        if type(review) is not CatalogReview or review != self.review_original(review.original_id):
            raise LibraryError("stale_catalog_review")
        self._message(message)
        original, state = self._originals[review.original_id], self.overlay(review.original_id)
        saved_board_name(original.name)
        if self.catalog.asset(review.original_id).preset_key == "FullColorSolid":
            raise LibraryError("protected_name")
        if review.target_id is None:
            if self.find_name(original.name):
                raise LibraryError("catalog_reconciliation_required")
            categories, order, removed = self._restored_category(self._original_category(state))
            item = LibraryItem(
                self._allocate(),
                original.name,
                self._original_category(state),
                message,
                self._timestamp(),
                self._original_order(state),
            )
            self._items = self._items | {item.id: item}
            self._categories, self._category_order, self._removed_categories = (
                categories,
                order,
                removed,
            )
            self._order += 1
            self.generation += 1
            backup = None
        else:
            item, backup = super().overwrite(review.target_id, review.linked_revision, message)
        self._put_overlay(state, hidden=True, purged=False, replacement_id=item.id)
        return item, backup

    def _expected_original(self, identity, revision, generation):
        self._generation(generation)
        state = self.overlay(identity)
        if type(revision) is not int or revision != state.revision:
            raise LibraryError("stale_revision")
        return state

    def hide_original(self, identity, revision, generation):
        """Hide an immutable original; a repeated current request is a no-op."""
        state = self._expected_original(identity, revision, generation)
        if self.catalog.asset(identity).preset_key == "FullColorSolid":
            raise LibraryError("protected_name")
        if state.hidden:
            return state
        updated = self._put_overlay(state, hidden=True)
        self.generation += 1
        return updated

    def purge_original(self, identity, revision, generation):
        """Remove a hidden original from ordinary Deleted, never from the package."""
        state = self._expected_original(identity, revision, generation)
        if not state.hidden:
            raise LibraryError("invalid_lifecycle")
        if state.purged:
            return state
        updated = self._put_overlay(state, purged=True)
        self.generation += 1
        return updated

    def restore_original(self, identity, revision, generation):
        """Reveal the original and retain its active replacement under the same ID."""
        state = self._expected_original(identity, revision, generation)
        if not state.hidden:
            return state
        if state.purged:
            raise LibraryError("original_gone")
        categories, order, removed = self._restored_category(self._original_category(state))
        linked = self.get(state.replacement_id) if state.replacement_id else None
        if linked is not None and not linked.trashed:
            saved_board_name(linked.name)
            occupied = {comparison_key(asset.name) for asset in self.catalog.assets}
            occupied.update(comparison_key(item.name) for item in self.items())
            name = revised_name(linked.name, lambda key: key in occupied, len(occupied))
            super().rename(linked.id, linked.revision, name)
        else:
            self.generation += 1
        self._categories, self._category_order, self._removed_categories = (
            categories,
            order,
            removed,
        )
        return self._put_overlay(state, hidden=False, purged=False, replacement_id=None)

    def create(self, name, category_id, message):
        if self.original_name_match(name) is not None:
            raise LibraryError("catalog_confirmation_required")
        return super().create(name, category_id, message)

    def overwrite(self, identity, revision, message):
        if self._linked_original(identity) is not None:
            raise LibraryError("catalog_confirmation_required")
        return super().overwrite(identity, revision, message)

    def rename(self, identity, revision, name):
        item = self._expected(identity, revision, trashed=False)
        normalized = saved_board_name(name)
        original, state = self.original_name_match(normalized), self._linked_original(identity)
        if original is not None and original.preset_key == "FullColorSolid":
            raise LibraryError("protected_name")
        if original is not None and (state is None or state.original_id != original.identity):
            raise LibraryError("duplicate_name")
        restored_category = (
            self._restored_category(self._original_category(state))
            if state is not None and original is None
            else None
        )
        result = super().rename(identity, revision, normalized)
        if state is not None and result != item:
            if original is None:
                self._categories, self._category_order, self._removed_categories = restored_category
                self._put_overlay(state, hidden=False, purged=False, replacement_id=None)
            else:
                self._put_overlay(state)
        return result

    def delete(self, identity, revision):
        result = super().delete(identity, revision)
        if state := self._linked_original(identity):
            self._put_overlay(state)
        return result

    def _recovery_name(self, item):
        saved_board_name(item.name)
        state = self._linked_original(item.id)
        allowed = state.original_id if state is not None and state.hidden else None
        occupied = {
            comparison_key(asset.name) for asset in self.catalog.assets if asset.identity != allowed
        }
        occupied.update(
            comparison_key(active.name) for active in self._items.values() if not active.trashed
        )
        return restored_name(item.name, occupied)

    def restore(self, identity, revision):
        result = super().restore(identity, revision)
        if state := self._linked_original(identity):
            self._put_overlay(state)
        return result

    def purge(self, identity, revision):
        super().purge(identity, revision)
        if state := self._linked_original(identity):
            self._put_overlay(state, replacement_id=None)

    def move(self, identity, revision, category_id):
        previous = self._expected(identity, revision, trashed=False)
        result = super().move(identity, revision, category_id)
        if result != previous and (state := self._linked_original(identity)):
            self._put_overlay(state)
        return result

    def _original_category(self, state):
        return state.category_id or self._originals[state.original_id].category_id

    def _original_order(self, state):
        return state.order if state.order is not None else self._slots[state.original_id]

    def graphics(self, category_id):
        """Combine visible originals and active users for this reference category."""
        self._category(category_id)
        items = [
            CatalogGraphic(
                asset.identity,
                asset.name,
                self._original_category(state),
                asset.message,
                state.revision,
                self._original_order(state),
                True,
            )
            for asset in self.catalog.assets
            if not (state := self.overlay(asset.identity)).hidden
            and self._original_category(state) == category_id
        ]
        items.extend(
            CatalogGraphic(
                item.id, item.name, item.category_id, item.message, item.revision, item.order, False
            )
            for item in self.items()
            if item.category_id == category_id
        )
        return tuple(sorted(items, key=lambda item: (-item.order, item.id)))

    def move_original(self, identity, revision, generation, category_id):
        """Move original placement metadata only; installed content never changes."""
        state = self._expected_original(identity, revision, generation)
        category = self._category(category_id)
        if state.hidden:
            raise LibraryError("invalid_lifecycle")
        if self._original_category(state) == category.id:
            return state
        updated = self._put_overlay(state, category_id=category.id)
        self.generation += 1
        return updated

    def move_graphic_to_new_category(self, identity, revision, generation, name):
        """Validate category and source first, then publish both in one memory change."""
        self._generation(generation)
        identity = _identity(identity)
        state = (
            self._expected_original(identity, revision, generation)
            if identity in self._originals
            else None
        )
        item = None if state is not None else self._expected(identity, revision, trashed=False)
        if state is not None and state.hidden:
            raise LibraryError("invalid_lifecycle")
        normalized = normalize_name(name)
        if any(
            comparison_key(category.name) == comparison_key(normalized)
            for category in self.categories()
        ):
            raise LibraryError("duplicate_category")
        category = LibraryCategory(self._allocate(), normalized)
        moved = replace(item, category_id=category.id, revision=item.revision + 1) if item else None
        self._categories = self._categories | {category.id: category}
        self._category_order = (*self._category_order[:-1], category.id, SAVED_CATEGORY_ID)
        if state is not None:
            self._put_overlay(state, category_id=category.id)
        else:
            self._items = self._items | {item.id: moved}
            if linked := self._linked_original(item.id):
                self._put_overlay(linked)
        self.generation += 1
        return category, self.overlay(identity) if state is not None else moved

    def reorder_items(self, category_id, identities, generation):
        """Apply an exact combined visible permutation, excluding hidden/Deleted IDs."""
        self._generation(generation)
        current = tuple(item.id for item in self.graphics(category_id))
        order = self._permutation(identities, current)
        for identity in order:
            mutable_board_identity(identity)
        if order == current:
            return
        overlays, items = self._overlays.copy(), self._items.copy()
        for index, identity in enumerate(order):
            rank = self._order + len(order) - index
            if identity in self._originals:
                state = overlays[identity]
                overlays[identity] = replace(state, order=rank, revision=state.revision + 1)
            else:
                item = items[identity]
                items[identity] = replace(item, order=rank, revision=item.revision + 1)
                if linked := self._linked_original(identity):
                    overlays[linked.original_id] = replace(linked, revision=linked.revision + 1)
        self._overlays, self._items = overlays, items
        self._order += len(order)
        self.generation += 1

    def delete_category(self, identity, revision, generation, *, disposition="empty"):
        """Stage original visibility/placement and user lifecycle changes together."""
        self._generation(generation)
        category = self._editable_category(identity, revision)
        if type(disposition) is not str or disposition not in {"empty", "keep", "delete"}:
            raise LibraryError("invalid_disposition")
        originals = tuple(
            state for state in self._overlays.values() if self._original_category(state) == identity
        )
        members = tuple(item for item in self.items() if item.category_id == identity)
        if disposition == "empty" and (members or any(not state.hidden for state in originals)):
            raise LibraryError("category_not_empty")
        # Match the Windows keep/empty path: all original assignments move to
        # Saved, even hidden ones; already-Deleted user records stay untouched.
        keep = disposition != "delete"
        timestamp = self._timestamp() if members and not keep else None
        overlays, changes = self._overlays.copy(), {}
        for state in originals:
            if keep or self.catalog.asset(state.original_id).preset_key == "FullColorSolid":
                overlays[state.original_id] = replace(
                    state, category_id=SAVED_CATEGORY_ID, revision=state.revision + 1
                )
            elif not state.hidden:
                overlays[state.original_id] = replace(
                    state, hidden=True, revision=state.revision + 1
                )
        for item in members:
            changes[item.id] = (
                replace(item, category_id=SAVED_CATEGORY_ID, revision=item.revision + 1)
                if keep
                else replace(
                    item,
                    trashed=True,
                    deleted_utc=timestamp,
                    deleted_category_name=category.name,
                    revision=item.revision + 1,
                )
            )
            if linked := self._linked_original(item.id):
                current = overlays[linked.original_id]
                overlays[linked.original_id] = replace(
                    current, revision=max(current.revision, linked.revision + 1)
                )
        removed = replace(category, revision=category.revision + 1)
        position = self._category_order.index(identity)
        categories = {key: value for key, value in self._categories.items() if key != identity}
        order = tuple(key for key in self._category_order if key != identity)
        retained = self._removed_categories | {identity: (removed, position)}
        self._categories, self._category_order, self._removed_categories = (
            categories,
            order,
            retained,
        )
        self._items, self._overlays = self._items | changes, overlays
        self.generation += 1
        return tuple(changes.values())
