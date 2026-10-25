"""Separate normal-HA-browser administrator lease, never a dedicated client grant."""

import math
import time

from .gateway_authorization import GatewayAuthorizationError
from .gateway_principal import HaPrincipal


class HaReviewer(HaPrincipal):
    """Use HA's established browser socket lifetime, not refresh-token creation age.

    A normal refresh token can predate many renewed access tokens. ActiveConnection
    exposes no current JWT expiry. We claim only live server connection/token/user
    checks plus refresh-token expiry; no JWT is read, decoded or invented here.
    Dedicated long-lived/system/preauthenticated clients cannot be reviewers.
    """

    required_token_type = "normal"

    def _check_expiry(self, token):
        now, expiry = self._now(), token.expire_at
        if (
            type(now) not in (int, float)
            or not math.isfinite(now)
            or expiry is not None
            and (type(expiry) not in (int, float) or not math.isfinite(expiry) or expiry <= now)
        ):
            raise GatewayAuthorizationError()

    def commit_deadline(self):
        started = time.monotonic()
        self.check()
        try:
            now, expiry = self._now(), self._token.expire_at
            if type(now) not in (int, float) or not math.isfinite(now):
                raise GatewayAuthorizationError()
            if expiry is not None and (
                type(expiry) not in (int, float) or not math.isfinite(expiry)
            ):
                raise GatewayAuthorizationError()
            remaining = min(30, expiry - now) if expiry is not None else 30
            if not math.isfinite(remaining) or remaining <= 0:
                raise GatewayAuthorizationError()
            return started + remaining
        except Exception:
            self._invalidate()
            raise GatewayAuthorizationError() from None
