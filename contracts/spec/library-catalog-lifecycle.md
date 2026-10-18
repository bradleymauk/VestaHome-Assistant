# Bundled Library replacement lifecycle: admitted behavior subset

HA-003 / BACK-060 use graphic-catalog.md's immutable originals and explicit
identities. This subset captures existing Windows behavior for first/repeated
replacement, rename-away, deletion/recovery and restore original. It is not a SQL
schema, sync envelope, catalog migration or complete category/order admission.
The authoritative catalog manifest remains unchanged by every operation here.

## Reserved names and replacement identity

All original names are reserved across categories for their device family, even
when hidden or removed from Deleted. Ordinary create/rename cannot claim one.
Save matching an original always requires explicit review and confirmation;
hidden/purged is not permission to create an unrelated same-named user item.
Cancel changes no Library content, identity, link or visibility.

With no existing replacement, confirmation creates a distinct user ID linked to
the stable original ID. Use the original's canonical name and current category/
carousel slot, not the category selected for an unrelated new save. The original
becomes hidden and recoverable in Deleted, even if previously purged. Its complete
installed payload is never copied into a mutable original record or overwritten.

With an active replacement, Save previews that user's current payload, not the
installed original. Confirmation retains user identity/name/category/order and
atomically archives its prior complete payload under a fresh recoverable user ID.
The backup retains its previous capture metadata and category snapshot; it is
not another replacement link. The active replacement receives the new capture
metadata. Repeated saves cannot create multiple replacement targets.

Confirmations must bind original identity/catalog revision, relevant overlay and
target user revision, placement and the captured draft. A changed target or link
requires refreshed review. HA's eventual transactional owner additionally proves
rollback, generation/receipt fencing and lost-reply reconciliation; the vectors
below do not prove those persistence guarantees. Existing user-name collisions on
first catalog activation still require explicit reconciliation. Windows' legacy
duplicate-consolidation path is not authorization for automatic HA migration.

## Rename, delete, recover and restore original

Renaming a replacement away from its reserved original name detaches its link and
reveals the original atomically, preserving the user ID/content/category/order.
Renaming to a different reserved catalog name is rejected. A spelling-only rename
that still matches the same original under the frozen comparison keeps its link.

Deleting a linked replacement archives the user record under the same ID and
retains its association; it does not implicitly reveal the original. Recovery or
the bounded Library undo can restore that same linked identity and reserved name
if no newer active target conflicts and the original is still hidden. No second
visible item under a reserved name may be introduced. Once detached, a recovered
backup is an ordinary user item and uses the collision-safe restored suffix.

Restore original is an explicit revert: reveal the original, detach its link and
archive the active replacement in one change. An already-deleted replacement
remains recoverable without another archive copy. Subsequent user recovery keeps
its ID/content but allocates ` (restored N)` against both active user names and
every reserved original name. Never overwrite a newer item. Gaps and UTF-16 scalar
boundaries follow library.md's existing recovery rule.

Purging a deleted replacement removes its payload, invalidates stale user undo
and removes its association, while leaving the original hidden. Purging a hidden
original removes it from ordinary Deleted presentation, not from the package or
reserved namespace. A later explicitly confirmed replacement may make the
original recoverable again. These are local visibility/removal overlays, never
deletion or reallocation of an installed catalog identity.

## Trace notation and evidence boundary

test-vectors/library-catalog-lifecycle-v1.json contains independently authored
Candle traces. Each starts from an empty user collection and the installed catalog.
Aliases identify generated user IDs; a backup alias binds only a newly archived
payload. `color` changes the Playground's first logical cell before Save; all
other cells remain governed by the existing complete draft. `previewCell` asserts
the reviewed existing board's first cell. Expected active/deleted arrays contain
alias, name and that first logical cell; they are unordered state assertions, not
an ordering contract. The consumer also compares complete retained payloads by
alias, not only the asserted first cell.

Original states are visible, recoverable (hidden/in Deleted), or purged (hidden/
not in Deleted). `link` is the associated user alias or null, including a deleted
linked replacement. Save aliases cannot be reused for different user identities.
The .NET consumer drives actual Playground/Library commands, not a fixture-only
state reducer. An independent HA consumer is required before runtime adoption;
data import alone does not establish lifecycle parity.

Category deletion/recreation with originals, moved/renamed original overlays,
combined counts/paging, drag ranks and catalog revision migration remain separate
admission work. Nothing here reads/sends a device, changes Current or executes a
template/schedule. The explicit Library-to-Playground transfer remains separate.
