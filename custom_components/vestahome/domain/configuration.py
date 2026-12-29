"""Pure setup-input validation; never resolves, authenticates or persists."""

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

MAX_ORIGIN_CHARACTERS = 2048
MAX_CREDENTIAL_CHARACTERS = 4096
_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.ASCII)
_NUMERIC_HOST = re.compile(r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+)){0,3}")


class InvalidOrigin(ValueError):
    """An invalid setup origin, without echoing any supplied address or key."""

    code = "invalid_origin"
    category = "validation"

    def __init__(self):
        super().__init__("Enter an HTTP hostname or IPv4 origin without credentials or a path.")


class InvalidCredential(ValueError):
    """A missing or unsafe header value, without imposing an invented key format."""

    code = "invalid_key"
    category = "validation"

    def __init__(self):
        super().__init__("Enter an API key without whitespace or control characters.")


def normalize_origin(value: str) -> str:
    """Normalize one explicit HTTP origin. This does not prove LAN reachability."""
    if type(value) is not str or not value or len(value) > MAX_ORIGIN_CHARACTERS:
        raise InvalidOrigin()
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise InvalidOrigin()
    value = value.strip(" ")
    if any(character.isspace() for character in value) or any(c in value for c in "\\?#"):
        raise InvalidOrigin()
    try:
        parsed = urlsplit(value)
        host, port = parsed.hostname, parsed.port
    except ValueError:
        raise InvalidOrigin() from None
    if (
        parsed.scheme != "http"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or ":" in host
        or parsed.netloc.endswith(":")
        or port == 0
    ):
        raise InvalidOrigin()
    # Some resolvers interpret legacy hexadecimal hostnames as IPv4 literals.
    if all(character in "0123456789." for character in host) or _NUMERIC_HOST.fullmatch(host):
        try:
            ipaddress.IPv4Address(host)
        except ipaddress.AddressValueError:
            raise InvalidOrigin() from None
    elif len(host) > 253 or any(
        not _HOST_LABEL.fullmatch(label) for label in host.removesuffix(".").split(".")
    ):
        raise InvalidOrigin()
    # Shared Settings and Windows serialize the default HTTP port implicitly.
    return "http://" + host + (":" + str(port) if port not in (None, 80) else "")


def normalize_setup_origin(value: str) -> str:
    """Accept the mobile app's bare hostname; keep persisted origins explicit."""
    if type(value) is not str or len(value) > MAX_ORIGIN_CHARACTERS:
        raise InvalidOrigin()
    bare = "://" not in value
    if bare:
        value = value.strip(" ")
        if "/" in value:
            raise InvalidOrigin()
        value = "http://" + value + (":7000" if ":" not in value else "")
    return normalize_origin(value)


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class ConnectionDraft:
    """Validated in-memory inputs, not a verified connection or saved config entry."""

    origin: str
    api_key: str

    def __post_init__(self):
        if (
            type(self.api_key) is not str
            or not self.api_key
            or len(self.api_key) > MAX_CREDENTIAL_CHARACTERS
            or any(not 33 <= ord(character) <= 126 for character in self.api_key)
        ):
            raise InvalidCredential()
        object.__setattr__(self, "origin", normalize_origin(self.origin))

    def __repr__(self):
        return "ConnectionDraft(<redacted>)"
