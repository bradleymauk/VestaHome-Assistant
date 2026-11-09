"""Canonical source admission on the retained worker before schedule-ledger commit."""

from .connected_library_commands import ConnectedCommands
from .domain.library import LibraryError
from .domain.publication_content import decode, encode
from .domain.rotation_sources import is_blank_source
from .owned_merge_rotations import remap
from .rotation_commands import RotationCommands


def capture(host, access, request):
    repository = host.repository

    def read(catalog):
        from .owned_merge import _bind
        from .owned_merge_schema import present

        # The Library's binding is independent of the schedule ledger's binding.
        # Check it before reading another source store's canonical associations.
        if present(catalog.connection):
            _bind(catalog.connection, access, request["source"], create=False)
        elif any(
            not is_blank_source(row.board_id) and str(row.board_id) not in catalog._ranks
            for row in decode(request["entry"]["message"]).entries
        ):
            raise LibraryError("merge_schedule_source")
        rotation = remap(catalog, request, decode(request["entry"]["message"]))
        commands = ConnectedCommands(catalog, access, new_id=repository.new_id, now=repository.now)
        RotationCommands(commands).source_privacy(rotation, access.principal.group)
        from .connected_board_savers import capture_rotation

        return (
            encode(rotation),
            catalog.records.generation,
            capture_rotation(catalog, access, rotation),
        )

    try:
        return repository._transaction(read, access=access)
    except LibraryError as error:
        if error.code in {
            "merge_rotation_source",
            "unavailable_rotation_source",
            "item_missing",
            "item_gone",
            "connected_unauthorized",
        }:
            raise LibraryError("merge_schedule_source") from None
        raise
