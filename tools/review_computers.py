"""Synthetic authenticated browser boundary over unchanged product commands."""

from types import SimpleNamespace

from custom_components.vestahome.gateway_reviewer import HaReviewer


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
