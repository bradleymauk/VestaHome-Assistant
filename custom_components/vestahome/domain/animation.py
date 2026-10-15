"""Pure logical Flagship preview planning, independent of UI and transport."""

import random
from dataclasses import dataclass

from .message import LogicalMessage
from .values import LOGICAL_VALUES

DEFAULT_FLAP_TICKS = 180_000
MAX_TICKS = 2**63 - 1
MAX_TARGET_FRAMES = 132
MAX_FLAP_CHANGES = 132 * 64 * 4
_ORDER = tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ") + (
    "ExclamationMark",
    "At",
    "Pound",
    "Dollar",
    "Ampersand",
    "Semicolon",
    "LeftParenthesis",
    "RightParenthesis",
    "Hyphen",
    "Plus",
    "Equal",
    "Colon",
    "SingleQuote",
    "DoubleQuote",
    "Percent",
    "Comma",
    "Period",
    "QuestionMark",
    "Degree",
    "Slash",
    "One",
    "Two",
    "Three",
    "Four",
    "Five",
    "Six",
    "Seven",
    "Eight",
    "Nine",
    "Zero",
    "Black",
    "White",
    "Red",
    "Orange",
    "Yellow",
    "Green",
    "Blue",
    "Violet",
)


class AnimationError(ValueError):
    """Payload-free validation failure for local animation planning."""

    def __init__(self, code="animation_input"):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True, repr=False)
class AnimationFrame:
    """Cumulative immutable state, delayed by exact 100-nanosecond ticks."""

    delay_ticks: int
    message: LogicalMessage


def _ticks(value, *, positive=False):
    if type(value) is not int or value < int(positive) or value > MAX_TICKS:
        raise AnimationError("animation_timing")


def forward_sequence(source: str, target: str, appearance: str = "Black") -> tuple[str, ...]:
    """Use the frozen preview flap order, never native API numeric ordering."""
    if (
        appearance not in ("Black", "White")
        or type(source) is not str
        or type(target) is not str
        or source not in LOGICAL_VALUES
        or target not in LOGICAL_VALUES
    ):
        raise AnimationError()
    aliases = {
        "Blank": appearance,
        "Filled": "Black" if appearance == "White" else "White",
        "Heart": "Degree",
    }
    start, end = (
        _ORDER.index(aliases.get(source, source)),
        _ORDER.index(aliases.get(target, target)),
    )
    if start == end:
        return (target,)
    count = (end - start) % len(_ORDER)
    return tuple(
        _ORDER[(start + step) % len(_ORDER)] if step < count else target
        for step in range(1, count + 1)
    )


def transition_frames(
    source: LogicalMessage, target: LogicalMessage, strategy: str, step_size: int = 1
) -> tuple[LogicalMessage, ...]:
    """Cumulative group targets; random has invariant, not exact-order parity."""
    if (
        not isinstance(source, LogicalMessage)
        or not isinstance(target, LogicalMessage)
        or type(step_size) is not int
        or step_size < 1
    ):
        raise AnimationError()
    columns = [[(row, column) for row in range(6)] for column in range(22)]
    if strategy == "column":
        steps = columns
    elif strategy == "reverse-column":
        steps = list(reversed(columns))
    elif strategy == "edges-to-center":
        steps = [columns[offset] + columns[21 - offset] for offset in range(11)]
    elif strategy == "row":
        steps = [[(row, column) for column in range(22)] for row in range(6)]
    elif strategy == "diagonal":
        steps = [
            [(row, diagonal - row) for row in range(6) if 0 <= diagonal - row < 22]
            for diagonal in range(27)
        ]
    elif strategy == "random":
        cells = [(row, column) for row in range(6) for column in range(22)]
        random.shuffle(cells)
        steps = [[cell] for cell in cells]
    else:
        raise AnimationError("animation_strategy")
    bits = [list(row) for row in source.bits]
    frames = []
    for offset in range(0, len(steps), step_size):
        for step in steps[offset : offset + step_size]:
            for row, column in step:
                bits[row][column] = target.bits[row][column]
        frames.append(LogicalMessage(bits))
    return tuple(frames)


def plan_timeline(
    source: LogicalMessage,
    targets: tuple[LogicalMessage, ...],
    *,
    appearance: str = "Black",
    group_ticks: int = 0,
    flap_ticks: int = DEFAULT_FLAP_TICKS,
) -> tuple[AnimationFrame, ...]:
    """Queue repeat rotations per Bit while independent Bits advance in parallel."""
    _ticks(group_ticks)
    _ticks(flap_ticks, positive=True)
    if (
        not isinstance(source, LogicalMessage)
        or type(targets) not in (tuple, list)
        or len(targets) > MAX_TARGET_FRAMES
        or any(not isinstance(target, LogicalMessage) for target in targets)
        or appearance not in ("Black", "White")
    ):
        raise AnimationError()
    changes, available = {}, [0] * 132
    previous, total = source, 0
    for group, target in enumerate(targets):
        group_time = group_ticks * group
        _ticks(group_time)
        for index in range(132):
            row, column = divmod(index, 22)
            if previous.bits[row][column] == target.bits[row][column]:
                continue
            time = max(group_time, available[index])
            sequence = forward_sequence(
                previous.bits[row][column], target.bits[row][column], appearance
            )
            total += len(sequence)
            if total > MAX_FLAP_CHANGES:
                raise AnimationError("animation_budget")
            for value in sequence:
                time += flap_ticks
                _ticks(time)
                changes.setdefault(time, []).append((row, column, value))
            available[index] = time
        previous = target
    bits, frames, previous_time = [list(row) for row in source.bits], [], 0
    for time, values in sorted(changes.items()):
        for row, column, value in values:
            bits[row][column] = value
        frames.append(AnimationFrame(time - previous_time, LogicalMessage(bits)))
        previous_time = time
    return tuple(frames)
