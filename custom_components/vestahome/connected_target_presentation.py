"""HA-local target kind/room presentation; no portable room assignment."""

import unicodedata

from .domain.library import LibraryError


def capture(native, icons=None):
    """Read native device assignments, preserving actual room display names."""
    areas = {row["area_id"]: row["name"] for row in native.areas()}
    result = {}
    for row in native.capture():
        if row.area_id is not None and row.area_id not in areas:
            raise LibraryError("shared_board_registry_changed")
        location = "" if row.area_id is None else areas[row.area_id]
        if (
            type(location) is not str
            or row.area_id is not None
            and not location.strip()
            or any(unicodedata.category(char) in {"Cc", "Cs"} for char in location)
            or len(location.encode("utf-16-le")) > 512
        ):
            raise LibraryError("shared_board_registry_changed")
        icon = icons.get(row.area_id) if icons and row.area_id is not None else None
        if (
            type(icon) is not str
            or not 1 <= len(icon.encode("utf-16-le", errors="surrogatepass")) <= 256
            or any(unicodedata.category(char) in {"Cc", "Cs"} for char in icon)
        ):
            icon = None
        result[row.entry_id] = ("playground" if row.virtual else "physical", location, icon)
    return result


def row(snapshot, native, kind):
    """An absent or changed kind never becomes a guessed virtual/physical row."""
    value = snapshot.get(native)
    if value is None or value[0] != kind:
        raise LibraryError("publication_target_unavailable")
    result = dict(kind=kind, location=value[1])
    if len(value) == 3 and value[2] is not None:
        result["location_icon"] = value[2]
    return result
