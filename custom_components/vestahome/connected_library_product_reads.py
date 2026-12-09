"""Typed Note payloads over the common connected Library operations."""

from . import library_pages
from . import library_wire as wire
from .connected_library_projection import board_lifecycle_permissions, item_visibility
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
    page = library_pages.page(
        catalog.records,
        categories=categories,
        include_counts=categories,
        visibility=item_visibility(access),
        **options,
    )
    result = wire.page(page) | {"product": "Note", "policy_revision": str(access.revision)}
    if include_permissions:
        for entry in result["entries"]:
            identity = entry["id"]
            owner, _, private, _ = catalog.records.ownership(identity)
            linked = catalog.linked(identity)
            entry.update(
                is_original=False,
                private=bool(private),
                **board_lifecycle_permissions(
                    access,
                    identity,
                    deleted=options["trashed"],
                    ownership={"owner_group": owner, "private": bool(private)},
                    linked=linked.original_id if linked else None,
                    edit=True,
                ),
            )
    return result
