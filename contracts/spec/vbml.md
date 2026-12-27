# VBML Contract

Status: verified Flagship v1 baseline against current official documentation,
the official compose endpoint, and reviewed official package source through
2026-10-07, with single Note dimensions and Heart behavior verified against
the official documentation on 2026-12-04. Other board layouts require their
own evidence before adoption.

## Local compiler baseline

The .NET Core implementation compiles the five endpoint fixtures plus reviewed
justified-layout and failure cases to logical `VestaboardMessage` values without
network access. Both apps support root props and product-specific dimensions
through their shared VBML compiler; component templates
and raw-character precedence; documented native-code literals translated behind
Core; component width/height; horizontal row-flow component regions; absolute x/y
positioning; word-aware wrapping; left/right/center/justified horizontal layout;
and top/bottom/center/justified vertical layout. Horizontal `justified` gives
every wrapped row the common inset derived from the longest row. Vertical
`justified` uses the official lower-half bias when unused height is odd.
Malformed JSON and shapes, non-string props, invalid scalar types, missing
props, invalid codes, bounds, dimensions, and overflow produce stable structured
errors with JSON paths. Raw grids and template content never crop silently;
overflow is always an error for either product.

Relative components flow left to right. A component starts a new row when its
width would exceed the selected board's width; the next row starts after the
tallest component in the preceding row. Using the tallest height is a strict,
non-overlapping extension of the official implementation for mixed-height rows;
the official examples use equal heights within each row. Absolute components
do not advance the flow cursor and render after relative components, so they
overlay relative content regardless of their position in the source array.
Later absolute components replace earlier absolute content where they overlap.
All bounds and overflow remain strict errors rather than the official package's
permissive cropping behavior.

VBML is a first-class v1 input format. Implementation must follow the current published Vestaboard VBML specification rather than inventing incompatible syntax.

Required outcomes:
- VBML compiles to a logical frame for the selected board product.
- Colors are supported.
- Errors are structured and source-aware where practical.
- Native Vestaboard API codes are not exposed to consumers.

## Verified official shape

- A payload contains one or more `components` and may contain root `props` and
  root `style`.
- Root `style.height` and `style.width` select output dimensions. Vestaboard
  Flagship uses 6 rows by 22 columns and may omit its root sizing. Note must
  declare exactly 3 rows by 15 columns. A source cannot select a different
  product than the active draft.
- Note VBML interprets Heart emoji and the degree sign as logical Heart. Its
  numeric code 62 means Heart in both inline literals and raw arrays. Flagship
  retains its Degree mapping.
- A component supplies `template` or `rawCharacters`. When both are supplied,
  `rawCharacters` overrides `template`.
- Props use `{{propName}}` syntax and are injected before formatting and before
  decoding character-code literals.
- A template may contain ordinary supported characters, explicit newlines,
  dynamic props, and official `{number}` character-code literals. Lowercase
  ordinary text is converted to uppercase.
- Component style supports `height`, `width`, `absolutePosition.x`, and
  `absolutePosition.y`.
- Non-absolute components flow horizontally and wrap to the next available row
  when the next component does not fit the remaining width.
- Absolute components are excluded from relative flow and overlay the completed
  relative layout in source order.
- Horizontal `justify` supports `left`, `right`, `center`, and `justified`.
- Vertical `align` supports `top`, `bottom`, `center`, and `justified`.
- The official compose service returns an array of arrays of native character
  codes. Native codes remain an internal translation/reference concern in this
  repository; .NET and Home Assistant public logical APIs do not require them.

## Deterministic rejection baseline

Duplicate JSON members at any depth, including escaped equivalent member names,
are rejected as `vbml_json` with path `$`, never last-wins selection or an untyped
dictionary exception. Shared `test-vectors/composition-invalid-v1.json` requires
typed failure codes and the declared JSON paths for structural/shape failures,
invalid numeric/code values, bounds and overflow. Style scalar type validation
precedes wrapped-content overflow; unsupported template characters are decoded
before layout. A malformed JSON case without expectedPath does not freeze the
platform parser's lexical error path. These synthetic tests do not use a board
or official service and do not claim every malformed-input priority is covered.

## Reviewed reference fixtures

Five non-secret endpoint cases are reviewed under `tools/protocol-reference/` for
default text, centered multiline text, dynamic props containing code literals,
multiple independently sized components, and raw-character precedence with
absolute positioning. Normal builds validate these fixtures offline. The
explicit protocol-reference workflow compares them with the current official
service and produces candidate evidence without modifying fixtures.

The Core suite also freezes official-package-compatible horizontal and vertical
`justified` behavior and repository-specific strict failures for malformed
shapes, invalid codes, and overflow. These failure rules intentionally improve
on permissive reference-package cropping: this repository's formatting contract
requires overflow to fail rather than truncate.

These native-code fixtures are validation evidence, not the final shared
logical vectors. After `bit-values.json` is fully verified, equivalent logical
vectors must be added to `spec/test-vectors/` for both implementations.

## Sources

- [Official Vestaboard Note VBML dimensions and Heart mapping](https://docs.vestaboard.com/docs/vbml/#vestaboard-note),
  retrieved 2026-12-04.
- Official VBML specification, retrieved 2026-09-25:
  <https://docs.vestaboard.com/docs/vbml/introduction/>
- Official VBML playground, retrieved 2026-09-25:
  <https://docs.vestaboard.com/docs/vbml/playground/>
- Official compose endpoint, observed 2026-09-25:
  <https://cloud.vestaboard.com/vbml/compose>
- Official `@vestaboard/vbml` package 1.3.5, registry metadata retrieved
  2026-09-25: <https://www.npmjs.com/package/@vestaboard/vbml>. The package is
  pinned as reference metadata in `tools/protocol-reference/`, but is not a
  shipped or build dependency: this solution has no JavaScript runtime need,
  the official compose endpoint already supplies the maintenance oracle, and
  the package publishes the ambiguous license value `GNU` rather than a
  precise SPDX identifier and its inspected archive contains no license file.
  Rechecked 2026-10-15: package integrity matches the pin, while the ambiguous
  identifier and missing license file remain unchanged. The source repository's
  separate `python/LICENSE` is not treated as licensing the JavaScript archive.
  See `tools/protocol-reference/SOURCE_REVIEW.md` for the review boundary.
- Official `Vestaboard/vbml` source at commit `75d27ee`, inspected without
  execution on 2026-10-07 for layout, wrapping, absolute-overlay ordering, and
  published test behavior:
  <https://github.com/Vestaboard/vbml/tree/75d27ee>.
