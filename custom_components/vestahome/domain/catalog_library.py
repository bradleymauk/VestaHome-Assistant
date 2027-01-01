"""Catalog overlay metadata and validation for reviewed replacements."""

from dataclasses import dataclass

from .library import LibraryError, _identity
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
