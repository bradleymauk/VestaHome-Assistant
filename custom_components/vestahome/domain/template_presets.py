"""Bounded starter presets and explicit parameters; no source editor or I/O.

Defaults/names follow WPF PlaygroundAssetCatalog and AppText.Playground at
16718752a263b2350880132ae1b265f7d342502f. Parameter editing is the approved HA
extension, not a claim that WPF's starter gallery already edits parameters.
"""

from dataclasses import dataclass

from .formatting import TextFormattingError, format_text
from .library import LibraryError
from .templates import render_template


class PresetError(LibraryError):
    """Constant safe errors, without parameter/source/SQL text."""


@dataclass(frozen=True, slots=True)
class Preset:
    id: str
    name: str
    category: str
    description: str
    heading: str
    message: str


PRESETS = (
    Preset(
        "warm-welcome",
        "Warm welcome",
        "Welcome",
        "A centered welcome for guests or a visiting team.",
        "WELCOME",
        "WE'RE GLAD YOU'RE HERE",
    ),
    Preset(
        "birthday-greeting",
        "Birthday greeting",
        "Celebration",
        "A simple birthday message ready to personalize.",
        "HAPPY BIRTHDAY",
        "HAVE A GREAT DAY",
    ),
    Preset(
        "meeting-reminder",
        "Meeting reminder",
        "Office",
        "A concise reminder for a room or team meeting.",
        "TEAM MEETING",
        "STARTING SOON",
    ),
    Preset(
        "be-right-back",
        "Be right back",
        "Status",
        "A temporary status message with a return prompt.",
        "BE RIGHT BACK",
        "RETURNING AT ____",
    ),
)


def preset(identity):
    if type(identity) is not str:
        raise PresetError("template_missing")
    for item in PRESETS:
        if item.id == identity:
            return item
    raise PresetError("template_missing")


def render_preset(identity, parameters):
    """Render one explicit parameter snapshot, returning no partial message."""
    preset(identity)
    if type(parameters) is not dict or set(parameters) != {"heading", "message"}:
        raise PresetError("invalid_template_parameters")
    for value in parameters.values():
        if (
            type(value) is not str
            or len(value.encode("utf-16-le", errors="surrogatepass")) > 160
            or any(
                ord(char) < 32 or 0x7F <= ord(char) <= 0x9F or 0xD800 <= ord(char) <= 0xDFFF
                for char in value
            )
        ):
            raise PresetError("invalid_template_parameters")
    # Substitutions are never rescanned as source and never retrieve HA data.
    text = render_template("{{heading}}\n{{message}}", parameters)
    try:
        return format_text(text, horizontal_alignment="Center", vertical_alignment="Center")
    except TextFormattingError as error:
        raise PresetError(error.code) from None
