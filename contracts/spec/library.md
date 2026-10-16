# Library behavior: first shared naming subset

HA-003 adopts this bounded naming subset for the user-saved Library design.
It is not the content-sync protocol, a SQL schema, a bundled-catalog manifest or
evidence of implemented Windows/HA synchronization. Existing Windows behavior is
the compatibility baseline; neither runtime may silently substitute locale rules.

## Naming version 1

`library-naming-v1.json` freezes the trim code points, 80 UTF-16-unit name limit
and one-scalar ordinal-uppercase mappings. A pair contains Unicode scalar values,
not Vestaboard API codes. Well-formed Unicode names are trimmed at both ends;
interior spaces/spelling remain. The resulting name must contain 1–80 UTF-16 code
units. Supplementary characters occupy two units. No NFC/NFKC normalization,
accent folding, locale casing or multi-character expansion occurs.

For comparison, replace each scalar using the frozen mapping or itself and compare
the resulting Unicode strings exactly. Trim-only names fail validation. Empty
names, unpaired surrogate code units and non-string public inputs are rejected
before mutation. Request/resource limits are separate from this name-length rule.
The comparison key is derived/versioned metadata, never the display name.

The mappings were enumerated from invariant Rune uppercase candidates admitted by
StringComparison.OrdinalIgnoreCase, excluding pairs that comparer does not accept.
The .NET contract consumer verifies all Unicode scalars against the actual pinned
runtime, and checks frozen trim points against Char.IsWhiteSpace. A runtime change
that changes this baseline must fail review, not silently rewrite the table.
Python must not substitute str.casefold/upper or SQLite NOCASE for these mappings.

`test-vectors/library-naming-v1.json` contains independently authored expected
normalization, UTF-16 boundaries and comparison outcomes. It includes Turkish I,
long s, sharp s, Greek sigma, Deseret, precomposed/decomposed accents and whitespace
that is deliberately not trimmed. Consumers use the expectations directly.

## Library namespace and mutation requirements

`library-identities-v1.json` admits only the protected Saved category identity
from the existing candidate registry. It does not adopt the other catalog IDs,
sync revisions, collection epochs or protocol envelopes. New user categories and
saved items use nonempty canonical lowercase UUIDs independent of their names.

Active saved-board names share one namespace across all categories for each
device family. A category move cannot evade a name collision. Configured physical
board names have a separate owner and do not participate. New/renamed categories
share a collection-wide namespace, including protected Saved and admitted catalog
categories. Stable identities, not display names, own record/category references.

Duplicate Save requires explicit preview and confirmation of the existing ID and
revision; it never picks an arbitrary match. Overwrite retains the target identity,
category and order while atomically retaining the prior complete payload as a new
recoverable Deleted record. Rename rejects collisions. Recovery preserves the
restored ID and allocates an unused bounded ` (restored N)` suffix when necessary,
without overwriting the newer item or splitting a Unicode character.

`test-vectors/library-recovery-v1.json` admits recovery-name allocation independently
of storage and transport. Each name/expected value is an ordered array of
`[text, repetitionCount]` parts, concatenated without separators. Each occupied
entry uses the same notation. This keeps UTF-16 boundary cases countable without
deriving expected names from implementation. Compare against active names across
categories for the same device family, and select the first available positive
suffix; gaps are reused. Shorten the base by Unicode scalar boundary, not by
grapheme cluster; preserve complete scalars even when the result uses 79 rather
than all 80 units. A free original name is trimmed but receives no suffix.
Allocation must be rechecked atomically by the eventual persistent command owner.
These cases do not establish durable transaction or catalog-replacement parity.

`library-lifecycle.md` admits the user-only category/recovery/local-order reference
semantics and identifies the current HA-only trace consumer. It does not claim
complete Windows category parity or freeze transport/storage fields.

The exact lifecycle/command schema, catalog replacement links and identity registry
are still separate admission work. This naming subset does not adopt or extend
the unfinished content-sync schemas. No Library operation may read/send a device,
execute a template or publish as a side effect.
