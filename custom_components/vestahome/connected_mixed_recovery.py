"""Atomic Board and Template recovery using the connected Library receipt."""

import json
import stat
from contextlib import nullcontext

from . import library_receipts
from .connected_library_commands import ConnectedCommands
from .connected_library_repository import fingerprint
from .domain.library import LibraryError
from .domain.library_mutations import MAX_RECOVERY_SELECTION
from .library_wire import arguments as board_arguments
from .library_wire import committed, counter, fields, parse, token
from .template_store import mutation_fingerprint

OPERATIONS = frozenset({"mixed_prepare", "mixed_execute", "mixed_reconcile"})


def dispatch(repository, templates, authority, actor, request, before_commit):
    """Bind both selections to a current product, actor, and reviewed generation."""
    op = request["op"]
    fields(request, {"op", "arguments"} | ({"token"} if op != "mixed_prepare" else set()))
    value = fields(
        request["arguments"],
        {
            "command",
            "board_ids",
            "generation",
            "store_id",
            "template_generation",
            "template_ids",
            "confirm",
            "product",
        },
    )
    command, product = value["command"], value["product"]
    if command not in ("restore", "purge") or product not in ("Flagship", "Note"):
        raise LibraryError("invalid_mixed_recovery")
    confirm = value["confirm"]
    if type(confirm) is not bool or confirm != (command == "purge"):
        raise LibraryError("mixed_recovery_confirmation_required")
    generation = counter(value["generation"])
    template_generation = counter(value["template_generation"])
    action = command + "_selected"
    board_ids = value["board_ids"]
    template_ids = value["template_ids"]
    template_digest = mutation_fingerprint(
        command, value["store_id"], template_generation, template_ids
    )
    if (
        type(board_ids) is not list
        or not 1 <= len(board_ids) <= MAX_RECOVERY_SELECTION - len(template_ids)
        or generation >= 2**63 - 1
    ):
        raise LibraryError("invalid_mixed_recovery")
    arguments = board_arguments(
        action, {"identities": board_ids, "generation": value["generation"]}
    )
    identities = arguments["identities"]
    if len(set(identities)) != len(identities):
        raise LibraryError("invalid_mixed_recovery")
    digest = fingerprint(
        actor,
        "mixed_" + action,
        {
            "boards": arguments,
            "templates": template_digest,
            "confirmed": confirm,
            "product": product,
        },
    )
    reserved = token(request["token"]) if op != "mixed_prepare" else None
    access = authority.capture(actor)
    if not access.principal.controller:
        raise LibraryError("connected_unauthorized")

    def attach(connection):
        if templates is None:
            raise LibraryError("mixed_recovery_not_ready")
        path, library = templates.path, repository.database._path
        if (
            path.parent != library.parent
            or library.parent.is_symlink()
            or not stat.S_ISREG(library.lstat().st_mode)
            or not path.is_file()
            or not stat.S_ISREG(path.lstat().st_mode)
            or path.samefile(library)
        ):
            raise LibraryError("mixed_recovery_not_ready")
        connection.execute("ATTACH DATABASE ? AS recovery_templates", (path.as_uri() + "?mode=rw",))
        for schema in ("main", "recovery_templates"):
            if connection.execute(f"PRAGMA {schema}.journal_mode").fetchone() != ("delete",):
                raise LibraryError("unsafe_mixed_recovery_journal")
            connection.execute(f"PRAGMA {schema}.synchronous=EXTRA")
            if connection.execute(f"PRAGMA {schema}.synchronous").fetchone() != (3,):
                raise LibraryError("unsafe_mixed_recovery_journal")

    def original(catalog):
        stored, payload, row = repository._original(catalog, access, reserved)
        if stored != digest or row[2] != generation:
            raise LibraryError("operation_mismatch")
        return (library_receipts.decode_result(payload) if payload is not None else None), row

    def apply(catalog):
        if op == "mixed_execute":
            result, row = original(catalog)
            if result is not None:
                return result
            if row[1] != access.revision:
                raise LibraryError("connected_policy_changed")
        repository._generation(catalog, generation)
        commands = ConnectedCommands(catalog, access, new_id=repository.new_id, now=repository.now)
        warning = commands.admit(action, arguments)
        if warning and not confirm:
            raise LibraryError("connected_confirmation_required")
        if templates is None:
            raise LibraryError("mixed_recovery_not_ready")
        store_id, template_current, states = templates._validate(
            catalog.connection, schema="recovery_templates"
        )
        if store_id != value["store_id"]:
            raise LibraryError("template_store_changed")
        if template_current != template_generation:
            raise LibraryError("stale_templates")
        if op == "mixed_prepare":
            reservation = repository._reserve_connected(
                catalog, access, digest, generation, warning
            )
            return {
                "collection_id": reservation.collection_id,
                "sequence": str(reservation.sequence),
                "nonce": reservation.nonce,
            }
        if warning != bool(row[3]):
            raise LibraryError("connected_policy_changed")
        affected = commands.execute(action, arguments)
        templates._apply(
            catalog.connection,
            command,
            template_generation,
            template_ids,
            template_current,
            states,
            schema="recovery_templates",
        )
        payload = json.dumps(
            [generation + 1, [], affected + len(template_ids)], separators=(",", ":")
        )
        catalog.connection.execute(
            "UPDATE receipts SET result=? WHERE sequence=?", (payload, reserved.sequence)
        )
        return library_receipts.decode_result(payload)

    with repository.note_scope() if product == "Note" else nullcontext():
        if reserved is not None:
            result, _ = repository._transaction(original, access=access)
            if result is not None or op == "mixed_reconcile":
                return json.dumps(committed(result), separators=(",", ":"))
        result = repository._run_authorized_transaction(
            apply, access, write=True, before_commit=before_commit, attach=attach
        )
    return json.dumps(result if op == "mixed_prepare" else committed(result), separators=(",", ":"))


async def templates_request(hass, connection, owner, lease, payload, *, bind=None):
    """Route mixed actions through the same reviewer and commit fence as Library."""
    from .connected_library_browser import with_actor
    from .gateway_commit_fence import CommitFence

    request = parse(payload) if 1 <= len(payload) <= 8192 else None
    if (
        type(request) is not dict
        or type(request.get("op")) is not str
        or request["op"] not in OPERATIONS
    ):
        return await owner.service.async_templates_request(payload)

    async def run(connected, actor, current):
        fence = CommitFence(current)
        remove = owner.service.watch_gateway_commit(fence)
        try:
            return await connected._call(
                lambda: dispatch(
                    connected.repository,
                    owner.service._templates,
                    connected.authority,
                    actor,
                    request,
                    fence.claim,
                ),
                read=request["op"] == "mixed_reconcile",
                ready=current,
            )
        finally:
            fence.retire()
            remove()

    return await with_actor(hass, connection, owner, lease, run, bind=bind)
