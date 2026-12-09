"""Version-two portable profile admission; no native binding or credential values."""

import unicodedata

from .configuration import InvalidOrigin, normalize_origin
from .hardware_identity import board_identity, identity_key
from .shared_settings import SharedSettingsError, _exact, identity


def _label(value):
    if (
        type(value) is not str
        or not value
        or value != value.strip()
        or len(value.encode("utf-16-le")) > 200
        or any(
            unicodedata.category(character) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for character in value
        )
    ):
        raise SharedSettingsError()


def validate_profiles(rows):
    if type(rows) is not list or len(rows) > 256:
        raise SharedSettingsError()
    previous = ""
    hardware, names = set(), set()
    for row in rows:
        _exact(
            row, "board board_id name location device_type provider endpoint appearance special_bit"
        )
        board = identity(row["board"])
        if (
            board <= previous
            or row["device_type"] not in ("Flagship", "Note")
            or row["device_type"] == "Note"
            and row["special_bit"] != "Heart"
            or row["provider"] != "Local"
            or type(row["appearance"]) is not str
            or row["appearance"] not in {"Black", "White"}
            or type(row["special_bit"]) is not str
            or row["special_bit"] not in {"Heart", "Degree"}
        ):
            raise SharedSettingsError()
        _label(row["name"])
        try:
            copied = board_identity(row["board_id"])
        except ValueError:
            raise SharedSettingsError() from None
        if (
            copied != row["board_id"]
            or identity_key(copied) in hardware
            or row["name"].casefold() in names
        ):
            raise SharedSettingsError()
        hardware.add(identity_key(copied))
        names.add(row["name"].casefold())
        _label(row["location"])
        try:
            normalized = normalize_origin(row["endpoint"])
        except InvalidOrigin:
            raise SharedSettingsError() from None
        if normalized.endswith(":80"):
            normalized = normalized[:-3]
        if normalized != row["endpoint"]:
            raise SharedSettingsError()
        previous = board


def profiles(document):
    if document["version"] == 1:
        return {row["board"]: row for row in document["appearances"]}
    return {row["board"]: row for row in document["boards"]}
