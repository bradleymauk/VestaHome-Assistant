"""Explicit HA composition of existing gateway stores; no first-use or activation."""

import asyncio
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .const import DOMAIN
from .gateway_approvals import ApprovalError, protected_root
from .gateway_commit_store import CommitCheckpointStore
from .gateway_guarded_ledger import GuardedLedgerHost
from .gateway_identity import ExpectedCheckpoint
from .gateway_identity_owner import CoordinatorOwner
from .gateway_identity_store import IdentityStore
from .gateway_ledger_store import LedgerStore
from .gateway_management import GatewayManagement
from .gateway_management_host import STATE_KEY
from .gateway_sessions import GatewaySessions
from .gateway_unpair_store import UnpairReviewStore

RUNTIME_KEY = "vestahome_gateway_runtime"
STOP_SECONDS = 60


@dataclass(frozen=True, slots=True, repr=False)
class GatewayConfiguration:
    origin: str
    checkpoint_directory: Path
    managed: bool = False

    @classmethod
    def read(cls, domain, configuration_directory):
        if domain is None:
            return None
        if not isinstance(domain, Mapping):
            raise ApprovalError()
        value = domain.get("gateway")
        if value is None:
            return None
        if not isinstance(value, Mapping) or type(value.get("enabled")) is not bool:
            raise ApprovalError()
        if value["enabled"] is False:
            if set(value) != {"enabled"}:
                raise ApprovalError()
            return None
        if set(value) == {"enabled", "managed", "origin"} and value["managed"] is True:
            return cls(
                protected_root(value["origin"]),
                Path(configuration_directory) / DOMAIN / "gateway-checkpoint",
                True,
            )
        if set(value) != {"enabled", "origin", "checkpoint_directory"}:
            raise ApprovalError()
        origin = protected_root(value["origin"])
        path = value["checkpoint_directory"]
        if (
            type(path) is not str
            or not 1 <= len(path) <= 1800
            or "\0" in path
            or not os.path.isabs(path)
        ):
            raise ApprovalError()
        target = os.path.normcase(os.path.abspath(path))
        root = os.path.normcase(os.path.abspath(configuration_directory))
        try:
            common = os.path.commonpath((target, root))
        except ValueError:
            common = None
        if common in (root, target):
            raise ApprovalError()
        return cls(origin, Path(target))


def _existing(directory, configuration):
    """Only the retained executor opens files; never infer first use from absence."""
    from .gateway_provisioning_store import require_complete

    require_complete(directory, configuration)
    identities = IdentityStore(directory / "identity", configuration.origin)
    identity = identities.load()
    if identity is None:
        raise ApprovalError()
    ledger = LedgerStore(
        directory / "ledger", identity.origin, identity.coordinator, identity.history
    )
    if not ledger._exists():
        raise ApprovalError()
    state = ledger.load()
    checkpoints = CommitCheckpointStore(
        configuration.checkpoint_directory,
        identity.origin,
        identity.coordinator,
        first_use=False,
    )
    checkpoints.require_separate_paths(identities.directory, ledger.directory)
    record = checkpoints.load()
    observed = ExpectedCheckpoint.capture(identity, state)
    if observed not in (record.checkpoint, record.pending):
        raise ApprovalError()
    return identities, ledger, checkpoints


class _Provider:
    def __init__(self, stores, execute):
        self.stores, self.execute = stores, execute
        self.owner = object()
        self.host = self.coordinator = self.sessions = self.manager = None

    async def open(self):
        identities, ledger, checkpoints = self.stores
        self.coordinator = CoordinatorOwner(
            identities, ledger.directory, self.execute, self.owner, lambda: self.host.expected()
        )
        try:
            self.host = GuardedLedgerHost(
                checkpoints,
                ledger,
                self.coordinator,
                self.execute,
                self.owner,
                lambda: self.sessions.retire(),
            )
            self.sessions = GatewaySessions(self.host)
            self.manager = GatewayManagement(self.sessions)
            await self.host.read()
        except BaseException:
            await self.close()
            raise

    def retire(self):
        if self.manager is not None and not self.manager.closed:
            self.manager.close()
        elif self.coordinator is not None and not self.coordinator.closed:
            self.coordinator.suspend()

    async def close(self):
        self.retire()
        try:
            if self.manager is not None and self.manager.unpair_store is not None:
                await self.manager.unpair_store.drain()
            if self.host is not None:
                await self.host.async_stop()
        finally:
            if self.coordinator is not None:
                await self.coordinator.async_stop()
        if (self.host is not None and self.host.busy) or (
            self.coordinator is not None and self.coordinator.busy
        ):
            raise ApprovalError()


