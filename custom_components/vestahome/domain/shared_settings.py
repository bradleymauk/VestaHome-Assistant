"""Portable complete settings, independent of HA, local preferences and execution."""

import json
import re
from dataclasses import dataclass
from uuid import UUID

from .hardware_identity import identity_key

MAX_BYTES = 65536
MAX_REVISION = 2**63 - 1


class SharedSettingsError(Exception):
    """Payload-free failure; callers must not log private documents."""

    def __init__(self, code="invalid_shared_settings"):
        self.code = code
        super().__init__(code)


def identity(value):
    if type(value) is not str:
        raise SharedSettingsError()
    try:
        parsed = UUID(value)
        if parsed.int == 0 or str(parsed) != value:
            raise ValueError
    except ValueError:
        raise SharedSettingsError() from None
    return value


def actor(value: object) -> str:
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value) is None:
        raise SharedSettingsError()
    return value


def _exact(value, fields):
    if type(value) is not dict or set(value) != set(fields.split()):
        raise SharedSettingsError()


def _integer(value, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise SharedSettingsError()


def _boolean(value):
    if type(value) is not bool:
        raise SharedSettingsError()


def _pairs(rows):
    result = {}
    for key, value in rows:
        if key in result:
            raise SharedSettingsError()
        result[key] = value
    return result


def _parse_integer(text):
    if text == "-0":
        raise SharedSettingsError()
    return int(text)


def _validate(value):
    if (
        type(value) is not dict
        or type(value.get("version")) is not int
        or value["version"] not in (1, 2)
    ):
        raise SharedSettingsError()
    version = value["version"]
    _exact(
        value,
        "version coordinator history collection revision preferred quiet_hours "
        + ("appearances" if version == 1 else "boards"),
    )
    for key in ("coordinator", "history"):
        (identity if version == 1 else actor)(value[key])
    identity(value["collection"])
    revision = value["revision"]
    if (
        type(revision) is not str
        or re.fullmatch(r"[1-9][0-9]{0,18}", revision) is None
        or int(revision) > MAX_REVISION
    ):
        raise SharedSettingsError()
    rows = value["appearances"] if version == 1 else value["boards"]
    if version == 2:
        from .shared_board_profiles import validate_profiles

        validate_profiles(rows)
    else:
        _validate_appearances(rows)
    _validate_preferences(value, rows)


def _validate_appearances(rows):
    if type(rows) is not list or len(rows) > 256:
        raise SharedSettingsError()
    previous = ""
    for row in rows:
        _exact(row, "board appearance")
        board = identity(row["board"])
        if (
            board <= previous
            or type(row["appearance"]) is not str
            or row["appearance"] not in {"Black", "White"}
        ):
            raise SharedSettingsError()
        previous = board


def _validate_preferences(value, rows):
    preferred = value["preferred"]
    if preferred is not None:
        identity(preferred)
        if preferred not in {
            row["board"] for row in rows if row.get("device_type", "Flagship") == "Flagship"
        }:
            raise SharedSettingsError()
    quiet = value["quiet_hours"]
    _exact(quiet, "enabled time_zone days")
    _boolean(quiet["enabled"])
    zone = quiet["time_zone"]
    if (
        type(zone) is not str
        or re.fullmatch(r"[A-Za-z0-9_+/-]{1,128}", zone) is None
        or "//" in zone
        or zone.startswith("/")
        or zone.endswith("/")
    ):
        raise SharedSettingsError()
    days = quiet["days"]
    if type(days) is not list or len(days) != 7:
        raise SharedSettingsError()
    for index, day in enumerate(days):
        _exact(day, "day enabled start_minute end_minute")
        _integer(day["day"], index, index)
        _boolean(day["enabled"])
        _integer(day["start_minute"], 0, 1439)
        _integer(day["end_minute"], 0, 1439)
        if day["enabled"] and day["start_minute"] == day["end_minute"]:
            raise SharedSettingsError()


@dataclass(frozen=True, slots=True, repr=False, init=False)
class SharedSettings:
    """Canonical private bytes; returned dictionaries are always detached copies."""

    _bytes: bytes

    def __init__(self, raw):
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
            raise SharedSettingsError()
        try:
            value = json.loads(
                raw.decode("utf-8"), object_pairs_hook=_pairs, parse_int=_parse_integer
            )
            _validate(value)
            canonical = json.dumps(
                value, sort_keys=True, separators=(",", ":"), allow_nan=False
            ).encode("ascii")
            if len(canonical) > MAX_BYTES:
                raise SharedSettingsError()
        except ValueError, TypeError, UnicodeError, RecursionError:
            raise SharedSettingsError() from None
        object.__setattr__(self, "_bytes", canonical)

    def document(self):
        return json.loads(self._bytes)

    def export(self):
        return self._bytes

    @property
    def revision(self):
        return int(self.document()["revision"])

    @property
    def context(self):
        value = self.document()
        return tuple(value[key] for key in ("coordinator", "history", "collection"))

    def values(self):
        value = self.document()
        del value["revision"]
        return value

    def validate_update(self, proposed, available, zones):
        if (
            type(proposed) is not SharedSettings
            or type(available) is not frozenset
            or type(zones) is not frozenset
        ):
            raise SharedSettingsError()
        before, after = self.document(), proposed.document()
        if (
            self.context != proposed.context
            or before["version"] > after["version"]
            or self.revision == MAX_REVISION
            or proposed.revision != self.revision + 1
            or after["quiet_hours"]["time_zone"] not in zones
            or self.values() == proposed.values()
        ):
            raise SharedSettingsError("stale_shared_settings")
        from .shared_board_profiles import profiles

        previous = profiles(before)
        for board, row in profiles(after).items():
            if (
                before["version"] == after["version"] == 2
                and board in previous
                and (
                    previous[board]["device_type"] != row["device_type"]
                    or identity_key(previous[board]["board_id"]) != identity_key(row["board_id"])
                )
            ):
                raise SharedSettingsError("invalid_shared_settings")
            if board not in available and previous.get(board) != row:
                raise SharedSettingsError("unknown_shared_board")
        if (
            after["preferred"] is not None
            and after["preferred"] != before["preferred"]
            and after["preferred"] not in available
        ):
            raise SharedSettingsError("unknown_shared_board")


class SharedSettingsCache:
    """Serial session-owned cache; receiving preferences never changes local settings."""

    def __init__(self, context, is_current):
        if type(context) is not tuple or len(context) != 3 or not callable(is_current):
            raise SharedSettingsError()
        self.context = (actor(context[0]), actor(context[1]), identity(context[2]))
        self.is_current = is_current
        self.current = None
        self.offline = True

    def disconnect(self):
        self.offline = True

    def _current(self):
        try:
            return self.is_current() is True
        except Exception:
            # A failing host predicate cannot preserve write admission or leak details.
            return False

    def refresh(self, raw):
        self.disconnect()
        if not self._current():
            raise SharedSettingsError("shared_settings_offline")
        proposed = SharedSettings(raw)
        if (
            proposed.context != self.context
            or self.current is not None
            and (
                proposed.document()["version"] < self.current.document()["version"]
                or proposed.revision < self.current.revision
                or proposed.revision == self.current.revision
                and proposed != self.current
            )
            or not self._current()
        ):
            raise SharedSettingsError("stale_shared_settings")
        self.current, self.offline = proposed, False

    def validate_update(self, proposed, available, zones):
        if self.offline or not self._current() or self.current is None:
            self.disconnect()
            raise SharedSettingsError("shared_settings_offline")
        self.current.validate_update(proposed, available, zones)
        if not self._current():
            self.disconnect()
            raise SharedSettingsError("shared_settings_offline")

    def resolve_preferred(self, available):
        preferred = None if self.current is None else self.current.document()["preferred"]
        return preferred if preferred in available else None
