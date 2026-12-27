# Shared configurable color field, version 1

This contract defines the shared Color Field behavior for WPF and HA.
Generated previews
are separate complete logical boards; only explicit Save/Publish can persist or
publish them through their existing owners.

## Inputs and complete output

Flagship outputs six rows by 22 columns. Note outputs three rows by 15 columns.
Both traverse cells row first and consume the same seeded streams. All initially
unoccupied cells are logical Blank. Input color must be one of Red, Orange,
Yellow, Green, Blue, Violet, White, Black, in that order. An explicitly selected
Black occupies a cell. Blank follows the board finish. The selected color must
be valid even when random colors are enabled.
`randomColors` is a Boolean, density is a finite binary64 fraction in [0, 1], and
an explicit deterministic seed is a signed 32-bit integer. Future wire adapters
must reject malformed types, non-finite density, out-of-range values and unknown
members rather than coercing or clamping them.

There are independent placement and color streams. Placement uses the seed;
color uses signed-32-bit `seed XOR 0x9E3779B9`. Draw one placement sample for every
cell, including at density zero/one. Occupy the cell only when its sample is
strictly less than density. In solid mode assign the selected logical color and
consume no color sample. Random mode uses Red, Orange, Yellow, Green, Blue,
Violet and White in that order on both products and both board finishes.
Consume one color sample for each occupied cell and choose the zero-based index
`floor(sample * 7)`. No draw can select Black. Empty cells consume no
color sample. A fixed seed and density give the same occupancy in both modes.
Changing the selected solid color cannot change random-mode output. Density is a
probability threshold, not an exact requested count or rounded cell quota.

## Seeded stream, compatibility version 1

The stream matches the seeded compatibility generator used by the existing .NET
implementation. Define M=2147483647; all integer subtraction wraps signed 32-bit.
Use a 56-slot zeroed array A. Let x=161803398-abs(seed), substituting M for
abs(-2147483648). Set A[55]=x and y=1. For i=1..54, set j=(21*i)%55, A[j]=y,
y=x-y (add M if negative), then x=A[j]. For four passes, visit i=1..55: subtract
A[1+(i+30)%55] from A[i], adding M if negative. Start indices p=0 and q=21.
For each sample, advance both indices through 1..55 cyclically; subtract A[q]
from A[p]. Replace a result equal to M with M-1, add M if negative, store it in
A[p], and return result * (1.0/M) using binary64 arithmetic. Multiplication by
the binary64 reciprocal, rather than integer division, is intentional.

Reference inspected 2026-10-17: [.NET seeded compatibility implementation](https://raw.githubusercontent.com/dotnet/runtime/v10.0.0/src/libraries/System.Private.CoreLib/src/System/Random.CompatImpl.cs).
This is a mathematical description, not imported third-party source or a new
runtime dependency. The actual repository-pinned .NET runtime is checked by the
consumer tests; a future runtime mismatch requires review, never fixture rewrite.
No guarantee is made about `Random.Shared` algorithms or identical unseeded
sessions across installations.

## Desktop control behavior

Follow Windows' current placement:
Colors heading, random/solid mode and swatches, then Density with a 0–100 slider.
The solid picker offers Red, Orange, Yellow, Green, Blue, Violet and White
in that order for both products and both finishes. Black remains a valid
logical value for existing frames and explicit generator inputs. Neither
Black nor Blank appears in the Color Field picker.
The default is solid, 100 percent. Random mode hides swatches but retains the
selected solid color. Mode/color changes reuse the current seed and recompute
only the preview. An actual density change chooses a fresh session seed, then
recomputes; assigning the same value is a no-op. Tick frequency is ten, not a
requirement to snap or round to ten-percent increments. Convert percentage to
density by binary64 division by 100. Session seed/mode/density are not catalog
overlays, Saved content metadata or provider instructions. Explicit use in
playground loads the complete preview through the editor's undoable load action.

## Frozen cases and evidence boundary

`test-vectors/color-pattern-v1.json` uses a fixed logical-color legend and six
22-symbol rows per case, representing all 132 positions. The first 45 cells in
row-major order also define Note's three rows of 15. The palette lists all
eight valid solid inputs. Random results use only the seven eligible colors.
Seventeen cases cover empty/full/partial modes, ignored selected color in random
mode, zero/positive/negative/extreme seeds, sparse Black, fractional percentages,
near-one density and strict binary64 threshold equality/next-value behavior.
Expectations were independently calculated from the described stream and must
match the actual Windows generator in `ColorPatternContractTests`. No generator
or test rewrites the fixture. Python consumption, authenticated committed-source
import, worker/UI wiring and native browser verification remain distinct gates;
the existence of this contract does not establish HA delivery or full UX parity.