class GatewayRuntime:
    """Retain actual opening/drain work across public cancellation and reload."""

    def __init__(self, hass):
        self.hass = hass
        self.status = "disabled"
        self._revision = 0
        self._task = self._stop = None
        self._provider = None
        self._closed = False
        self.configuration = None
        from .gateway_provisioning import ProvisioningOwner

        self.provisioning = ProvisioningOwner(self)

    def _notify_unpair_review(self, pending):
        from homeassistant.components import persistent_notification

        notification_id = "vestahome_unpair_review"
        if pending:
            persistent_notification.async_create(
                self.hass,
                "A computer requested unpairing. A Home Assistant administrator can "
                "review it in [VestaHome](/vestahome) → Settings → VestaHome.",
                "VestaHome unpair request",
                notification_id,
            )
        else:
            persistent_notification.async_dismiss(self.hass, notification_id)

    def retire(self):
        self._revision += 1
        self.provisioning.retire()
        if self._provider is not None:
            manager = self._provider.manager
            if manager is not None and self.hass.data.get(STATE_KEY) is manager:
                self.hass.data.pop(STATE_KEY)
            self._provider.retire()

    def _current(self, revision):
        return (
            not self._closed
            and revision == self._revision
            and self.hass.data.get(RUNTIME_KEY) is self
            and self.hass.is_stopping is False
            and (
                self.hass.data.get(STATE_KEY) is None
                or self._provider is not None
                and self.hass.data.get(STATE_KEY) is self._provider.manager
            )
        )

    async def configure(self, domain):
        if self._closed:
            return False
        self.retire()
        self.status = "unavailable"
        if self._task is not None:
            return False
        valid = True
        try:
            configuration = GatewayConfiguration.read(domain, self.hass.config.path())
        except Exception:
            configuration, valid = None, False
        self.configuration = configuration
        revision = self._revision
        task = self._task = asyncio.create_task(
            self._configure(configuration, revision, valid), name="vestahome-gateway-configure"
        )
        task.add_done_callback(self._finished)
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            self.retire()
            raise

    def _finished(self, task):
        if not task.cancelled():
            task.result()  # The child returns only a fixed boolean, never private errors.
        if self._task is task:
            self._task = None

    async def _configure(self, configuration, revision, valid):
        try:
            await self.provisioning.drain()
            if self._provider is not None:
                await self._provider.close()
                self._provider = None
            if not self._current(revision) or not valid:
                return False
            if configuration is None:
                self.status = "disabled"
                return True
            directory = Path(self.hass.config.path(DOMAIN, "gateway"))
            if configuration.managed:
                from .gateway_managed import prepare

                await prepare(self, configuration, revision)
            stores = await self.hass.async_add_executor_job(
                lambda: _existing(directory, configuration)
            )
            if not self._current(revision):
                return False
            self._provider = _Provider(stores, self.hass.async_add_executor_job)
            await self._provider.open()
            from .computer_host import KEY

            self._provider.manager.computers = self.hass.data.get(KEY)
            computers = self._provider.manager.computers
            if computers is not None:
                ledger = await self.hass.async_add_executor_job(self._provider.host.ledger.load)
                computers.tokens = frozenset(row.token for row in ledger.approvals.rows)
            record, _ = self._provider.host.capture_record()
            if configuration.managed and record.pending is None and record.enrollment is None:
                from .gateway_managed import activate

                await activate(self, revision)
            if not self._current(revision):
                await self._provider.close()
                return False
            provider = self._provider
            if configuration.managed:

                async def activate_settled():
                    if not self._current(revision) or self._provider is not provider:
                        raise ApprovalError()
                    await provider.coordinator.activate()
                    if not self._current(revision) or self._provider is not provider:
                        raise ApprovalError()

                provider.manager.activate_after_commit = activate_settled
            provider.manager.notify_unpair = self._notify_unpair_review
            if computers is not None:
                provider.manager.unpair_store = UnpairReviewStore(
                    directory / "unpair-review.json", self.hass.async_add_executor_job
                )
                await provider.manager.restore_pending_unpair(
                    self.hass,
                    lambda owner: (
                        owner is provider.owner
                        and self._current(revision)
                        and self._provider is provider
                    ),
                )
            if not self._current(revision):
                await provider.close()
                return False
            self.hass.data[STATE_KEY] = provider.manager
            self.status = "configured"
            return True
        except Exception:
            if self._provider is not None:
                try:
                    await self._provider.close()
                except Exception:
                    pass  # Ownership remains retained; no replacement is published.
            return False

    async def async_stop(self, _event=None):
        self._closed = True
        self.retire()
        self.status = "closing"
        if self._stop is None:
            self._stop = asyncio.create_task(self._drain(), name="vestahome-gateway-stop")
        try:
            async with asyncio.timeout(STOP_SECONDS):
                await asyncio.shield(self._stop)
        except TimeoutError:
            return  # The same owner/task keeps pending I/O and path reservations.

    async def _drain(self):
        try:
            if self._task is not None:
                await asyncio.shield(self._task)
            await self.provisioning.drain()
            if self._provider is not None:
                await self._provider.close()
            self.status = "closed"
        except Exception:
            self.status = "unavailable"


async def async_setup_gateway(hass, domain):
    """Use only trusted local configuration; default setup opens no gateway files."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    runtime = hass.data.get(RUNTIME_KEY)
    if runtime is None:
        runtime = hass.data[RUNTIME_KEY] = GatewayRuntime(hass)
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, runtime.async_stop)
    if type(runtime) is not GatewayRuntime:
        return False
    if isinstance(domain, Mapping) and "gateway" not in domain:
        from .gateway_managed import configuration

        try:
            domain = configuration(hass) or domain
        except ApprovalError:
            runtime.status = "unavailable"
            return False
    return await runtime.configure(domain)
