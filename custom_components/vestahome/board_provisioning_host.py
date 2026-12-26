"""Retained private participant; no key retrieval RPC or automatic device action."""

from functools import partial

from .domain.shared_settings import SharedSettingsError
from .gateway_shared_settings import BoardBindings
from .shared_settings_host import SharedSettingsHost


class BoardProvisioningHost(SharedSettingsHost):
    # A private provisioning ledger is not a shared execution policy.
    _share_policy_reads = False

    def __init__(self, store, execute):
        super().__init__(store, execute)
        self.registry = None

    async def load_bindings(self, available_native, admission):
        state = await self.read(admission)
        mapping = state.bindings
        registry = BoardBindings(
            mapping,
            frozenset(board for board, native in mapping.items() if native in available_native),
        )
        if registry != self.registry:
            self.registry = registry
        return self.registry

    async def bind(self, board, native, available_native, fence, admission):
        available = frozenset(available_native)
        state = await self._run(
            partial(self.store.bind, board, native, available, fence), admission, fence
        )
        self.registry = BoardBindings(
            state.bindings,
            frozenset(board for board, target in state.bindings.items() if target in available),
        )
        return self.registry

    async def receive(self, operation, owner, board, kind, revision, value, fence, admission):
        return await self._run(
            partial(self.store.receive, operation, owner, board, kind, revision, value, fence),
            admission,
            fence,
        )

    def current_bindings(self):
        if self.closed or self.paused or self.registry is None:
            raise SharedSettingsError("board_provisioning_unavailable")
        return self.registry
