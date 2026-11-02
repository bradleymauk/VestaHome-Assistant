"""Synthetic authenticated browser boundary over unchanged product commands."""

from types import SimpleNamespace

from custom_components.vestahome.gateway_reviewer import HaReviewer


class ReviewConnectedComputers:
    """Synthetic actor/data boundary over the product's retained role management."""

    def __init__(self, runtime, directory, *, authority=None):
        self.runtime, self.directory = runtime, directory
        self.authority = authority

    async def start(self):
        from uuid import uuid4

        from custom_components.vestahome.connected_library_authority import ConnectedAuthority
        from custom_components.vestahome.connected_management_host import ConnectedManagement
        from custom_components.vestahome.connected_role_store import ConnectedRoleStore

        if self.authority is None:
            self.authority = ConnectedAuthority(
                ConnectedRoleStore(self.directory / "review-roles.json")
            )

        def seed(value):
            value["client_versions"] = {}
            value["customizations"] = {}
            for role, clients in (
                ("User", ("Studio-desktop", "Studio-laptop")),
                ("Owner", ("Office-desktop",)),
                ("Admin", ("Workshop-desktop",)),
                ("User", ("New-laptop",)),
            ):
                group = str(uuid4())
                name, accent = {
                    "Studio-desktop": ("Alex", "#f59e0b"),
                    "Office-desktop": ("Jordan", "#18bcf2"),
                    "Workshop-desktop": ("Morgan", "#22c55e"),
                    "New-laptop": ("Casey", "#c084fc"),
                }[clients[0]]
                value["customizations"][group] = dict(
                    name=name, accent=accent.upper(), preview="Realistic"
                )
                value["groups"][group] = role
                for client in clients:
                    value["client_versions"][client] = "1.0.0"
                    value["computers"][client] = dict(
                        user="synthetic-user",
                        token="synthetic-" + client,
                        group=group,
                        approved=client != "New-laptop",
                    )

        await self._call(
            lambda: self.authority.store.change(
                self.authority.store.read()["revision"], seed, self._current
            )
        )
        self.management = ConnectedManagement(self)

    def _current(self):
        if self.runtime.closed:
            raise RuntimeError("Synthetic review is closed.")

    async def _call(self, call):
        return await self.runtime.service._call(call)

    async def request(self, payload):
        from functools import partial

        from custom_components.vestahome.connected_library_authority import ServerActor
        from custom_components.vestahome.connected_library_wire import ManagementRequest, dispatch
        from custom_components.vestahome.domain.library import LibraryError

        actor = ServerActor(None, "synthetic-admin", "synthetic-browser", True)
        fence = SimpleNamespace(claim=self._current)
        request = await self._call(partial(dispatch, None, self.authority, actor, payload, fence))
        if type(request) is not ManagementRequest or not (
            request.request["op"].startswith("computer_") or request.request["op"] == "policy_watch"
        ):
            raise LibraryError("invalid_library_request")
        result = await self.management.request(
            request.access, request.request, self._current, fence
        )
        return result


class ReviewBrowser:
    def __init__(self, hass):
        self.hass = hass
        user = SimpleNamespace(id="synthetic-admin", is_admin=True, is_active=True)
        token = SimpleNamespace(
            id="synthetic-browser", user=user, token_type="normal", expire_at=None
        )
        user.refresh_tokens = {token.id: token}

        async def get_user(identity):
            return user if identity == user.id else None

        hass.auth = SimpleNamespace(
            async_get_user=get_user,
            async_get_refresh_token=lambda identity: token if identity == token.id else None,
            async_register_revoke_token_callback=lambda *_args: lambda: None,
        )
        self.result, self.error = None, None
        self.connection = SimpleNamespace(
            hass=hass,
            user=user,
            refresh_token_id=token.id,
            subscriptions={},
            send_result=self.succeeded,
            send_error=self.failed,
        )

    def succeeded(self, _identity, result):
        self.result = result

    def failed(self, _identity, code, _message):
        self.error = code

    async def bind(self, hass, connection, owner, current):
        return await HaReviewer.bind(
            hass, connection, owner, current, listen=lambda *_args: lambda: None
        )

    async def request(self, handler, command):
        self.result, self.error = None, None
        await handler(self.hass, self.connection, {"id": 1, **command}, bind=self.bind)
        if self.error or self.result is None:
            from custom_components.vestahome.domain.library import LibraryError

            raise LibraryError("computer_change_unconfirmed")
        return self.result
