"""Public product presence only: no identities, content, keys or grants."""

import json

PRODUCT = "vestahome-assistant"
PATH = "/api/vestahome/discovery"
MAX_BYTES = 1024
RESPONSE = b'{"product":"vestahome-assistant","discovery_version":1}'


def matches(data):
    """Independently admit the shared product-presence response contract."""
    if type(data) is not bytes or len(data) > MAX_BYTES:
        return False
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs)
        return (
            type(value) is dict
            and set(value) == {"product", "discovery_version"}
            and value["product"] == PRODUCT
            and type(value["discovery_version"]) is int
            and value["discovery_version"] == 1
        )
    except ValueError, UnicodeError, RecursionError:
        return False


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError()
        result[key] = value
    return result
