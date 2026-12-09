"""One private Library owner per HA process, independent of board config entries."""

import asyncio
import logging
from collections.abc import Callable

from .const import DOMAIN
from .domain.history import HistoryError
from .domain.library import LibraryError
from .history_installation import HistoryInstallation
from .library_database import LibraryStorageError
from .library_installation import InstallationRepository
from .library_service import LibraryService
from .schedule_store import ScheduleStore
from .template_store import TemplateStore

DATA_KEY = "vestahome_library"
SHUTDOWN_SECONDS = 60
_LOGGER = logging.getLogger(__name__)


def _retained_executor_job(hass, call):
    """LibraryShutdown owns completion, including work still running at HA stop."""
    # Same loop/default executor as HA's helper, without its background-future
    # cancellation bucket. Cancelling a Future cannot stop its SQLite callable.
    return hass.loop.run_in_executor(None, call)


class LibraryHost:
    """Retain the service through failures, board removal and shutdown drain."""

    def __init__(
        self,
        repository,
        executor,
        *,
        history=None,
        templates=None,
        schedules=None,
        adoption_receipts=None,
        report_storage_admission: Callable[[str | None], None] | None = None,
    ):
        self._executor = executor
        self._report_storage_admission = report_storage_admission
        self.service = LibraryService(
            repository,
            executor,
            history=history,
            templates=templates,
            schedules=schedules,
            adoption_receipts=adoption_receipts,
        )
        self.scheduler = None
        # Normal setup remains disabled. Explicit admin enablement admits an
        # existing canonical store; disabled receipts remain owned for backup.
        self.adoption_receipts = adoption_receipts
        from .library_adoption_host import AdoptionControl

        self.adoption = AdoptionControl(self)
        self.profiles = None
        # Explicit existing-participant composition only; startup never invents
        # portable board assignments or initializes a missing settings store.
        self.shared_settings = None
        self.connected_library = None
        self.connected_required = False
        self.native_execution_unprovisioned = False
        self.connected_schedules = None
        self.connected_rotations = None
        self.board_provisioning = None
        from .shared_board_application import SharedBoardApplication

        self.board_configuration = SharedBoardApplication(self)
        self.error = None
        self.history_error = None
        self._stop_task = None
        self._started = False
        from .refresh_changes import RefreshChanges

        self.refresh_changes = RefreshChanges(self)
        self.service.refresh_changes = self.refresh_changes

    async def async_attach_connected_library(self, store, admission):
        """Attach an existing connected store and its policy; never create or upgrade either."""
        from functools import partial

        from .connected_library_host import ConnectedLibraryHost, attach
        from .domain.library import LibraryError
        from .gateway_commit_fence import CommitFence

        def check():
            admission()
            if self._stop_task is not None or self.connected_library is not None:
                raise LibraryError("connected_unauthorized")

        check()
        fence = CommitFence(check)
        registration = CommitFence(check)
        try:
            repository, authority = await self.service._call(
                partial(attach, self.service, store, fence.claim, registration.claim)
            )
        finally:
            fence.retire()
            registration.retire()
        check()
        self.connected_library = ConnectedLibraryHost(self, repository, authority)

    async def async_attach_existing_connected(self, admission):
        """Normal startup reopens existing role-bound content without creating policy."""
        from .connected_library_repository import is_connected_repository
        from .connected_role_store import ConnectedRoleStore

        def select():
            repository = self.service._repository
            if type(repository) is InstallationRepository:
                repository = repository.repository
            if not is_connected_repository(repository):
                return None
            return ConnectedRoleStore(repository.database._path.with_name("roles.json"))

        admission()
        store = await self.service._call(select)
        admission()
        self.connected_required = store is not None
        if store is not None:
            await self.async_attach_connected_library(store, admission)

            # Fresh installations use the same catalog and role formats as
            # paired ones. Execution is still native until it is provisioned.
            def unprovisioned():
                for name in ("shared-settings", "board-provisioning"):
                    try:
                        store.path.with_name(name).lstat()
                    except FileNotFoundError:
                        continue
                    return False
                return True

            try:
                absent = await self.connected_library._call(unprovisioned)
            except OSError:
                absent = False
            admission()
            self.native_execution_unprovisioned = absent

    async def ensure_connected_execution(self, admission):
        """Compose current participants on the existing timer, never a fixture-only path."""
        admission()
        if self.connected_schedules is not None:
            if self.connected_schedules.settings is not self.shared_settings:
                raise LibraryError("connected_policy_changed")
            return True
        if (
            self.connected_library is None
            or self.shared_settings is None
            or self.board_provisioning is None
            or self.scheduler is None
            or self.scheduler.closed
            or self.service._schedules is None
            or self._stop_task is not None
        ):
            return False
        if self.scheduler.running:
            # A legacy pass may be awaiting provider admission. Fence it, then
            # let its settlement finish; the timer's finally retries composition.
            self.scheduler.invalidate()
            return False
        await self.async_attach_connected_schedules(admission)
        return True

    async def async_attach_connected_schedules(self, admission):
        """Reuse the one executor; never transfer local definitions or initialize a ledger implicitly."""
        from .connected_schedule_host import ConnectedScheduleHost
        from .domain.scheduling import ScheduleError

        admission()
        if (
            self.connected_schedules is not None
            or self.connected_library is None
            or self.shared_settings is None
            or self.board_provisioning is None
            or self.scheduler is None
            or self.scheduler.closed
            or self.scheduler.running
            or self._stop_task is not None
        ):
            raise ScheduleError("schedules_unavailable")
        self.connected_schedules = ConnectedScheduleHost(self)
        self.service.connected_schedules = self.connected_schedules
        from .connected_rotation_host import ConnectedRotationHost

        self.connected_rotations = ConnectedRotationHost(
            self.connected_library, self.scheduler.resolve
        )
        self.scheduler.start_rotation = self.connected_rotations.start_scheduled
        self.scheduler.rotation_tick = self.connected_rotations.tick

    async def async_attach_board_provisioning(self, store, available_native, admission):
        """Explicit trusted composition of an existing private participant; never initialize or infer bindings."""
        from .board_provisioning_host import BoardProvisioningHost
        from .domain.shared_settings import SharedSettingsError
        from .gateway_board_provisioning import BoardProvisioningGateway

        settings = self.shared_settings
        if (
            self._stop_task is not None
            or self.board_provisioning is not None
            or settings is None
            or settings.host.store.context != store.context
        ):
            raise SharedSettingsError("board_provisioning_unavailable")
        host = BoardProvisioningHost(store, self._executor)
        try:
            await host.load_bindings(frozenset(available_native), admission)
            admission()
            if (
                self._stop_task is not None
                or self.shared_settings is not settings
                or self.board_provisioning is not None
            ):
                raise SharedSettingsError("board_provisioning_unavailable")
            settings.bindings = host.current_bindings
            self.board_provisioning = BoardProvisioningGateway(host)
        except BaseException:
            await host.stop()
            raise

    async def async_apply_shared_board(self, hass, target, admission):
        """Explicit trusted entry; caller supplies fresh principal/per-board admission."""
        return await self.board_configuration.apply(hass, target, admission)

    async def async_start(self):
        """A Library admission failure must not disable unrelated board features."""
        from .setup_diagnostics import library_setup_stage as setup_stage

        if self._started:
            self.adoption.disable()
        self._started = True
        try:
            setup_stage("library_start")
            await self.service.async_start()
        except LibraryStorageError as error:
            self.error = error.code
            if self._report_storage_admission is not None:
                self._report_storage_admission(error.code)
            return
        else:
            self.error = None
            if self._report_storage_admission is not None:
                self._report_storage_admission(None)
        if self.service.history_configured:
            try:
                setup_stage("library_history")
                await self.service.async_start_history()
            except (HistoryError, LibraryStorageError) as error:
                self.history_error = error.code
            else:
                self.history_error = None

    async def async_stop(self, _event):
        """Stop admission and wait within HA's pinned integration-stop budget."""
        if self._stop_task is None:
            from .library_shutdown import LibraryShutdown

            LibraryShutdown(self, SHUTDOWN_SECONDS).begin()
        try:
            async with asyncio.timeout(SHUTDOWN_SECONDS):
                await asyncio.shield(self._stop_task)
        except TimeoutError:
            self._shutdown_incomplete()

    def _shutdown_incomplete(self):
        self.error = "library_shutdown_incomplete"
        # Do not remove the owner, cancel SQL or log paths/exception inputs.
        _LOGGER.error("Library shutdown is incomplete; pending ownership retained.")


