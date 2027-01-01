"""Product-scoped Board page plans and typed Note mutation payloads."""

from dataclasses import dataclass, replace

from . import library_catalog_pages, library_catalog_wire
from . import library_wire as wire
from .connected_library_projection import (
    deleted_originals_visible,
    item_visibility,
    project_board_page_permissions,
)
from .domain.library import LibraryError
from .domain.message import NoteMessage
from .library_metadata_pages import collection_head
from .library_pages import PAGE_SIZE, board_page_scope

# The base product has no wire discriminator. Additional scopes must be
# advertised by the admitted policy before the selector can request them.
NOTE_LIBRARY_VERSION = 1


def library_products(policy):
    yield "Flagship", {}
    if policy.get("note_library_version") == NOTE_LIBRARY_VERSION:
        yield "Note", {"product": "Note"}


MUTATIONS = {
    command: wire.MUTATIONS[command]
    for command in ("create", "overwrite", *wire.BOARD_DELTA_COMMANDS, "reorder_items")
}


def note_board_arguments(command, value):
    """Restrict commands to the Note catalog and decode its typed frame."""
    return wire._arguments(command, value, MUTATIONS, frame_reader=NoteMessage.from_json)


@dataclass(frozen=True, slots=True)
class BoardPageScope:
    product: str
    users_only: bool
    presentation: bool
    categories: bool
    category: str | None
    deleted: bool
    recent: bool

    @classmethod
    def from_request(cls, request):
        return cls(
            request.get("product", "Flagship"),
            request["users_only"],
            request.get("presentation", False),
            request["op"] == "categories",
            request.get("category_id"),
            request.get("trashed", False),
            request.get("recent", False),
        )

    @property
    def note(self):
        return self.product == "Note"

    def category_rail(self):
        return replace(self, categories=True, category=None, deleted=False, recent=False)

    def parse_cursor(self, value):
        scope = board_page_scope(
            self.product,
            self.users_only,
            categories=self.categories,
            category_id=self.category,
            trashed=self.deleted,
            recent=self.recent,
        )
        return wire.parse_page_cursor(value, scope)


def read_board_page(catalog, access, request):
    """Read Board rows, rails, and observation proof in the same transaction."""
    observation = request.get("observation")
    if observation:
        collection_head(catalog, observation["collection"], error="connected_unauthorized")
        if observation["policy_revision"] != access.revision:
            raise LibraryError("connected_unauthorized")
    scope = BoardPageScope.from_request(request)
    if scope.product != catalog.records.product_scope:
        raise LibraryError("invalid_product")
    result = _read_rows(catalog, access, request, scope)
    if observation:
        result["observation"] = dict(
            collection=observation["collection"], policy_revision=str(access.revision)
        )
    if request.get("include_categories"):
        result["category_page"] = _read_category_supplement(
            catalog, access, scope.category_rail(), bool(observation), result["generation"]
        )
    return result


def _read_category_supplement(catalog, access, scope, observed, generation):
    query = dict(limit=PAGE_SIZE, cursor=None)
    first = _read_rows(catalog, access, query, scope)
    if first["generation"] != generation:
        raise LibraryError("stale_generation")
    if observed and first["next_cursor"]:
        # Keep the common two-page rail in the same snapshot as its rows.
        query["cursor"] = scope.parse_cursor(first["next_cursor"])
        second = _read_rows(catalog, access, query, scope)
        if second["generation"] != generation:
            raise LibraryError("stale_generation")
        if not second["next_cursor"]:
            first["entries"].extend(second["entries"])
            first["next_cursor"] = None
    return first


def _read_rows(catalog, access, request, scope):
    """Use the catalog pager for both products while preserving wire scopes."""
    options = {
        "limit": request["limit"],
        "cursor": request["cursor"],
        "users_only": scope.users_only,
    }
    if not scope.categories:
        options |= {
            "category_id": scope.category,
            "trashed": scope.deleted,
            "include_details": request.get("include_details", False),
            "recent": scope.recent,
            "backwards": request.get("backwards", False),
        }
    # Presentation changes the wire shape only. Scope every complete read too.
    options["visibility"] = item_visibility(access)
    if scope.note and not scope.users_only and not catalog.note_color_field:
        raise LibraryError("unsupported_connected_library")
    options["show_deleted_originals"] = deleted_originals_visible(access)
    if scope.categories:
        page = library_catalog_pages.categories(catalog, include_counts=True, **options)
        result = wire.page(page)
    else:
        page = library_catalog_pages.items(catalog, **options)
        result = library_catalog_wire.page(
            page, include_original_flag=not (scope.note and scope.users_only)
        )
    if scope.presentation and not scope.categories:
        for entry, summary in zip(result["entries"], page.entries, strict=True):
            if summary.catalog_rank is not None:
                entry["catalog_rank"] = str(summary.catalog_rank)
    if scope.note:
        result |= {"product": "Note", "policy_revision": str(access.revision)}
    include_permissions = request.get("include_permissions", False)
    if not scope.categories and (not scope.note or include_permissions):
        project_board_page_permissions(
            catalog,
            access,
            result["entries"],
            deleted=scope.deleted,
            permissions=include_permissions,
            note=scope.note,
        )
    return result
