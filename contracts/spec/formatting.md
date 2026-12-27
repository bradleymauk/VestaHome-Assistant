# Formatting Contract

Both implementations must consume `test-vectors/playground-v1.json`, compare
complete logical messages and round-trip them through portable JSON. Shared
negative JSON vectors must also be consumed independently. The .NET harness reads
the authoritative files directly; HA authenticates committed snapshots rather
than loading .NET code. Repository Issues track SPEC-006 delivery and remaining
installed/hardware acceptance; this contract does not maintain a second backlog.
The same source file includes typed text failures and ordered source-replacement
warnings. The direct .NET consumer checks stable error codes, nullable UTF-16
source positions and complete success messages; community exception types alone
never establish compatibility with that error contract.

- Board dimensions are 6 rows × 22 columns.
- Support word-aware wrapping and explicit line breaks.
- Horizontal alignment: Left, Center, Right.
- Vertical alignment: Top, Center, Bottom.
- Unsupported character behavior is configurable: AutoReplace or Reject.
- AutoReplace must report warnings describing replacements.
- Reject must return structured source-aware errors.
- Overflow is always an error. Never silently truncate.
- Formatting produces a logical `VestaboardMessage`; consumers do not use native codes.

## Plain-text baseline

- Lowercase letters normalize to uppercase without a warning.
- `*` and `°` both produce the logical Degree value in plain text and direct
  bit editing; the board renders its configured Heart or Degree variant.
- In direct bit editing, Shift+H produces logical Heart on Heart-configured
  Flagship boards and on Note/Note Array. Degree-configured Flagship retains H.
  See `special-bit.md`; portable layouts retain their original logical values.
- CRLF and CR normalize to LF. LF creates an explicit row boundary.
- Tabs normalize to spaces. Leading and trailing whitespace on each explicit
  line is removed.
- Wrapping prefers the last space that fits in a 22-bit row. An unbroken word
  longer than 22 characters is split at 22 characters; content is never
  discarded.
- More than six resulting rows produces `text_overflow`; no partial message is
  returned.
- Horizontal alignment is applied independently to each resulting row.
- Vertical alignment positions the complete set of resulting rows within the
  six-row message. Center alignment uses the upper position when the remaining
  space is odd.
- `AutoReplace` replaces each unsupported Unicode scalar with `?` and returns a
  warning containing its UTF-16 source index and source text.
- `Reject` produces `unsupported_character` with its UTF-16 source index.
- Plain text produces letters, numbers, punctuation, and blanks. Color values
  are selected through visual editing or structured inputs such as VBML.

## Portable logical JSON

- Version 1 requires explicit `version`, `rows`, `columns`, and `bits` members,
  with exactly six arrays of 22 logical `VestaboardBitValue` names, and follows
  `message.schema.json`. Missing metadata never receives an implicit default.
- Logical names are exact ordinal enum names. They are case-sensitive and cannot
  be numeric, combined, padded or otherwise normalized. Native character codes
  are never accepted or serialized.
- Null/unknown names, dimensions, versions, duplicate/unknown properties,
  malformed rows, and malformed JSON are rejected rather than repaired or truncated.
