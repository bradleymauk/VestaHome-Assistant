"""Resolve the fixed native virtual-target actor on the retained Library worker."""

from .connected_library_authority import ConnectedAuthority, ServerActor
from .connected_library_repository import is_connected_repository
from .connected_role_store import ConnectedRoleStore
from .domain.library import LibraryError
from .publication_author import ASSISTANT_ACTOR


def access(repository):
    """Capture existing authority and deny missing, corrupt or held policy."""
    if not is_connected_repository(repository):
        raise LibraryError("connected_unauthorized")
    authority = ConnectedAuthority(
        ConnectedRoleStore(repository.database._path.with_name(ConnectedRoleStore.filename))
    )
    return authority.capture(ServerActor(None, ASSISTANT_ACTOR, ASSISTANT_ACTOR, True))
