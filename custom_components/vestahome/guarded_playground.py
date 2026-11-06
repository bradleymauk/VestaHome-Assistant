"""Connected virtual commits retain actual caller authority and loop-side fences."""

from functools import partial

from .connected_library_authority import AccessContext
from .connected_library_repository import ConnectedLibraryRepository
from .domain.connected_access import Resource, evaluate
from .domain.library import LibraryError
from .gateway_commit_fence import CommitFence
from .library_installation import InstallationRepository
from .publication_scope import PUBLICATION_SCOPE, PublicationScope


async def publish(service, message, revision, admission, *, record=None, history_revision=None):
    """One Current/optional History transaction; a lost reply never retries it."""
    from . import library_playground
    from .attribution_requests import history as attributed_history
    from .history_installation import HistoryInstallation
    from .history_publication import publish_playground
    from .native_playground_storage import access as native_access

    scope = PUBLICATION_SCOPE.get()
    if (
        type(scope) is not PublicationScope
        or type(scope.access) is not AccessContext
        or not callable(admission)
    ):
        raise LibraryError("connected_unauthorized")
    publication = scope.access
    action = "Schedule" if scope.scheduled else "Publish"

    def loop_check():
        admission()
        if scope.preflight is not None:
            scope.preflight()

    def authorized():
        publication.check()
        if (
            evaluate(
                publication.principal, action, Resource("LibraryItem", publication.principal.group)
            )
            != "Allowed"
        ):
            raise LibraryError("connected_unauthorized")

    loop_check()
    fence = CommitFence(loop_check)
    service._gateway_fences.add(fence)

    def commit():
        authorized()
        fence.claim()
        authorized()

    def worker():
        repository = service._repository
        if type(repository) is InstallationRepository:
            repository = repository.repository
        if (
            type(repository) is not ConnectedLibraryRepository
            or publication.authority.store.path != repository.database._path.with_name("roles.json")
        ):
            raise LibraryError("connected_unauthorized")
        authorized()
        if record is None:
            return repository._transaction(
                lambda catalog: library_playground.publish(
                    catalog.records, message, revision, repository.now
                ),
                access=publication,
                write=True,
                before_commit=commit,
            )
        history = service._history_owner()
        if type(history) is HistoryInstallation:
            history = history.repository
        return attributed_history(
            partial(
                publish_playground,
                history,
                repository,
                record,
                revision,
                history_revision,
                access=native_access(repository),
                before_commit=commit,
            ),
            service.attribution_store,
            record,
        )

    try:
        return await service._call(worker)
    finally:
        fence.retire()
        service._gateway_fences.discard(fence)
