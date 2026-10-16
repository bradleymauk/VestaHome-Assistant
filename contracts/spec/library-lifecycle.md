# User Library lifecycle: local reference semantics

HA-003 admits this user-saved reference behavior before its private persistent
adapter. Naming and the protected Saved identity are owned by `library.md` and
its frozen data. This is not a SQL schema, an HA command envelope, sync protocol,
catalog admission or evidence that Windows implements every rule below. Existing
Windows recovery-name consumers remain valid; complete category/order parity
requires an actual Windows consumer before it can be claimed.

## Records and command admission

- Categories use canonical nonempty UUIDs, display names and positive revisions.
  Their sequence is collection-owned; order changes do not rename their records.
  Saved is always present, last, and cannot be renamed or deleted.
- Items retain UUID, device family, display name, category UUID, immutable complete
  logical message, UTC capture metadata, local rank, revision and active/Deleted
  state. Deleted items also retain deletion UTC and the category label observed
  when archived. Labels are snapshots, never substitutes for identity references.
- Purge removes the board/recovery payload but retains a minimal identity/revision
  marker. Removed-category identity/name/position metadata is retained separately
  for recovery and cannot be reallocated to a new object. These are local records,
  not a tombstone feed or retention policy.
- A mutation validates the expected object revision. Category removal and ordering
  additionally validate a captured collection generation: membership/order changes
  require a refreshed confirmation, even if the category name did not change.
  Revisions/generations are integers, never booleans or implicitly coerced values.
- A changed command advances the collection generation once. An exact no-op does
  not change revisions, generation, timestamps or rank. A stale/invalid command
  changes none of the collection. Atomicity includes every category/item reference.

## Category deletion and recovery

New categories are inserted immediately before Saved. Rename preserves category
identity/sequence and all item references, including Deleted references. It rejects
a name matching another active category under the frozen Library comparison rule.
Already-archived label snapshots remain unchanged when a category is renamed.

Empty category removal needs no item-disposition confirmation. Nonempty removal
requires an explicit choice: keep active items by moving them to Saved, or archive
all active items in Deleted. Never infer that choice. One captured generation
fences the entire group. Keep preserves each item's identity, payload, capture and
rank, advancing its revision for the reference change. Archive preserves its
category identity and records the same deletion UTC and current category label for
the whole group. Already-Deleted items are not moved or archived again.

Restoring an item retains its original ID, payload, capture and local rank. If its
category remains active, use that identity's current name. If it was removed,
recreate the original category identity with an advanced revision. Reuse its
previous position where possible, clamped before protected Saved. If another
category now owns the old name, allocate a distinct bounded ` (restored N)` label
using the existing recovery-name rule. Never merge unrelated category identities.
Subsequent restores reuse the recreated identity without recreating it again.

Recreating a category and restoring its item is one mutation, not two successful
partial operations. Failure in item-name allocation cannot leave a newly visible
empty category. A missing category with no valid retained identity metadata is an
error, not permission to silently attach to Saved or a same-named category.

## Local ordering and payload lifecycle

Category reorder supplies every active category ID exactly once, with Saved last.
An omission, duplicate, unknown identity or stale generation changes nothing.
Item reorder similarly supplies every active item in the selected category once;
Deleted items and other categories cannot enter that sequence implicitly. Move
and reorder are separate explicit operations. Orders/ranks remain local metadata,
not timestamps, names, array indexes used as identities or proposed sync ranks.

The initial HA memory reference gives an explicitly reordered category fresh
descending ranks in the flat Saved view, advancing those item revisions. Other
categories keep their mutual order. New items receive the newest rank. Overwrite,
rename and move retain rank. Delete/restore retains the old rank; a restored
overwrite backup may share its former target's rank, with UUID as deterministic
tie-break. A later explicit reorder assigns distinct ranks to that sequence.
This is not a promise to share SQL rank values between applications.

Overwrite validates the confirmed target revision and atomically retains a full
prior-payload Deleted copy under a fresh ID before replacing the target payload.
The target retains identity/name/category/rank and gets a new capture time and
revision. The recovery copy retains the previous capture metadata and snapshots
the category label at archive time. Rename/move/delete/restore/reorder never
recapture or modify board cells. Active-name collisions are checked across all
categories of the device family. Purged IDs cannot be resurrected by stale undo.

`test-vectors/library-categories-v1.json` contains synthetic local command traces
and independent expected category/item states. Aliases stand for generated stable
UUIDs (`saved` means the protected ID); they are test notation, not wire fields.
Each step array names an operation, object alias and its remaining arguments.
The Python reference consumer supplies current revisions/generation; separate
negative tests exercise stale, invalid, failed and no-op requests. These traces
do not establish persistence, migration, receipts, catalog or Windows parity.

The persistent adapter must preserve these outcomes transactionally and prove
rollback/reopen/cancellation/backup behavior independently. No Library operation
reads a board, sends a message, executes a template or changes observed Current.
