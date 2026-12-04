"""Read-only connection descriptor and strict independent response admission."""

import json
import re

from .discovery import PRODUCT

COMMAND = "vestahome/connection/check"
MAX_BYTES = 4096
CAPABILITY = "connection-check-v1"
STATE_KEY = "vestahome_gateway_connection"


def descriptor():
    """No identity, Library readiness, permissions, credentials or private data."""
    return {
        "product": PRODUCT,
        "version": 1,
        "capabilities": [
            CAPABILITY,
            "rotation-deliveries-v1",
            "publication-saver-v1",
            "category-permissions-v1",
            "admin-history-delete-v1",
            "client-platform-v1",
            "library-delta-v1",
            "library-peer-delta-v1",
            "rotation-get-batch-v1",
            "library-rejections-v1",
            "library-rejections-v2",
            "note-library-policy-v1",
        ],
    }


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def _validate(value, depth=0):
    if isinstance(value, (dict, list)):
        if depth >= 4:
            raise ValueError()
        for child in value.items() if type(value) is dict else value:
            if type(value) is dict:
                child[0].encode("utf-8")
                _validate(child[1], depth + 1)
            else:
                _validate(child, depth + 1)
    elif type(value) is str:
        value.encode("utf-8")
    elif type(value) is float and not float("-inf") < value < float("inf"):
        raise ValueError()


def classify_response(data):
    """Match the initial connection contract, not content-sync compatibility."""
    if type(data) is not bytes or len(data) > MAX_BYTES:
        return "InvalidMessage"
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs)
        _validate(value)
        if (
            type(value) is not dict
            or type(value.get("id")) is not int
            or value["id"] != 1
            or value.get("type") != "result"
            or type(value.get("success")) is not bool
        ):
            return "InvalidMessage"
        if value["success"] is False:
            return _error_response(value)
        return _success_response(value)
    except ValueError, UnicodeError, RecursionError:
        return "InvalidMessage"


def _error_response(value):
    error = value.get("error")
    if (
        set(value) != {"id", "type", "success", "error"}
        or type(error) is not dict
        or type(error.get("code")) is not str
        or type(error.get("message")) is not str
    ):
        return "InvalidMessage"
    if error["code"] in ("unknown_command", "incompatible"):
        return "Incompatible"
    return "AuthenticationRejected" if error["code"] == "unauthorized" else "Rejected"


def _success_response(value):
    result = value.get("result")
    if (
        set(value) != {"id", "type", "success", "result"}
        or type(result) is not dict
        or set(result) != {"product", "version", "capabilities"}
        or type(result["product"]) is not str
        or type(result["version"]) is not int
        or not 1 <= result["version"] <= 2147483647
        or type(result["capabilities"]) is not list
    ):
        return "InvalidMessage"
    names = result["capabilities"]
    if (
        len(names) > 32
        or any(
            type(name) is not str or re.fullmatch(r"[A-Za-z0-9._-]{1,64}", name) is None
            for name in names
        )
        or len(set(names)) != len(names)
    ):
        return "InvalidMessage"
    return (
        "Completed"
        if result["product"] == PRODUCT and result["version"] == 1 and CAPABILITY in names
        else "Incompatible"
    )
