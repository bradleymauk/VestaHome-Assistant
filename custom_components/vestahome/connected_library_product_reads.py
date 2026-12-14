"""Typed Note payloads over the common connected Library operations."""

from dataclasses import replace

from . import library_catalog_pages, library_catalog_wire, library_pages
from . import library_wire as wire
from .connected_library_projection import item_visibility, project_board_page_permissions
from .domain.library import LibraryError
from .domain.message import NoteMessage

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
    if type(command) is str and command.startswith("rotation_"):
        from .rotation_commands import arguments as rotation_arguments

        return rotation_arguments(command, arguments, product="Note")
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


def read_page(catalog, access, request):
    op = request["op"]
    options = {
        key: value
        for key, value in request.items()
        if key not in {"op", "include_categories", "observation"}
    }
    include_permissions = options.pop("include_permissions", False)
    categories = op == "categories"
    visibility = item_visibility(access)
    if options.pop("include_originals", False):
        if not catalog.note_color_field:
            raise LibraryError("unsupported_connected_library")
        options.pop("product")
        if (cursor := options.get("cursor")) is not None:
            options["cursor"] = replace(cursor, scope=cursor.scope[:-1])
        if categories:
            page = library_catalog_pages.categories(
                catalog, include_counts=True, visibility=visibility, **options
            )
        else:
            page = library_catalog_pages.items(catalog, visibility=visibility, **options)
        cursors = {"next_cursor": _note_cursor(page.next_cursor)}
        if not categories:
            cursors["previous_cursor"] = _note_cursor(page.previous_cursor)
        result = (wire.page(page) if categories else library_catalog_wire.page(page)) | cursors
    else:
        page = library_pages.page(
            catalog.records,
            categories=categories,
            include_counts=categories,
            visibility=visibility,
            **options,
        )
        result = wire.page(page)
    result |= {"product": "Note", "policy_revision": str(access.revision)}
    if include_permissions:
        project_board_page_permissions(
            catalog, access, result["entries"], deleted=options["trashed"], note=True
        )
    return result


def _note_cursor(cursor):
    return wire.page_cursor(replace(cursor, scope=(*cursor.scope, "Note"))) if cursor else None
