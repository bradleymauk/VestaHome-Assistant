"""Synthetic authenticated browser boundary over unchanged product commands."""

from types import SimpleNamespace

from custom_components.vestahome.gateway_reviewer import HaReviewer


async def seed_review_computers(service, authority):
    """Install synthetic groups in the same role store used by browser commands."""
    from uuid import uuid4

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

    def commit():
        store = authority.store
        store.change(store.read()["revision"], seed, lambda: None)

    await service._call(commit)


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
