"""Connected virtual commits retain actual caller authority and loop-side fences."""

from .connected_library_authority import AccessContext
from .connected_library_repository import is_connected_repository
from .connected_role_rows import ROLE_DATABASE
from .domain.connected_access import Resource, evaluate
from .domain.library import LibraryError
from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence
from .library_installation import InstallationRepository
from .publication_scope import (
    PUBLICATION_SCOPE,
    ROTATION_DELIVERY,
    SCHEDULE_PUBLICATION_COMMIT,
    PublicationScope,
)


async def publish(
    service,
    message,
    revision,
    admission,
    *,
    record=None,
    history_revision=None,
    activity=(),
    replacement=None,
):
    """One Current/optional History transaction; a lost reply never retries it."""
    from .domain.history import HistoryError
    from .history_installation import HistoryInstallation
    from .history_publication import publish_current, publish_playground
    from .native_playground_authority import access as native_access

    scope = PUBLICATION_SCOPE.get()
    schedule = SCHEDULE_PUBLICATION_COMMIT.get()
    delivery = ROTATION_DELIVERY.get()
    rotation = delivery.settlement if delivery is not None else None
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
        try:
            fence.claim()
        except ApprovalError:
            raise LibraryError("connected_unauthorized") from None
        authorized()

    def worker():
        repository = service._repository
        if type(repository) is InstallationRepository:
            repository = repository.repository
        if not is_connected_repository(
            repository
        ) or publication.authority.store.path != repository.database._path.with_name(ROLE_DATABASE):
            raise LibraryError("connected_unauthorized")
        authorized()
        history = service._history_owner()
        if not isinstance(history, HistoryInstallation):
            raise HistoryError("history_not_configured")
        if schedule is not None and (schedule.store is not service._schedules or record is None):
            raise HistoryError("invalid_history_publication")
        if record is None:
            return publish_current(
                history, message, revision, repository.now, before_commit=commit, rotation=rotation
            )
        return publish_playground(
            history.repository,
            repository,
            record,
            revision,
            history_revision,
            access=native_access(repository),
            before_commit=commit,
            original=scope.original,
            attribution=service.attribution_store,
            schedule=schedule,
            activity=activity,
            replacement=replacement,
        )

    try:
        return await service._call(worker)
    finally:
        fence.retire()
        service._gateway_fences.discard(fence)
