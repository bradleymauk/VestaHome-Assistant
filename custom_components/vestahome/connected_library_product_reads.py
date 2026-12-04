"""Version-three Note requests over the existing Library owners."""

from dataclasses import replace

from . import library_pages
from . import library_wire as wire
from .connected_library_commands import ConnectedCommands
from .connected_library_projection import item_visibility
from .domain.library import LibraryError, _identity
from .domain.message import NoteMessage

SCOPES = ("items", "items-recent", "categories")
MUTATIONS = {
    command: wire.MUTATIONS[command]
    for command in (
        "create",
        "rename",
        "move",
        "delete",
        "restore",
        "delete_selected",
        "restore_selected",
        "purge_selected",
    )
}


def parse(value):
    op = value.get("op")
    required = {"version", "op", "product"}
    if value.get("product") != "Note":
        raise LibraryError("invalid_product")
    if op == "reconcile":
        wire.fields(value, required | {"token"})
        return dict(op=op, product="Note", token=wire.token(value["token"]))
    if op in ("prepare", "execute"):
        return _mutation(value, required)
    if op == "get":
        wire.fields(value, required | {"identity"})
        return dict(op=op, product="Note", identity=_identity(value["identity"]))
    if op not in ("items", "categories"):
        raise LibraryError("invalid_operation")
    optional = {"limit", "cursor"}
    if op == "items":
        optional |= {"category_id", "trashed", "recent", "backwards", "include_details"}
    wire.fields(value, required, optional)
    limit = value.get("limit", 32)
    if type(limit) is not int or not 1 <= limit <= library_pages.PAGE_SIZE:
        raise LibraryError("invalid_page")
    result = dict(op=op, product="Note", limit=limit, cursor=_cursor(value.get("cursor")))
    if op == "items":
        category = value.get("category_id")
        result["category_id"] = None if category is None else _identity(category)
        for key in ("trashed", "recent", "backwards", "include_details"):
            part = value.get(key, False)
            if type(part) is not bool:
                raise LibraryError("invalid_page")
            result[key] = part
    return result


def _mutation(value, required):
    op = value["op"]
    required |= {"command", "arguments", "generation", "collection"}
    if op == "execute":
        required |= {"token", "confirmed"}
    optional = {"rejections", "policy_revision"} if op == "prepare" else {"rejections"}
    wire.fields(value, required, optional)
    rejections = value.get("rejections", 0)
    if "rejections" in value and (type(rejections) is not int or rejections not in (1, 2)):
        raise LibraryError("invalid_operation")
    command, arguments = value["command"], value["arguments"]
    private = None
    if command == "create" and type(arguments) is dict and "private" in arguments:
        private = arguments["private"]
        if type(private) is not bool:
            raise LibraryError("invalid_operation")
        arguments = {key: part for key, part in arguments.items() if key != "private"}
    arguments = wire._arguments(command, arguments, MUTATIONS, frame_reader=NoteMessage.from_json)
    if private is not None:
        arguments["private"] = private
    result = dict(
        op=op,
        product="Note",
        rejections=rejections,
        command=command,
        arguments=arguments,
        generation=wire.counter(value["generation"]),
        collection=_identity(value["collection"]),
    )
    if "policy_revision" in value:
        result["policy_revision"] = wire.counter(value["policy_revision"])
    if op == "execute":
        if type(value["confirmed"]) is not bool:
            raise LibraryError("invalid_operation")
        result.update(token=wire.token(value["token"]), confirmed=value["confirmed"])
    return result


def _cursor(value):
    if value is None:
        return None
    wire.fields(value, {"collection_id", "generation", "scope", "position", "identity"})
    scope = value["scope"]
    if type(scope) is not list or len(scope) != 4 or scope[-1] != "Note":
        raise LibraryError("invalid_page_cursor")
    legacy = wire._cursor(value | {"scope": scope[:3]}, SCOPES)
    return replace(legacy, scope=tuple(scope))


def query(repository, catalog, access, request):
    op = request["op"]
    if op == "get":
        identity = request["identity"]
        if identity in catalog._ranks or catalog.records.item(identity).device_type != "Note":
            raise LibraryError("item_missing")
        resource = ConnectedCommands(
            catalog, access, new_id=repository.new_id, now=repository.now
        ).item(identity, "View")
        return repository._board_detail(catalog, access, identity, resource)
    options = {key: value for key, value in request.items() if key != "op"}
    categories = op == "categories"
    page = library_pages.page(
        catalog.records,
        categories=categories,
        include_counts=categories,
        visibility=item_visibility(access),
        **options,
    )
    return wire.page(page) | {"product": "Note", "policy_revision": str(access.revision)}
