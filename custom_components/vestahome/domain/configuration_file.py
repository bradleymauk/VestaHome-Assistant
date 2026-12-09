"""Versioned user-selected private configuration. No I/O, logging or activation."""

from .configuration import InvalidOrigin, normalize_setup_origin
from .hardware_identity import board_identity

MAX_FILE_BYTES = 16384
FLAGSHIP_VERSION = "Version: 1"
NOTE_VERSION = "Version: 2"
HEADING = "Vestaboard API key backup"
WARNING = "PRIVATE: This file contains an unencrypted enablement token and API key. Keep it in a safe location."
FIELDS = (
    "Name",
    "Board ID",
    "Location",
    "Product",
    "Color",
    "API",
    "Endpoint",
    "Enablement Token",
    "Local API Key",
    "Bit",
)


class ConfigurationFileError(ValueError):
    """Fixed error text never retains the private file or a parse exception."""

    def __init__(self):
        super().__init__("The configuration file is invalid or its version is unsupported.")


def credential(value):
    return type(value) is str and 1 <= len(value) <= 512 and all(33 <= ord(c) <= 126 for c in value)


def label(value):
    return (
        type(value) is str
        and 1 <= len(value) <= 100
        and value.strip() == value
        and all(ord(c) >= 32 and not 127 <= ord(c) <= 159 for c in value)
    )


def parse_configuration_file(text):
    """Read the product-bound format with required copied Board ID and Bit."""
    if type(text) is not str or len(text) > MAX_FILE_BYTES:
        raise ConfigurationFileError()
    try:
        if len(text.encode("utf-8")) > MAX_FILE_BYTES:
            raise ConfigurationFileError()
    except UnicodeError:
        raise ConfigurationFileError() from None
    lines = text.replace("\r\n", "\n").split("\n")
    if (
        len(lines) != 16
        or lines[0] != HEADING
        or not lines[1].startswith("PRIVATE: ")
        or lines[2] != "Format: vestahome.board-configuration"
        or lines[4] != ""
        or lines[-1] != ""
    ):
        raise ConfigurationFileError()
    values = {}
    for name, line in zip(FIELDS, lines[5:15], strict=True):
        prefix = name + ": "
        if not line.startswith(prefix):
            raise ConfigurationFileError()
        values[name] = line[len(prefix) :]
    try:
        if board_identity(values["Board ID"]) != values["Board ID"]:
            raise ConfigurationFileError()
    except ValueError:
        raise ConfigurationFileError() from None
    if (
        (lines[3], values["Product"])
        not in ((FLAGSHIP_VERSION, "Flagship"), (NOTE_VERSION, "Note"))
        or values["API"] != "Local"
        or values["Color"] not in ("Black", "White")
        or values["Bit"] not in ("Heart", "Degree")
        or (values["Product"] == "Note" and values["Bit"] != "Heart")
        or not label(values["Name"])
        or values["Name"].casefold() == "playground"
        or not label(values["Location"])
        or not credential(values["Enablement Token"])
        or not credential(values["Local API Key"])
    ):
        raise ConfigurationFileError()
    try:
        values["Endpoint"] = normalize_setup_origin(values["Endpoint"])
    except InvalidOrigin:
        raise ConfigurationFileError() from None
    return values


def format_configuration_file(values):
    """Keep version, discriminator and field order identical to Windows exports."""
    text = "\r\n".join(
        [
            HEADING,
            WARNING,
            "Format: vestahome.board-configuration",
            NOTE_VERSION if values["Product"] == "Note" else FLAGSHIP_VERSION,
            "",
            *(name + ": " + values[name] for name in FIELDS),
            "",
        ]
    )
    parse_configuration_file(text)
    return text
