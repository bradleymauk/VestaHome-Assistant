"""Normal HA-owned setup; existing or partial originals are never reset."""

from pathlib import Path
from uuid import uuid4

from .computer_host import KEY
from .gateway_approvals import ApprovalError, protected_root
from .gateway_commit_fence import CommitFence
from .gateway_provisioning_store import ProvisionTarget, inspect, library_collection, provision
from .library_adoption_receipts import FILENAME, AdoptionReceiptStore
from .library_host import DATA_KEY


def configuration(hass):
    """Prefer the configured internal LAN origin; never derive authority from requests."""
    origin = getattr(hass.config, "internal_url", None) or getattr(
        hass.config, "external_url", None
    )
    if origin is None:
        api = getattr(hass.config, "api", None)
        if api is None or api.use_ssl:
            return None
        # HA's configured API address is trusted local configuration, not an
        # incoming Host/forwarding header. Never guess HTTP for an SSL listener.
        origin = f"http://{api.local_ip}:{api.port}"
    return {"gateway": {"enabled": True, "managed": True, "origin": protected_root(origin)}}


async def prepare(runtime, configuration, revision):
    library = runtime.hass.data.get(DATA_KEY)
    computers = runtime.hass.data.get(KEY)
    if library is None or computers is None or computers.snapshot is None:
        raise ApprovalError()
    if computers.snapshot["restore_pending"]:
        raise ApprovalError()
    # Managed adoption requires a catalog participant. Refuse this feature
    # before worker dispatch rather than poisoning an otherwise valid legacy
    # Library with an unsupported cross-store snapshot or creating partial files.
    if not library.service.catalog_supported:
        raise ApprovalError()
    directory = Path(runtime.hass.config.path("vestahome", "gateway"))
    receipts = AdoptionReceiptStore(library.service._repository.database._path.parent / FILENAME)

    def check():
        if (
            not runtime._current(revision)
            or computers.snapshot is None
            or computers.snapshot["restore_pending"]
        ):
            raise ApprovalError()

    fence = CommitFence(check)

    def create_if_new():
        target = ProvisionTarget(
            directory,
            configuration.checkpoint_directory,
            configuration.origin,
            library_collection(library.service._repository),
        )
        state = inspect(target, receipts)
        if state["state"] == "fresh":
            from .shared_settings_store import SharedSettingsStore

            native_context = SharedSettingsStore.read_context(
                library.service._repository.database._path.parent / "shared-settings",
                target.collection,
            )
            return provision(
                target,
                library.service._repository,
                receipts,
                str(uuid4()),
                "VestaHomeAssistant",
                fence,
                identity_context=native_context,
            )
        if state["state"] != "complete":
            raise ApprovalError()
        return state

    try:
        await library.service._call(create_if_new)
        check()
    finally:
        fence.retire()


async def activate(runtime, revision):
    provider = runtime._provider
    await provider.coordinator.activate()
    if not runtime._current(revision):
        raise ApprovalError()
    library = runtime.hass.data.get(DATA_KEY)
    await library.adoption.enable(lambda: provider.coordinator.capture_read(provider.owner).check())
