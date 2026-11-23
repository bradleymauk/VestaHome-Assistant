"""Version-specific HA 2026.10.1 identity seam; no HA import or token parsing.

Only a server-established ActiveConnection may be passed by a future command
adapter. No request field can supply a user, token ID, owner or liveness flag.
"""

import asyncio
import math
import time

from .gateway_authorization import GatewayAuthorizationError, _identity


class HaPrincipal:
    """Owned request/session lease over live HA token identity and revocation.

    The future host supplies an installation-owner identity predicate. Bind must
    run on HA's event loop; callers close the returned lease in finally. This
    adapter is not installed and does not authenticate/provision tokens itself.
    """

    required_token_type = "long_lived_access_token"

    @classmethod
    async def bind(cls, hass, connection, owner, is_current, *, listen, now=time.time):
        """Observe disconnect/revocation before any asynchronous identity lookup."""
        principal = cls(hass, connection, owner, is_current, now)
        try:
            principal._subscriptions[principal._key] = principal._notification
            principal._observe_identity(listen)
            principal.check()
            user = await principal._auth.async_get_user(principal.user_id)
            principal.check()
            if user is not principal._user:
                raise GatewayAuthorizationError()
            return principal
        except asyncio.CancelledError:
            # Cancellation still propagates, but never leaves callbacks behind.
            principal.close()
            raise
        except Exception:
            principal.close()
            raise GatewayAuthorizationError() from None

    def __init__(self, hass, connection, owner, is_current, now):
        self._initialize(hass, owner, is_current, now)
        self._socket_bound = True
        try:
            self._connection, self._user = connection, connection.user
            self._subscriptions = connection.subscriptions
            if type(self._subscriptions) is not dict:
                raise GatewayAuthorizationError()
            self.user_id = _identity(self._user.id)
            self.token_id = _identity(connection.refresh_token_id)
            self._token = self._auth.async_get_refresh_token(self.token_id)
        except Exception:
            raise GatewayAuthorizationError() from None

    def _initialize(self, hass, owner, is_current, now):
        self._active = True
        self._remove = None
        self._listeners = []
        self._commit_fences = set()
        self._key = object()
        self._notification = self._invalidate
        self._socket_bound = False
        try:
            self._loop = asyncio.get_running_loop()
            self._hass, self._auth = hass, hass.auth
            self._owner, self._is_current, self._now = owner, is_current, now
            if not callable(is_current):
                raise GatewayAuthorizationError()
        except Exception:
            raise GatewayAuthorizationError() from None

    @classmethod
    def restore_unpair(cls, hass, owner, is_current, user_id, token_id, *, now=time.time):
        """Retain the exact live credential named by a stored unpair request."""
        retained = cls.__new__(cls)
        retained._initialize(hass, owner, is_current, now)
        try:
            retained.user_id, retained.token_id = _identity(user_id), _identity(token_id)
            retained._connection = None
            retained._token = retained._auth.async_get_refresh_token(retained.token_id)
            if retained._token is None:
                raise GatewayAuthorizationError()
            retained._user = retained._token.user
            retained.check()
            retained._observe_identity(hass.bus.async_listen)
            retained.check()
            return retained
        except BaseException:
            retained.close()
            raise

    def _observe_identity(self, listen):
        self._listen = listen
        remove = self._auth.async_register_revoke_token_callback(self.token_id, self._invalidate)
        if not callable(remove):
            raise GatewayAuthorizationError()
        self._remove = remove
        for event_type in ("user_updated", "user_removed"):
            unsubscribe = listen(event_type, self._user_changed)
            if not callable(unsubscribe):
                raise GatewayAuthorizationError()
            self._listeners.append(unsubscribe)

    def retain_for_unpair(self):
        """Capture the same live credential for a single administrator-reviewed removal."""
        self.check()
        retained = HaPrincipal(
            self._hass, self._connection, self._owner, self._is_current, self._now
        )
        retained._socket_bound = False
        try:
            if retained._token is not self._token or retained._user is not self._user:
                raise GatewayAuthorizationError()
            retained._observe_identity(self._listen)
            retained.check()
            self.check()
            return retained
        except BaseException:
            retained.close()
            raise

    def _invalidate(self):
        # HA iterates subscription dictionaries and revocation callback sets.
        # Never mutate either collection from inside its notification traversal.
        self._active = False
        for fence in self._commit_fences:
            fence.retire()

    def watch_commit(self, fence):
        """Attach a host-owned memory fence; notifications never run worker/HA I/O."""
        self.check()
        self._commit_fences.add(fence)
        return lambda: self._commit_fences.discard(fence)

    def commit_deadline(self):
        """Conservative monotonic expiry sampled before loop-owned HA checks."""
        started = time.monotonic()
        self.check()
        try:
            token = self._token
            now = self._now()
            if type(now) not in (int, float) or not math.isfinite(now):
                raise GatewayAuthorizationError()
            seconds = min(
                30,
                token.created_at.timestamp() + token.access_token_expiration.total_seconds() - now,
                token.expire_at - now if token.expire_at is not None else 30,
            )
            if not math.isfinite(seconds) or seconds <= 0:
                raise GatewayAuthorizationError()
            return started + seconds
        except Exception:
            self._invalidate()
            raise GatewayAuthorizationError() from None

    def _user_changed(self, event):
        if event.data.get("user_id") == self.user_id:
            self._invalidate()

    def check(self):
        """No await between this check and a loop-owned protected boundary."""
        try:
            task = asyncio.current_task()
            connection, user, token = self._connection, self._user, self._token
            if (
                not self._active
                or asyncio.get_running_loop() is not self._loop
                or (task is not None and task.cancelling())
                or self._is_current(self._owner) is not True
                or self._hass.auth is not self._auth
                or (
                    self._socket_bound
                    and (
                        connection.hass is not self._hass
                        or connection.user is not user
                        or connection.refresh_token_id != self.token_id
                        or connection.subscriptions is not self._subscriptions
                        or self._subscriptions.get(self._key) is not self._notification
                    )
                )
                or user.id != self.user_id
                or user.is_active is not True
                or user.is_admin is not True
                or token is None
                or self._auth.async_get_refresh_token(self.token_id) is not token
                or token.id != self.token_id
                or token.user is not user
                or user.refresh_tokens.get(self.token_id) is not token
                or token.token_type != self.required_token_type
            ):
                raise GatewayAuthorizationError()
            self._check_expiry(token)
        except Exception:
            # Trusted API failures are also fail-closed and payload-free.
            self._invalidate()
            raise GatewayAuthorizationError() from None

    def check_owner(self, owner):
        """Do not reuse a trusted connection from another installation owner."""
        self.check()
        if self._owner is not owner:
            raise GatewayAuthorizationError()

    def _check_expiry(self, token):
        self._require_unexpired(token, self._now())

    @classmethod
    def check_retained_binding(cls, hass, user_id, token_id):
        """Revalidate the exact original credential identity during reviewed recovery."""
        token = hass.auth.async_get_refresh_token(token_id)
        if token is None or token.id != token_id or token.token_type != cls.required_token_type:
            raise GatewayAuthorizationError()
        user = token.user
        if (
            user.id != user_id
            or user.is_active is not True
            or user.is_admin is not True
            or user.refresh_tokens.get(token_id) is not token
        ):
            raise GatewayAuthorizationError()
        cls._require_unexpired(token, time.time())

    @staticmethod
    def _require_unexpired(token, now):
        expiry = token.expire_at
        issued = token.created_at.timestamp()
        duration = token.access_token_expiration.total_seconds()
        if (
            type(now) not in (int, float)
            or not math.isfinite(now)
            or not math.isfinite(issued)
            or not math.isfinite(duration)
            or duration <= 0
            or issued + duration <= now
            or (
                expiry is not None
                and (type(expiry) not in (int, float) or not math.isfinite(expiry) or expiry <= now)
            )
        ):
            raise GatewayAuthorizationError()

    def close(self):
        """Idempotent release outside HA notification traversal; no raw errors."""
        self._invalidate()
        if self._socket_bound:
            self._subscriptions.pop(self._key, None)
        remove, self._remove = self._remove, None
        listeners, self._listeners = self._listeners, []
        for cleanup in [*listeners, *([remove] if remove is not None else [])]:
            try:
                cleanup()
            except Exception:
                # Cleanup is best effort after authority is irreversibly closed.
                # Nothing may report success or emit a private response here.
                pass
