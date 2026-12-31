"""HA-local target kind/room presentation; no portable room assignment."""

import unicodedata

from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError


def capture(native, icons=None, *, appearance_for=None):
    """Read rooms and effective names together from the reviewed native rows."""
    areas = {row["area_id"]: row["name"] for row in native.areas()}
    boards = native.capture()
    result = {}

    def location_of(area_id):
        if area_id is not None and area_id not in areas:
            raise LibraryError("shared_board_registry_changed")
        location = "" if area_id is None else areas[area_id]
        if (
            type(location) is not str
            or area_id is not None
            and not location.strip()
            or any(unicodedata.category(char) in {"Cc", "Cs"} for char in location)
            or len(location.encode("utf-16-le")) > 512
        ):
            raise LibraryError("shared_board_registry_changed")
        icon = icons.get(area_id) if icons and area_id is not None else None
        if (
            type(icon) is not str
            or not 1 <= len(icon.encode("utf-16-le", errors="surrogatepass")) <= 256
            or any(unicodedata.category(char) in {"Cc", "Cs"} for char in icon)
        ):
            icon = None
        return location, icon

    for row in boards:
        presentation = ("playground" if row.virtual else "physical", *location_of(row.area_id))
        appearance = appearance_for(row.entry_id) if appearance_for is not None else None
        appearance = appearance if appearance in ("Black", "White") else None
        name = getattr(row, "name", None)
        if name is not None:
            presentation = (*presentation, appearance, name)
        elif appearance is not None:
            presentation = (*presentation, appearance)
        result[row.entry_id] = presentation
        if row.virtual and (note_name := getattr(row, "note_name", None)) is not None:
            result[NOTE_HISTORY_TARGET] = (
                "playground",
                *location_of(row.note_area_id),
                None,
                note_name,
            )
    return result


def row(snapshot, native, kind):
    """An absent or changed kind never becomes a guessed virtual/physical row."""
    value = snapshot.get(native)
    if value is None or value[0] != kind:
        raise LibraryError("publication_target_unavailable")
    result = dict(kind=kind, location=value[1])
    if len(value) >= 3 and value[2] is not None:
        result["location_icon"] = value[2]
    if len(value) >= 4 and value[3] is not None:
        result["appearance"] = value[3]
    return result


def display_name(snapshot, native, fallback):
    value = snapshot.get(native) if snapshot is not None else None
    return value[4] if value is not None and len(value) == 5 else fallback


def portable_row(snapshot, target):
    """The common catalog and Schedule picker contract never carries a native ID."""
    return dict(
        id=target.identity,
        name=display_name(snapshot, target.native, target.name),
        special_bit=target.special_bit,
        **({"product": "Note"} if target.product == "Note" else {}),
    )
