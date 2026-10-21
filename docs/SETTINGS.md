# HA Settings sections and ownership

HA-003 / SPEC-006 uses WPF as the applicable navigation/wording reference:
Boards, Categories, Application, Diagnostics, About. The retained Scheduling
notice is separate deferred-review information, not an implemented Quiet Hours
settings page. Quiet Hours will occupy its WPF position only after that review.
AI, Templates and Workbench are not enabled by Settings navigation.

## Categories

`category-settings-panel.js` presents the existing Library client, naming rules,
metadata pages, mutation receipts and permanent store. It does not create another
client, browser category cache, database, schema or backend command. All catalog
categories are included, not just the Saved projection. Pages contain at most
32 category summaries with active/deleted board counts; no board payloads load.

Add uses a titled, label-free popup matching the WPF heading and action text.
Rename replaces the name in its existing row; Save/Enter explicitly commits and
Cancel/Escape discards only that unsaved edit. Category actions save individually,
as they do in Library; closing Settings does not undo already committed actions.
Removal always presents Keep items/Delete items/Cancel first. Its revision and
generation are captured from that reviewed row. Keep moves active boards to
Saved; Delete archives them. Existing deleted boards are unchanged. Category
actions include bundled graphics and saved boards, not deferred Templates.

Up/Down and drag/drop use the existing complete coherent order reader and its
5,000-identity request budget, never a visible-page-only permutation. This is
not a Library capacity cap. Saved is protected from rename/removal/movement and
must remain last. Changes are visible to subsequent Library/Save-board reads.

The panel shares Library admission and its one unresolved operation. Stale
generations/revisions fail without overwriting concurrent edits. Unknown outcomes
block fresh mutations. Check original outcome is read-only; Retry original action
is explicit and retains the original descriptor/token. There is no automatic
replay. A non-category pending operation must be resolved in Library. Closing,
changing sections or replacing the connection fences late UI adoption without
abandoning the shared client's retained operation. Nothing publishes a board.

## Diagnostics

`settings-information.js` displays an explicit allowlist of fixed session status
labels: command connection, Current subscription, read/stale/publication/readback/
History capture state, Library admission/pending operation and whether Board
settings metadata was read in this session. It never reads a message payload,
draft, name, address, key, raw exception, log file or production file path.

Refresh requests only the existing administrator Library status command. It does
not initialize/retry/migrate storage, read/publish a physical board, change polling
or export anything. Busy owners are not queued. Late replies after dismissal,
navigation or connection replacement cannot adopt. Errors use fixed text. This
is session status, not a full HA health report, log viewer or support bundle.
The existing native integration-configuration link remains the HA management path.

## About and shared resource provenance

About uses the actual frontend package manifest version, clearly identified as
such rather than claiming that another loaded backend has the same version.
Distribution remains Development build; HACS release/update checks are not
claimed. README/issues use the reviewed HA manifest URLs. Support is an explicit
mailto link without attached data; the official Vestaboard link and disclaimer
match WPF. Unpublished privacy/release-note destinations remain non-clickable text.
External links use `noopener noreferrer` and never open automatically.

`tools/import_contracts.py` authenticates complete WPF AppText.About.cs,
AppText.Diagnostics.cs and AppLinks.cs blobs at the unchanged pinned revision
16718752a263b2350880132ae1b265f7d342502f. `contracts.lock.json` records their SHA-256
hashes. Only reviewed plain labels and literal official HTTPS/support links are
generated; C# is never executed. Windows log/autosave/update/channel behavior and
AI links are not imported as HA functionality. The generated settings-resources.js
also checks exact HA manifest URLs and version shape; generated drift fails the
offline gate. Changing those URLs requires deliberate review, not runtime input.

Application and Board settings retain their separate explicit Save/Cancel owners;
see FRONTEND.md and BOARD_SETTINGS.md. Cross-app delivery remains gated sync work.
Offline tests and disposable review do not replace installed HA/auth/browser,
computed layout, keyboard/focus, assistive technology, Green or physical acceptance.
