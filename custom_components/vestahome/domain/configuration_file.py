"""Versioned user-selected private configuration. No I/O, logging or activation."""

from .configuration import InvalidOrigin, normalize_setup_origin

MAX_FILE_BYTES = 16384
HEADING = "Vestaboard API key backup"
WARNING = "PRIVATE: This file contains an unencrypted enablement token and API key. Keep it in a safe location."
FIELDS = (
    "Name",
    "Location",
    "Product",
    "Color",
    "API",
    "Endpoint",
    "Enablement Token",
    "Local API Key",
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
    """Read legacy v1 and bit-aware v2 Flagship/Local files without guessing hardware."""
    if type(text) is not str or len(text) > MAX_FILE_BYTES:
        raise ConfigurationFileError()
    try:
        if len(text.encode("utf-8")) > MAX_FILE_BYTES:
            raise ConfigurationFileError()
    except UnicodeError:
        raise ConfigurationFileError() from None
    lines = text.replace("\r\n", "\n").split("\n")
    if (
        len(lines) not in (14, 15)
        or lines[0] != HEADING
        or not lines[1].startswith("PRIVATE: ")
        or lines[2] != "Format: vestahome.board-configuration"
        or (lines[3], len(lines)) not in (("Version: 1", 14), ("Version: 2", 15))
        or lines[4] != ""
        or lines[-1] != ""
    ):
        raise ConfigurationFileError()
    values = {}
    for name, line in zip(FIELDS, lines[5:13], strict=True):
        prefix = name + ": "
        if not line.startswith(prefix):
            raise ConfigurationFileError()
        values[name] = line[len(prefix) :]
    if len(lines) == 15:
        if lines[13] not in ("Bit: Heart", "Bit: Degree"):
            raise ConfigurationFileError()
        values["Bit"] = lines[13][5:]
    if (
        values["Product"] != "Flagship"
        or values["API"] != "Local"
        or values["Color"] not in ("Black", "White")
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
            "Version: 2",
            "",
            *(name + ": " + values[name] for name in FIELDS),
            "Bit: " + values.get("Bit", "Heart"),
            "",
        ]
    )
    parse_configuration_file(text)
    return text
