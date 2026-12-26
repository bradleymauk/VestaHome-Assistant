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
from .library_pages import PAGE_SIZE

MUTATIONS = {
    command: wire.MUTATIONS[command]
    for command in (
        "create",
        "overwrite",
        "rename",
        "move",
        "edit",
        "delete",
        "restore",
        "delete_selected",
        "restore_selected",
        "purge_selected",
        "reorder_items",
    )
}


def mutation_arguments(command, arguments):
    if command == "overwrite" and type(arguments) is dict and "transfer_ownership" in arguments:
        from .connected_library_wire import overwrite_arguments

        return overwrite_arguments(arguments, mutation_arguments)
    if command in {"copy", "set_tags", "set_privacy"}:
        from .connected_library_wire import arguments as shared_arguments

        return shared_arguments(command, arguments)
    private = None
    if command == "create" and type(arguments) is dict and "private" in arguments:
        private = arguments["private"]
        if type(private) is not bool:
            raise LibraryError("invalid_operation")
        arguments = {key: part for key, part in arguments.items() if key != "private"}
    arguments = wire._arguments(command, arguments, MUTATIONS, frame_reader=NoteMessage.from_json)
    if private is not None:
        arguments["private"] = private
    return arguments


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
        product = request.get("product", "Flagship")
        return cls(
            product,
            not request.get("include_originals", False)
            if product == "Note"
            else request.get("users_only", False),
            request.get("presentation", False),
            request["op"] == "categories",
            request.get("category_id"),
            request.get("trashed", False),
            request.get("recent", False),
        )

    @property
    def note(self):
        return self.product == "Note"

    @property
    def indexed_product(self):
        # The combined Color Field projection uses the catalog cursor. User-only
        # Note can use the product-indexed cursor directly.
        return self.product if self.note and self.users_only else None

    def category_rail(self):
        return replace(self, categories=True, category=None, deleted=False, recent=False)

    def parse_cursor(self, value):
        options = dict(users_only=self.users_only, product=self.indexed_product)
        scope = (
            library_catalog_pages.category_cursor_scope(**options)
            if self.categories
            else library_catalog_pages.item_cursor_scope(
                self.category, self.deleted, recent=self.recent, **options
            )
        )
        if self.note and not self.users_only:
            scope = (*scope, self.product)
        cursor = wire._cursor(value, (scope[0],), product=self.product if self.note else None)
        if cursor is not None and cursor.scope != scope:
            raise LibraryError("invalid_page_cursor")
        return cursor


def read_board_page(catalog, access, request):
    """Read Board rows, rails, and observation proof in the same transaction."""
    observation = request.get("observation")
    if observation:
        collection_head(catalog, observation["collection"], error="connected_unauthorized")
        if observation["policy_revision"] != access.revision:
            raise LibraryError("connected_unauthorized")
    scope = BoardPageScope.from_request(request)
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
    if (observed or scope.note) and first["next_cursor"]:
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
        "product": scope.indexed_product,
    }
    if not scope.categories:
        options |= {
            "category_id": scope.category,
            "trashed": scope.deleted,
            "include_details": request.get("include_details", scope.deleted and not scope.note),
            "recent": scope.recent,
            "backwards": request.get("backwards", False),
        }
    # Presentation changes the wire shape only. Scope every complete read too.
    options["visibility"] = item_visibility(access)
    note_catalog = scope.note and not scope.users_only
    if note_catalog:
        if not catalog.note_color_field:
            raise LibraryError("unsupported_connected_library")
        if (cursor := options["cursor"]) is not None:
            options["cursor"] = replace(cursor, scope=cursor.scope[:-1])
    options["show_deleted_originals"] = deleted_originals_visible(access)
    if scope.categories:
        page = library_catalog_pages.categories(catalog, include_counts=True, **options)
        result = wire.page(page)
    else:
        page = library_catalog_pages.items(catalog, **options)
        result = library_catalog_wire.page(
            page, include_original_flag=scope.indexed_product is None
        )
    if note_catalog:
        result["next_cursor"] = _note_cursor(page.next_cursor)
        if not scope.categories:
            result["previous_cursor"] = _note_cursor(page.previous_cursor)
    if scope.presentation and not scope.categories and scope.indexed_product is None:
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


def _note_cursor(cursor):
    return wire.page_cursor(replace(cursor, scope=(*cursor.scope, "Note"))) if cursor else None
