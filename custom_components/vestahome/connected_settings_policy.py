"""Role enforcement for complete settings updates on the existing client carrier."""

from functools import partial

from .connected_library_authority import ServerActor
from .domain.connected_access import Resource, evaluate
from .domain.library import LibraryError
from .domain.shared_settings import SharedSettingsError


class SettingsFence:
    def __init__(self, access, fence):
        self.access, self.fence = access, fence

    def claim(self):
        self.check_access()
        self.fence.claim()
        self.check_access()

    def check_access(self):
        self.access.check()

    def retire(self):
        self.fence.retire()


class RoleFence(SettingsFence):
    def check_access(self):
        try:
            super().check_access()
        except LibraryError:
            raise SharedSettingsError("shared_settings_context_changed") from None


class ConnectedSettingsGateway:
    def __init__(self, gateway, connected):
        self.gateway, self.connected = gateway, connected

    async def exchange(self, client, value, admission):
        return await self.gateway.exchange(client, value, admission, policy=self)

    async def capture(self, client, admission):
        admission()
        actor = ServerActor(
            client._resumed_client, client.principal.user_id, client.principal.token_id
        )
        context = await self.connected._call(partial(self.connected.authority.capture, actor))
        admission()
        return context

    async def validate_delivery(self, context, admission):
        admission()
        await self.connected._call(context.check, read=True)
        admission()

    def protect(self, context, expected, proposed, fence):
        before, after = expected.document(), proposed.document()
        actions = []
        if before["quiet_hours"] != after["quiet_hours"]:
            actions.append("ManageQuietHours")
        if any(before.get(key) != after.get(key) for key in ("boards", "appearances", "preferred")):
            actions.append("ManageDevices")
        if any(
            evaluate(context.principal, action, Resource("SharedSettings")) != "Allowed"
            for action in actions
        ):
            raise LibraryError("connected_unauthorized")
        self.connected.library.service._gateway_fences.add(fence)
        return RoleFence(context, fence)

    def release(self, fence):
        self.connected.library.service._gateway_fences.discard(fence)


class ConnectedCredentialGateway(ConnectedSettingsGateway):
    def protect_credential(self, context, fence):
        if evaluate(context.principal, "ManageDevices", Resource("SharedSettings")) != "Allowed":
            raise LibraryError("connected_unauthorized")
        self.connected.library.service._gateway_fences.add(fence)
        return RoleFence(context, fence)
