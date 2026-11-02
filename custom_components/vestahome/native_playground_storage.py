"""Trusted native virtual Current operations on the retained Library worker.

Only the HA-owned virtual target uses this fixed service identity. It is not a
browser/computer content grant or an alternate Library command dispatcher.
"""

from . import library_playground
from .connected_library_authority import ConnectedAuthority, ServerActor
from .connected_library_repository import ConnectedLibraryRepository
from .connected_role_store import ConnectedRoleStore
from .domain.library import LibraryError
from .publication_author import ASSISTANT_ACTOR


def access(repository):
    """Capture existing authority; missing/corrupt/restore-pending policy denies."""
    if type(repository) is not ConnectedLibraryRepository:
        raise LibraryError("connected_unauthorized")
    authority = ConnectedAuthority(
        ConnectedRoleStore(repository.database._path.with_name("roles.json"))
    )
    return authority.capture(ServerActor(None, ASSISTANT_ACTOR, ASSISTANT_ACTOR, True))


def read(repository):
    current = access(repository)
    return repository._transaction(
        lambda catalog: library_playground.read(catalog.records), access=current
    )


def publish(repository, message, revision):
    current = access(repository)
    return repository._transaction(
        lambda catalog: library_playground.publish(
            catalog.records, message, revision, repository.now
        ),
        access=current,
        write=True,
        before_commit=current.check,
    )
