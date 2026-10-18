# Catalog category/order reference extension

HA-003 extends library-lifecycle.md and library-catalog-lifecycle.md without
adopting a SQL schema or sync envelope. Originals remain immutable package data;
local metadata owns their assigned category, visibility and carousel placement.
Stable IDs, not category display names or array positions, own every reference.

The combined visible category contains each unhidden original and each active
user record once. A linked original is hidden while its replacement occupies its
slot. Category/item order edits supply an exact complete identity permutation,
fenced by collection generation. Hidden/Deleted, duplicate, foreign and missing
IDs cannot enter an item permutation. Saved is always present, protected and last.
An exact no-op changes no revision, rank, capture or generation. Explicit reorder
assigns fresh local ranks/revisions to that visible sequence; other categories
and hidden-original slots remain unchanged. Numeric ranks are not shared fields.

Moving an original changes only its category assignment. Moving a replacement
changes the user reference, not the original's retained assignment; restoring the
original reveals it in that original assignment. First replacement occupies the
original's current assigned category/custom slot. Later overwrite preserves the
user placement. Rename updates category metadata while retaining identity and
references, including Deleted references and frozen archived label snapshots.
Drag-to-new-category validates source revision/generation, name and new identity
before changing anything; category creation and the source move are one change.
Cancellation, invalid input, identity failure and stale source create neither half.

## Category removal

Count active users and visible originals before requesting disposition. A
nonempty category requires explicit keep/delete confirmation, fenced by category
revision and collection generation. Empty removal needs no disposition prompt.
One successful group mutation advances generation once, not once per member.

Keep moves active users to Saved without changing payload, capture or rank. It
also moves all assigned originals to Saved, including hidden/purged originals,
without changing their hidden/purged state. Already-Deleted users keep their old
category identity and snapshot. Empty removal follows this keep path, matching
Windows' current category-removal command. It does not implicitly restore content.

Delete hides currently visible originals and archives active users under their
existing IDs with one shared UTC deletion time and current category label. It
preserves every complete payload, prior capture/rank and replacement association.
Already-hidden/purged originals and already-Deleted users are not archived again.
Original assignments remain on the removed category for later recovery. Removed
category identity/revision/name/position metadata is retained; no ID is recycled.

## Recovery and admission boundary

HA's reference recreates a missing assigned category as part of restoring an
original, first replacement of an original, user recovery, or rename-away that
reveals an original. It retains the category ID, advances its revision and clamps
its former position before Saved. Reused names receive the frozen bounded restored
suffix; unrelated category IDs must not be merged. Missing retained metadata is
an error, never permission to attach silently to Saved. Validation/clock/identity
failure leaves category, payloads, links and visibility unchanged, including no
newly visible empty category. Restore-original archives an active replacement in
the same change; already-Deleted replacements are retained without duplication.

These identity-safe recovery requirements extend the existing HA user reference.
Complete Windows category identity/reused-name parity is not established here;
do not infer it from the limited observable Windows cases below. A Windows gap
must be recorded and handled separately, not used to weaken HA's no-data-loss rule.

test-vectors/library-catalog-categories-v1.json declares consumers per case. The
Windows consumer drives actual commands for custom-slot replacement/restore and
mixed keep/delete outcomes, comparing complete retained user boards. The Python
consumer additionally verifies identity-safe category recreation after name reuse.
Aliases are test notation for generated IDs, not portable record fields. Original
labels refer to the pinned registry; expected lists are unordered unless named
orderedNames. Cases must not be counted as complete cross-platform conformance.

The independent memory reference is not a runtime whole-collection cache.
Combined SQL pages/counts, schema admission/migration, receipts, crash/rollback
and isolated UI tests remain separate requirements before live installation.
No organization/recovery command publishes, schedules, reads a board or edits
Playground/Current. Public release, mobile and content sync remain separate.