async def async_setup_library(hass):
    """Initialize one domain owner; no board I/O, credentials or automatic repair."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    from .attribution_store import AttributionStore
    from .library_repairs import report_role_admission, report_storage_admission
    from .setup_diagnostics import library_setup_stage as setup_stage

    if DATA_KEY in hass.data:
        return hass.data[DATA_KEY]
    repository = InstallationRepository(
        hass.config.path(DOMAIN, "library.sqlite3"), connected_fresh=True, upgrade_on_start=True
    )
    attribution = AttributionStore(hass.config.path(DOMAIN, "action-attribution.sqlite3"))
    owner = LibraryHost(
        repository,
        lambda call: _retained_executor_job(hass, call),
        history=HistoryInstallation(
            hass.config.path(DOMAIN, "history.sqlite3"), attribution=attribution
        ),
        templates=TemplateStore(hass.config.path(DOMAIN, "templates.sqlite3")),
        schedules=ScheduleStore(hass.config.path(DOMAIN, "schedules.sqlite3")),
        report_storage_admission=lambda error: report_storage_admission(hass, error),
    )
    hass.data[DATA_KEY] = owner
    from .user_profiles import UserProfiles

    owner.profiles = UserProfiles(hass.config.path(DOMAIN, "user-profiles.json"))
    owner.service.legacy_profiles = owner.profiles
    owner.service.attribution_store = attribution
    from .native_removals import FILENAME, NativeRemovals

    owner.native_removals = NativeRemovals(hass.config.path(DOMAIN, FILENAME))
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, owner.async_stop)
    await owner.async_start()
    if owner.error is None:
        from .domain.library import LibraryError

        def current():
            if hass.data.get(DATA_KEY) is not owner or hass.is_stopping is not False:
                raise LibraryError("connected_unauthorized")

        try:
            setup_stage("library_attach")
            await owner.async_attach_existing_connected(current)
        except (LibraryError, LibraryStorageError) as error:
            owner.error = "connected_unauthorized"
            _LOGGER.error("Connected Library access is unavailable; existing data is unchanged.")
            report_role_admission(hass, error.code)
        else:
            report_role_admission(hass, None)
    if owner.error is None:
        try:
            setup_stage("library_removals")
            await owner.service._call(
                lambda: owner.native_removals.recover(
                    owner.service.attribution_store, owner.service._schedules
                )
            )
        except Exception:
            # Original receipts remain for retry; never print private metadata.
            owner.profile_error = "profile_unavailable"
            _LOGGER.error("Native removal metadata recovery is incomplete.")
    return owner
