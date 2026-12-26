"""Independent shared color-field math; no HA, SQL, entropy or provider access."""

from .graphic_catalog import COLORS
from .message import NOTE_COLUMNS, NOTE_ROWS, LogicalMessage, NoteMessage
from .values import COLUMNS, ROWS

_MODULUS = 2147483647
_RANDOM_COLORS = tuple(color for color in COLORS if color != "Black")


class ColorPatternError(ValueError):
    """Payload-free rejection of an input outside the admitted pattern subset."""

    code = "invalid_color_pattern"

    def __init__(self):
        super().__init__(self.code)


def _signed(value):
    return (value + 2**31) % 2**32 - 2**31


class _Stream:
    def __init__(self, seed):
        self.values = [0] * 56
        previous = 161803398 - (_MODULUS if seed == -(2**31) else abs(seed))
        self.values[55], following = previous, 1
        for index in range(1, 55):
            slot = (21 * index) % 55
            self.values[slot] = following
            following = _signed(previous - following)
            if following < 0:
                following += _MODULUS
            previous = self.values[slot]
        for _pass in range(4):
            for slot in range(1, 56):
                value = _signed(self.values[slot] - self.values[1 + (slot + 30) % 55])
                self.values[slot] = value + _MODULUS if value < 0 else value
        self.left, self.right = 0, 21

    def sample(self):
        self.left, self.right = self.left % 55 + 1, self.right % 55 + 1
        value = _signed(self.values[self.left] - self.values[self.right])
        if value == _MODULUS:
            value -= 1
        if value < 0:
            value += _MODULUS
        self.values[self.left] = value
        return value * (1.0 / _MODULUS)


def create_color_pattern(color, random_colors, density, seed, *, product="Flagship"):
    """Return a complete product-sized frame for one seed and finite density."""
    if (
        type(color) is not str
        or color not in COLORS
        or type(random_colors) is not bool
        or type(density) not in (int, float)
        or not 0 <= density <= 1
        or type(seed) is not int
        or not -(2**31) <= seed < 2**31
        or product not in ("Flagship", "Note")
    ):
        raise ColorPatternError()
    placement, paint = _Stream(seed), _Stream(_signed(seed ^ 0x9E3779B9))
    row_count, column_count = (NOTE_ROWS, NOTE_COLUMNS) if product == "Note" else (ROWS, COLUMNS)
    rows = []
    for _row in range(row_count):
        cells = []
        for _column in range(column_count):
            if placement.sample() < density:
                cells.append(
                    _RANDOM_COLORS[int(paint.sample() * len(_RANDOM_COLORS))]
                    if random_colors
                    else color
                )
            else:
                cells.append("Blank")
        rows.append(cells)
    return NoteMessage(rows) if product == "Note" else LogicalMessage(rows)
