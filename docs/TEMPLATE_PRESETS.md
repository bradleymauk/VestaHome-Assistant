# Desktop starter Templates (HA-003)

The owner approved a bounded preset/parameter Library tab on 2026-10-19. AI,
Advanced Workbench, source/JSON/data editors and external data retrieval remain
deferred. This is a product component, not a second review/demo interface.

## WPF baseline and approved extension

The four WPF starters are Warm welcome, Birthday greeting, Meeting reminder and
Be right back. IDs, names, categories, descriptions and default text match the
authenticated PlaygroundAssetCatalog/AppText source at the existing 16718752
baseline. The importer now includes that source file as inert test evidence and
generates the matching Templates labels. Runtime never reads or executes C#.
Independent tests author expected logical cells for all four default boards.

WPF's starter gallery currently provides fixed logical boards; it does not edit
parameters there. HA's approved extension exposes only Heading and Message, each
one line of at most 80 UTF-16 units. Inputs cannot contain control characters or
unpaired surrogates. Substitutions are never rescanned as template syntax. The
existing formatter centers both axes, uses AutoReplace and rejects overflow
without returning a partial board. WPF's return-prompt underscores consequently
preview as question marks, with an explicit replacement notice.

Fields remain transient. Changing either clears preview admission and disables
use in playground until Preview/Enter successfully validates the exact current
snapshot. List Up/Down, Home/End and Page Up/Down select one starter. A transfer
revalidates the preset/store/generation/parameters and unchanged editor revision
and target session, then performs one undoable Playground edit. It never publishes,
changes observed Current, saves an item or executes a schedule. Existing Save
can subsequently save the rendered board as an ordinary real Library item.

## Durable lifecycle boundary

`templates.sqlite3` is a separate metadata-only store in the same private domain
directory. It does not alter, migrate or replace Library or History schemas.
Browsing/default previews do not create a file. Enable template recovery is an
explicit first-use action. Existing, corrupt, foreign, future or interrupted
first-use files are never reset or replaced automatically.

Four fixed IDs have revision/hidden/purged overlays, plus a store identity,
generation and at most 256 receipts. No parameter text, user board, source, key
or remote content is persisted. Every hide/restore/purge is generation- and
store-fenced and transactional; batches name only existing starter identities.
Lost replies retain one original request ID/descriptor. Explicit Check original
outcome resends only that descriptor. Matching receipts return their original
generation without another mutation; evicted receipts remain stale, not replayable.

Delete hides the starter and selects the next available one. Deleted has a named
Templates recovery group with per-row restore/permanent delete and restore all
templates through the shared Restore all bundled review. Purge has a named
Cancel-first confirmation and cannot restore a
purged starter through the Library. Cancel, preview and restoration cannot
change the Playground. The named template group now shares the exact Deleted
selection set with current-page boards. A mixed Restore/Delete selected review
uses [one cross-store transaction](MIXED_LIBRARY_RECOVERY.md), not two standalone
actions. Template-only batches retain the original template receipt. Restore all
bundled now reviews both fixed registries globally, excluding user-saved Deleted
rows, without creating an uninitialized template store. Full WPF parity and
installation/backup acceptance are not implied.

The main Library worker owns all template SQL and rendering, without a second
executor or waiting queue. Cancellation cannot release an active worker; shutdown
drains it. Standalone sidecar faults are reported independently and do not mark Library
storage failed. Semantic reads are read-only. Only SQLite's specific read-only
rollback error permits one existing-file recovery attempt after validating the
owned SQLite header/application ID/schema version; the validator itself remains
read-only. No arbitrary file repair, journal deletion or fallback is provided.

## Authentication and review

Admin-only `vestahome/templates` accepts one bounded strict JSON request through
the same request-lease/connection/revocation/shutdown checks used by Library and
History. Commands are status, initialize, preview, the three exact lifecycle
operations and strict mixed prepare/execute/reconcile. Parameters never become
HA entity state, service events or logs.
HA/browser/debug/host capture remains outside the integration's guarantee.

The loopback review routes this command to the same product wire/store on its
single owned worker, with the existing origin/capability gate and disposable
directory. Static hosting alone cannot supply this backend. Current/Publish
remain explicit synthetic host fixtures and no live HA is involved.

Offline tests cover default provenance, every logical cell, bounded parameters,
safe substitution, overflow, malformed requests, transaction rollback, original
receipts, process exits before/after COMMIT, partial initialization, worker
cancellation/drain, codec/session fences and undoable transfer. Actual Linux
HA/auth/browser cases are authored separately; TODO.md owns current execution
evidence and remaining installed/browser/accessibility acceptance. These checks
do not establish hardware or physical power-loss behavior.
