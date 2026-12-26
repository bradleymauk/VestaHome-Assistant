"""Local confirmed-publication History, independent of HA, SQL and native codes."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from .message import LogicalMessage, NoteMessage

HISTORY_LIMIT = 30
NOTE_HISTORY_TARGET = "urn:vestahome:assistant-playground:note:v1"


class HistoryError(ValueError):
    """Allowlisted, content-free History admission or storage failure."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def identity(value: object) -> str:
    if type(value) is not str or len(value) != 36:
        raise HistoryError("invalid_history_record")
    try:
        parsed = UUID(value)
    except ValueError:
        raise HistoryError("invalid_history_record") from None
    if str(parsed) != value or parsed.int == 0:
        raise HistoryError("invalid_history_record")
    return value


@dataclass(frozen=True, slots=True, repr=False)
class HistorySummary:
    """Bounded list metadata. No board payload, key, origin or current state."""

    identity: str
    target_id: str | None
    target_name: str
    source: str
    published_utc: str
    product: str = "Flagship"

    def __post_init__(self) -> None:
        identity(self.identity)
        if self.product not in ("Flagship", "Note") or (
            self.product == "Note"
            and self.source not in {"physical", "observed"}
            and not (self.source == "unknown" and self.target_id is None)
        ):
            raise HistoryError("invalid_history_record")
        if (
            not (
                self.source == "unknown"
                and self.target_id is None
                or self.source == "playground"
                and self.target_id == NOTE_HISTORY_TARGET
            )
            and (
                type(self.target_id) is not str
                or not 1 <= len(self.target_id) <= 64
                or any(not (c.isascii() and (c.isalnum() or c in "_-")) for c in self.target_id)
            )
            or type(self.target_name) is not str
            or not 1 <= len(self.target_name) <= 80
            or not self.target_name.strip()
            or self.target_name != self.target_name.strip()
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in self.target_name)
            or type(self.source) is not str
            or self.source not in ("physical", "playground", "observed", "unknown")
        ):
            raise HistoryError("invalid_history_record")
        try:
            if not 1 <= len(self.target_name.encode("utf-16-le")) // 2 <= 80:
                raise ValueError()
            if type(self.published_utc) is not str or len(self.published_utc) > 40:
                raise ValueError()
            instant = datetime.fromisoformat(self.published_utc)
            canonical = instant.astimezone(UTC).isoformat().replace("+00:00", "Z")
            seven = (
                self.published_utc[:-2] + "Z"
                if len(self.published_utc.partition(".")[2]) == 8
                else ""
            )
            precise = (
                instant.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
            )
            if self.published_utc != canonical and (not seven or seven != precise):
                raise ValueError()
            if instant.utcoffset() is None or not self.published_utc.endswith("Z"):
                raise ValueError()
        except ValueError:
            raise HistoryError("invalid_history_record") from None


@dataclass(frozen=True, slots=True, repr=False)
class HistoryRecord:
    """Immutable submitted message captured once by its publication owner."""

    summary: HistorySummary
    message: LogicalMessage | NoteMessage
    actor_id: str | None = field(default=None, compare=False)
    saver: tuple[str, str] | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        if self.actor_id is not None and (
            type(self.actor_id) is not str
            or not 1 <= len(self.actor_id) <= 128
            or not all(c.isascii() and (c.isalnum() or c in "_-") for c in self.actor_id)
        ):
            raise HistoryError("invalid_history_record")
        if type(self.summary) is not HistorySummary or type(self.message) is not (
            NoteMessage
            if self.summary.target_id == NOTE_HISTORY_TARGET or self.summary.product == "Note"
            else LogicalMessage
        ):
            raise HistoryError("invalid_history_record")
