# VestaHome Assistant work status

Parent roadmap: VestaHome RMAP-006 / HA-001–003 / SPEC-006. This file tracks only
Python delivery; VestaHome TODO.md owns cross-product priority and decisions.

## Owner scope and priority

- HA-001 upstream WebSocket heartbeat follow-up: owner explicitly backlogged
  remediation on 2026-10-18. Do not start an upstream patch/submission, dependency
  override or HA workaround. Retain the defect characterization and narrow test
  cleanup; this deferral does not resolve the deployment gate or authorize a live
  pilot exception. Revisit a compatible upstream fix and the documented strict
  verification when owner resumes this item.

- Owner deferred CI until November 2026 on 2026-10-18 because the account hold
  cannot be resolved earlier. Continue offline; do not dispatch/rerun hosted jobs
  or trigger them through pushes. Keep installed-browser evidence explicitly
  pending. No automatic restart date or billing change is authorized.

- HA AI is deferred until WPF AI is finished. Do not begin HA AI implementation
  or treat it as a prerequisite for the desktop catalog/Library pilot.
- Owner deferred HA Advanced Workbench on 2026-10-18. Do not add separate Text,
  VBML, template-source/data or logical-JSON editors; direct board typing remains
  the approved composition interface. Existing backend compilers stay intact.
- Replicate the current WPF desktop UX as closely as possible, including layout,
  gestures, selection/focus, labels and case. Keep required HA/browser-specific
  differences explicit; functional equivalence alone is not the visual target.
- Mobile/iPhone control is not a requirement. It is optional, lowest-priority
  backlog work, below the desktop work and other deferred features; it does not
  block desktop acceptance or release. Desktop keyboard/IME, focus and spoken
  accessibility checks remain applicable.

## Current checkpoint

HA-003 / SPEC-006 local commit checkpoint (2026-10-18): owner explicitly requested
Commit all, covering both repositories but no push/CI. WPF 1671875 contains the
reviewed editing changes, 25-entry undo, next-row Enter and shared editing
contract/vectors with passing 150-test Release/Debug evidence. HA now admits that
exact committed baseline via contracts.lock.json and the existing hash-verified
offline importer. Frontend editing tests consume the authenticated shared vector;
the temporary candidate copy is removed. All prior pending Library interactions,
History persistence/coordinator/UI, editing parity, tests and owning docs are
included in the HA commit scope. Baseline review found only one other blob change:
AppText.Playground.cs changes initial sample VESTABOARD to VESTAHOME; that exact
committed rename was reviewed before updating its hash. The generated allowlisted
labels and all other previous contract bytes are unchanged. Fresh pinned offline
validation passes all 473 foundation tests and 214 frontend tests with zero
failures/skips, plus lint/format/text/contract checks; staged diff checks pass.
Generated artifacts, static backups, screenshots, private files and local tooling
remain ignored. No hosted CI, integration installation/restart, HA API/key or
board access. Isolated Linux HA/auth/browser acceptance remains pending and the
owner-deferred upstream heartbeat deployment gate is not waived.

HA-003 visible static editor acceptance (2026-10-18): owner said Go after the
approved 25-edit parity implementation/preview refresh. Exercised the hosted
disconnected demo through real in-app browser controls at 1280 x 900: direct
typing, current-first Backspace, advancing Delete, Shift colors, one-bit Copy/
range Paste, range Cut/Undo, 25 of 30 edits undone (26th is a no-op), no-op Delete
preserving all 25 redo entries, next-row/last-row Enter, final-cell exhaustion,
palette application at the final bit, right-click current-color focus, keyboard
Red start/Tab movement, Escape/outside dismissal and formatted JSON/overflow
wording. Current remained synthetic WELCOME HOME; zero simulated sends.
This UI pass found Clear leaving focus on its button; fixed production handler
to restore editor focus and replace its status, with immediate Clear/Undo regression.
Also cleared stale copied/pasted success on subsequent edits/errors; overflow
retest now shows only its matching error. All 214 offline frontend tests pass,
zero failures/skips; pinned foundation passes 473 tests plus lint/format/contracts,
and final source text/diff/browser-test lint/format checks pass. No browser console
errors/warnings captured in this session. Screenshot evidence is retained in the
sibling WPF checkout's ignored artifacts/ha-editor-review/clear-undo-review.jpg.
After the owner-approved static refresh, worktree-572bb231d533 is hosted. Ten
files changed; all thirteen static files byte-match over Samba and served HTTP.
Previous files are backed up locally beneath artifacts/private-preview/
worktree-572bb231d533-20261019T005256Z/backup with STATIC_REVIEW.json beside it.
No integration/database/configuration changes, restart, HA API, key, board,
commit/push, CI, OS install or new dependencies. The browser skill drove visible
gesture/focus verification instead of treating source/unit evidence as UI proof.
This is not Firefox/native-IME/screen-reader evidence, the isolated Linux HA/auth/
browser suite, or permanent Library/History acceptance. Those gates remain open.
Next HA-003: isolated Linux installed-interface execution when available, followed
by separately authorized board-free installed storage acceptance after HA-001 gate
review. Committed provenance/import of new editing vectors still needs explicit
commit authorization; CI and upstream remediation remain owner-deferred.

HA-003 / SPEC-006 editing parity implementation (2026-10-18): owner approved
25-entry board-edit undo/redo in both apps, WPF next-row Enter with quiet last-row
stop, Ctrl+Shift+Z Redo, logical-name-only clipboard data, selection-preserving
no-op-aware Clear and matching palette focus/dismissal. HA now blanks current
before Backspace movement, advances single Delete, retains range fills, ignores
modified deletion, supports Shift colors and keeps the final cell usable while
quietly consuming exhausted typing. Unsupported direct typing is quiet; external
text paste keeps atomic rejection and its accepted browser extensions. Clipboard
JSON admits formatting/order/property case but rejects duplicate aliases, unknown
fields and numeric names. Cut is undoable only after clipboard write; failures
retain content/selection/history and never show copied success. Equivalent editor
errors/statuses are centralized. Twenty-five board edits are independent from
the existing five Library-deletion undos and durable Publish History.
Seven new Draft/shared-candidate and three production event-routing tests pass:
212 frontend tests, no failures/skips. Full pinned foundation: 473 tests pass,
zero failures/skips, lint/format/text/contracts pass. Updated conflicting browser
expectations and added an actual-DOM color/Cut/final-cell/25-undo case, authored
but not executed: read-only WSL inspection confirms no Linux installation and
hosted CI remains deferred. No new environment/dependencies/OS installed.
Shared WPF-owned editing vectors have a test-only normalized candidate mirror;
committed-source/pinned import remains pending explicit commit authorization.
Owner subsequently approved the static refresh: worktree-dbc2139a0ddb is now
hosted. Ten files changed; all thirteen were byte-verified on the share and served
HTTP URLs. Prior static files are retained under artifacts/private-preview/
worktree-dbc2139a0ddb-20261019T004455Z/backup with STATIC_REVIEW.json beside it.
No integration/database/configuration change, restart, HA API/key/board/native
clipboard, commit/push or CI. The demo remains disconnected and memory-only.
Steps 1-2 are implemented; WPF Release analyzer build and all 150 focused tests
pass with zero build warnings/errors or failed/skipped tests; the same Debug
analyzer build and 150 tests also pass. Full Strict/coverage is not claimed.
Step 3 test
updates are ready but Linux HA/auth/browser execution remains an explicit gap.
Next HA-003: owner desktop acceptance of the updated static editor; isolated Linux
execution when available, without using the owner's HA to bypass that gate.

HA-003 static preview updated and broader editing diagnosis (2026-10-18): owner
authorized the hosted preview update. Working-tree static source identity
worktree-25ab214c36d6 is deployed; twelve files changed and all thirteen static
files were byte-verified through both Samba and the served HTTP URLs. Prior files
are retained locally beneath artifacts/private-preview/
worktree-25ab214c36d6-20261019T001947Z/backup with STATIC_REVIEW.json beside it.
This identity is not a Git commit. No integration/database/configuration change,
restart, key, board, commit/push or CI. The demo remains synthetic/in-memory;
installed History is not enabled in this static composition root.
All 202 isolated frontend tests pass with zero failures/skips. Nine synthetic
reproductions and WPF source/existing-test comparison found additional mismatches:
Backspace clears the wrong relative cell, Delete does not advance, Shift-color
shortcuts are absent, final-cell typing leaves an unusable palette sentinel,
and no-op erase/write can destroy redo. Enter, Cut, undo depth/shortcut routing,
JSON admission, errors/statuses, Clear and palette dismissal/focus also differ.
Full dated evidence: docs/reviews/2026-10-18-playground-editing-parity.md.
Diagnosis only for these new findings; no runtime fix or native/browser acceptance
is claimed. Existing arrow/single-bit paste fixes are included in the hosted demo.

Prioritized plan at the audit checkpoint (superseded by implementation above):
1. HA-003: fix destructive editing/redo and end-of-board issues, then Shift-color
   shortcuts; add WPF-derived regressions and a narrow shared editing contract.
   Offline work, no HA/key/board or new owner interaction needed to implement
   once requested. Preserve capability-dependent Heart handling.
2. HA-003 / SPEC-006: complete Enter, Cut, five-edit undo, clipboard/name admission,
   centralized equivalent errors/statuses and Clear/palette parity. Keep accepted
   external-text paste and explicitly classify browser-only shortcuts rather than
   silently removing them. Do not standardize WPF numeric enum parsing by accident.
3. HA-003: update existing conflicting browser expectations; run isolated actual
   HA/auth/desktop clipboard/focus/IME and Library/History browser acceptance on
   the compatible Linux environment when available. No owner's HA or board.
   Hosted CI remains owner-deferred until explicitly resumed; no new browser
   infrastructure or dependency work is implicitly authorized.
4. HA-001: retain upstream heartbeat deployment gate; remediation is owner-backlogged.
   Resume only on owner instruction, then verify a compatible upstream baseline.
5. HA-003: review exact committed package/hash, target version, HA backup/rollback
   and restart window before separately authorized board-free installed pilot.
   Test bundled catalog, real save/edit/overwrite/delete/restore/reorder/category
   persistence, reload/restart, Playground Current and explicit History first use,
   capture/browse/preview/undoable transfer. Static demo is not this evidence.
6. HA-003: close remaining desktop History-management and real scheduling parity
   gaps after scoped design/approval; scheduling is still a nonexecuting review
   prototype, not durable HA execution. Do not silently promote it into live jobs.
7. HA-002 / RMAP-001 / SPEC-005: real connection, type/finish verification, errors,
   publish/readback and transition evidence require a physical board, owner-supplied
   connection details and separate live authorization.
8. ENG-005 / ENG-009 / RMAP-008: remaining WPF DPI/accessibility/long-session quality
   evidence is separate; native checks need approved idle desktop time. BACK-061
   scoped WPF database hardening is complete, not a new blocker for the HA pilot.
9. BACK-055 -> BACK-054 + BACK-056: separately gated Windows gateway, record sync
   and ownership presentation after independent HA foundation; no shared live DB.
Owner-deferred: hosted CI, HA-001 remediation, public/distribution readiness,
Advanced Workbench, HA AI until WPF AI finishes, search/content channels/OnAir
migration and optional lowest-priority mobile. None is resumed by this audit.

HA-003 WPF arrow/paste parity fix (2026-10-18): after owner confirmed implementation,
HA Draft now moves unmodified arrows from the original selection anchor, uses the
active end for Shift extension, and clamps rows/columns independently without
wrapping. Single-bit copy emits the WPF logical value name; trimmed/case-insensitive
logical-name paste fills the entire selected rectangle, preserves selection and
adds one undo entry only when content changes. Multi-cell JSON paste now uses the
active corner like WPF, with atomic overflow rejection; external text paste stays
available. No-op block/fill avoids empty undo entries. WPF source is unchanged.
Seven new parity regressions cover both drag directions, Shift shrink/extension,
edges, logical color/text/Blank fills, no-op/undo/redo and active-corner blocks;
all 202 offline frontend tests pass with no failures/skips. Existing authored HA
browser single-cell copy assertions now expect the logical name but remain
unexecuted. The pinned foundation gate passes all 473 tests with zero failures/
skips plus lint/format/text/contract checks. No live HA, key, board, native clipboard, deployment,
commit/push or CI. Prior diagnosis below is superseded by this implementation.
Next HA-003: isolated browser keyboard/clipboard acceptance (Linux/resumed CI,
not the owner's HA or a board), then explicitly approved preview deployment.

HA-003 Publish History + browsing/preview implementation (2026-10-18): domain setup
now admits a private registered History owner; first use is explicit in the admin
History modal and never triggered by startup, refresh or Publish. Playground uses
atomic Current/History publication. Physical ACK starts a retained exact submission/
admission-label capture, with ACK timestamp and separate History outcome; failed,
uncertain, observed or previewed content never appends. Local persistence/caller
cancellation cannot downgrade actual ACK or trigger another POST. Capture shutdown
is drained, not cancelled; outstanding local captures are bounded.
Admin vestahome/history supports bounded metadata list, store/revision-fenced get
and confirmed first use only. Worker parsing rejects duplicate/unknown fields and
all append/publish commands; connection/admin/domain-owner post-await fences protect
private replies. Frontend History rail/modal lists up to thirty dated/source-labelled
entries, point previews read-only, and explicitly transfers through one undoable
Playground load after draft/session/revision checks. Uses pinned WPF wording/case;
late/closed sessions cannot repaint or overwrite newer edits. Separate History
failure warning tells users not to republish to repair local storage. No schedules.
Ten new pure worker/publication cases pass. The final frozen-source foundation
gate passes all 473 tests with zero failures/skips and passing lint/format/text/
contract gates; all 195 frontend tests and twelve storage workloads through 5k
pass. Auth/coordinator/browser cases are authored and
fixtures updated for explicit first use and new commit seams, but are NOT executed
on this Windows-only foundation. Initial JS test fixture used the wrong undo API;
an operation-token naming syntax error was also corrected before the passing run.
No weakened gates or dependency additions. Private-preview module graph is updated,
but no package/deployment was produced. Next: isolated actual HA/auth/browser
acceptance, then an explicitly approved installation review when deployment gates
are resolved. That acceptance needs Linux or resumed CI, not the owner's HA, keys
or a physical board. CI and the HA-001 upstream issue remain owner-deferred.
No live access, deployment, commit/push or CI; installed History is not yet accepted.

HA-003 editor parity findings (2026-10-18, diagnosis only): owner reported multi-bit
arrow and one-bit paste differences. Compared current WPF control/model code and
existing arrow regression tests against the HA Draft/key path; synthetic Node
reproduction confirms HA non-Shift arrows move from the caret/end, whereas WPF
moves from the selection anchor/start. HA's linear index clamp also wraps horizontal
row edges and can alter columns at top/bottom; WPF clamps row/column independently,
including Shift extension. HA single-bit Copy always emits a 1x1 logical JSON block;
Paste writes that one cell and collapses the selection. WPF copies a single logical
value name and fills the entire selected rectangle on single-value paste. A six-cell
HA reproduction changed only one cell and left one selected. No editor fix, WPF
edit/build, native input, live HA, board or deployment was performed for diagnosis.
Recommended next HA-003 code item: match anchor-based/clamped navigation and
single-bit fill semantics, with forward/reverse/Shift/edge/paste/undo regression
cases before isolated browser acceptance. No live HA, key or board is needed.

HA-003 coherent Library/History backup candidate (2026-10-18): explicit private
bundles hold both DELETE-mode read snapshots while native-copying and fully
admitting Library, Current and registered History. Preserves source identities,
revisions, Saved data and registration; conflicting virtual publishers cannot
commit between copies. Reserves a new private directory/files exclusively,
never overwrites a destination, and writes the bounded digest completion record
last. Partial artifacts remain incomplete. WAL is rejected without retuning;
copy-boundary/progress budget is 1–60 integer seconds (default 30). Internal
LibraryService backup uses the same retained worker, busy gate and shutdown drain.
All twenty backend backup cases and the worker cancellation/stop case pass.
The pinned offline foundation gate passes all 463 tests with zero failures/skips
plus lint/format/text/contract checks. All twelve storage workloads through 5k
pass. No frontend code changed; installed HA/browser evidence remains deferred.
Includes six actual backup child exits across both Library formats; no automatic
backup, live-file replacement/restore, public command, path or deployment added.
Next: default-path/first-use admission and Publish coordinator integration, then
authenticated WPF-like History browse/preview/undoable Playground transfer.
Installed HA backup/restore and UI evidence remain pending. No live HA, keys,
board, deployment, commit/push or CI; no hardware power-loss claim.

HA-003 registered History initialization/crash recovery (2026-10-18): optional
HistoryInstallation explicitly reserves a private registration marker and fresh
database, then binds the fsynced marker to the admitted store UUID. Startup never
creates/adopts/resets missing, partial, foreign or replaced files. Registered
History unwraps on the existing retained worker for atomic virtual publication;
the default HA setup remains unchanged. HistoryRepository now admits native
rollback only after exact SQLITE_READONLY_ROLLBACK and bounded existing-header
identity/version checks, followed by query-only full semantic admission. No
manual journal editing, broad read-only fallback, schema change or migration.
Nine targeted initialization/recovery tests pass, including nineteen actual
abrupt child exits: three registration phases plus sixteen publication cases
across both Library formats and startup orders. Every precommit case requires a
real journal and observes the recovery guard; postcommit cases stay committed.
The registered-worker publication case also passes. The pinned offline foundation
gate passes all 442 tests with zero failures/skips and passing lint/format/text/
contract gates. All twelve synthetic Library scale workloads through 5k pass.
Next: coherent Library/History backup, default-path admission and publication
coordinator wiring, then authenticated WPF-like History browsing/transfer. No
installed/runtime, hardware power-loss or inside-SQLite-commit failure proof.
No live HA, keys, board, deployment, commit/push or CI.

HA-003 retained History worker/lifecycle continuation (2026-10-18): LibraryService
and LibraryHost now accept an optional explicitly supplied History owner. Its
startup/metadata/point reads/acknowledged captures and atomic virtual publication
share the existing one-worker/no-queue gate with Library operations. Immutable
typed captures/status cross admission; InstallationRepository resolves off-loop.
Caller/startup/stop cancellation cannot cancel retained SQL; the existing stop
budget drains either store and preserves ownership on timeout. Expected History
failures stay typed and do not disable unrelated Library readiness; unexpected
worker errors stay redacted and require explicit readmission. Host history_error
is startup status only, not per-publication delivery status.
All fourteen new synthetic worker/host cases pass. The pinned offline foundation
gate passes all 432 tests with zero failures/skips plus lint/format/text/contract
checks. All twelve Library scale workloads through 5k pass. No frontend code was
changed; no new installed HA or browser evidence is claimed.
The default HA setup still supplies no History owner/path. No new store is
created on startup, no missing/future file reset, no coordinator/browser hook,
schema change, migration or automatic POST/retry. Next: private-path initialization
and guarded multi-file recovery/backup evidence before runtime activation, then
coordinator capture and authenticated WPF-like browse/preview/Playground transfer.
No live HA, keys, board, deployment, commit/push or CI.

HA-003 atomic virtual Publish History boundary (2026-10-18): explicit-path
history_publication.py commits Playground Current and bounded History in one
attached-file SQLite transaction for either Library schema. Requires same-directory
regular files, full Library admission plus transaction-local identity/generation
checks, pinned History identity, DELETE journals and synchronous EXTRA. Rejects
WAL/unsafe policies without retuning; no schema/migration/Saved generation change.
Exact retained retry reconciles a lost reply without advancing Current twice;
newer Current rejects replay rather than reverting. Twenty-two targeted synthetic
cases pass across both Library formats, including rollback/pruning, locks on
either file, stale/reused capture, WAL, replacement and missing/foreign files.
The pinned offline foundation gate passes all 418 tests with zero failures/skips
and passing lint/format/text/contract checks. All twelve synthetic Library scale
workloads through 5k pass. Initial targeted failures were fixture admission and
lint defects; corrected without weakening storage admission or quality gates.
This is a backend candidate, not a runtime publish hook or installed History UI.
Next: private History lifecycle/guarded recovery and retained-worker integration,
then publication-owner wiring with physical acknowledgement preserved on History
failure. Authenticated browse/preview/undoable Playground transfer follows.
No live HA, stored keys, boards, demo deployment, commit/push or CI.

HA-003 persistent Publish History started (2026-10-18): owner authorized the next
coding item after WPF BACK-061. Implemented only the explicit-path storage/domain
candidate described in docs/HISTORY_DESIGN.md. Uses WPF's active 30-entry working
History retention, not a Saved/Deleted cap or its separate 100-entry file bound.
Immutable logical captures distinguish physical acknowledgement from virtual
publication; typed admission rejects failed/uncertain/cancelled/observed input.
One transaction appends, prunes and advances revision; exact retained replay is a
no-op, while mismatched identity or unknown/evicted stale replay fails. Metadata
is bounded/payload-free, previews are point/revision-fenced, store identity is
pinned and startup validates complete retained records read-only without reset.
All 396 foundation tests pass, including seventeen History cases, with zero
failures/skips and lint/format/text/contract gates passing. The twelve Library
scale workloads through 5k also pass; Library code is unchanged by the final
History input-bound/direct-loop-guard test correction. The initial full run's
single socket-audit failure came from constructing a Windows test loop; the
fixture now uses the established direct active-loop guard test without weakening
network isolation. SQL tracing proves metadata lists do not select payloads.
No installed/runtime/browser or abrupt-process History proof is claimed.
No production registration, default path, public
History command, publish hook, installed UI, Library schema change, migration,
Current change or new dependency. Earlier uncommitted Library work is preserved.
Next: host lifecycle and publication integration, including the coherent virtual
Current/History commit boundary, then authenticated browse/preview/Playground UX.
No live HA, stored keys, boards, demo deployment, commit/push or CI.

HA-003 Library interaction completion slice (2026-10-18): Advanced Workbench is
explicitly deferred here and in the parent roadmap. Saved/Deleted now support
page-local PageUp/PageDown using measured viewport rows and one-second name
type-ahead, including repeated-letter cycling and existing pointed selection
checks. Keyboard focus-only movement still performs no preview reads. Saved and
Deleted pointer hover can show a temporary, separately verified board tooltip;
it never selects, loads or changes the editor. One admitted preview read is
drained before foreground client work. Timers, stale sessions/pages, scrolling,
modal work, drag and closure cannot expose an obsolete preview; Escape dismisses
the tooltip first. Graphics supports Left/Right/Home/End, horizontal or Shift-wheel
navigation and focus retention across existing four-thumbnail windows. An active
drag cannot be interrupted by these navigation paths. Existing drag/category
move, recovery, review and mutation ownership remain intact.
All 379 foundation and 188 frontend tests pass with zero failures/skips, plus
lint/format/source/contracts/diff checks. Three installed-browser cases were
authored, not executed; native rendering/focus/accessibility acceptance remains
pending. Explicit metadata pages and bounded thumbnail windows remain intentional
differences: no whole-collection continuous scrolling, drag-edge auto-scroll or
persisted window/rail sizing is claimed. No storage change; prior twelve-workload
scale evidence is retained, not rerun. Parent documentation-only text policy
passes for 839 candidate files. Earlier uncommitted changes remain intact.
No commit/push, CI, new dependencies, Green/API/key/board access, deployment,
configuration or restart. Existing 38c6a24 installation ZIP remains unchanged and
excludes these uncommitted parity changes.

HA-003 Deleted row actions and typed recovery details (2026-10-18): inspected
WPF DeletedLibraryView and its asset-type construction. It shows Type Saved/Type
Graphics, not Saved's timestamp/category columns; reused existing bounded typed
metadata instead of adding database fields or inventing original timestamps.
Deleted now uses sibling name/type and permanent-delete-before-restore controls,
with no Load action or duplicate single-item footer controls. Five shared labels
were extracted through the existing importer from already pinned/authenticated
WPF source blobs; revision/hashes/contracts and other generated data are unchanged.
Row actions validate their own captured identity/revision/type/category/Deleted
lifecycle/page generation/session, including unselected rows. Purged originals
cannot acquire review. Multiple selection hides single-row actions; busy/unknown
work disables them. User restore uses existing collision-safe recovery; original
restore and every permanent deletion require a named, Cancel-focused review with
distinct content-loss versus original/package/reserved-name/replacement warnings.
Original confirmation keeps the captured generation. Existing typed commands,
receipts and storage owners are reused. Completion reports committed outcomes
even when refresh fails, prunes only the purged undo identity, never rereads a
purged payload, and retains metadata capture for refresh-only original-receipt
reconciliation after dialog closure. No Publish/Current/Playground mutation.
Eight new offline cases cover markup/case/order, exact unselected-row ownership,
review/confirmation, stale/invalid contexts, action fencing and reply recovery.
All 379 foundation and 176 frontend tests pass with zero failures/skips, plus
lint/format/source/contract/diff checks. One mixed original/user browser case is
authored only for type/row order, recovery name collision, Cancel/confirm and
reload; existing browser selectors now use row actions. Native rendering/focus
remains pending. No storage change; the preceding twelve-workload scale pass is
retained evidence, not a newly rerun gate. Page-local PageUp/PageDown and type-ahead
followed in the checkpoint above; native/screen-reader evidence
still must not be inferred from routing tests. Prior uncommitted work is intact.
No commit/push, CI, WPF edits, Green/API/key/board access, demo deployment,
configuration or restart. Existing 38c6a24 installation ZIP is unchanged and
does not include these uncommitted parity changes.

HA-003 Saved/Deleted keyboard navigation (2026-10-18): added current-page arrows
and Home/End, single selection, Shift ranges, Ctrl focus-only movement, Ctrl+Space
toggles and Ctrl+Shift union ranges. Plain Space selects one row while preventing
duplicate native-button activation; Enter/Tab retain native behavior. Meta is the
existing browser-platform alternative; Alt and simultaneous Ctrl+Meta are ignored.
Navigation from the focused item surface after deletion resumes at a visible page
edge; keys never fetch another page or retain off-page selection. Selection reuses
existing pointed revision/type/lifecycle and page-generation checks. Successful
Deleted selection now restores clicked/navigated row focus. Focus-only movement
performs no reads and changes neither selection nor preview. Text/select/editable,
IME, inline editing, child modals, categories, row actions, disabled/hidden/detached
rows and busy/uncertain work retain their existing guards; held keys are not queued.
Saved/Deleted Delete and undo remain unbound; no confirmation is bypassed and no
mutation/Publish is added. Visible instructions and aria-keyshortcuts advertise
supported keys. Seven new offline cases cover targeting/clamping, anchor/range,
focus-only/toggle, list-surface resume, negative scope and stale/held-key ownership.
Two installed browser cases are authored only for native defaults/focus/current-
page bounds and unchanged storage/editor; not executed. All 379 foundation and
168 frontend tests pass, zero failures/skips, plus lint/format/source/contracts/
diff checks. Storage code is unchanged; the preceding twelve-workload scale pass
remains applicable, not a new scale run. PageUp/PageDown, type-ahead, full native
list/screen-reader behavior and rendering remain separate evidence/work; this is
not complete WPF keyboard parity or an installed HA claim. Deleted row action
placement and typed recovery details followed in the checkpoint above, retaining
original/user ownership and explicit irreversible-deletion confirmation. Earlier
uncommitted work remains intact. No commit/push, CI, WPF edits, Green/API/key/board
access, demo deployment, configuration or restart. Existing 38c6a24 installation
ZIP is unchanged and excludes these uncommitted parity changes.

HA-003 Saved capture-time/category columns (2026-10-18): inspected WPF's
CapturedAt local general-date/time formatting and existing Saved row layout.
Saved now places name/local capture time left, current category in a bounded
middle column and the existing actions right. Native time retains exact UTC;
accessible descriptions connect time/category without changing selection-button
names. User text never enters HTML. Narrow layouts stack and inline editing hides
static category/actions. The existing private page command admits optional exact-
Boolean include_details only for active users; catalog requests also require the
user-only projection. Both storage owners return bounded canonical UTC/category
name/key metadata in the existing read snapshot, without payloads, overlay reads,
per-row frontend requests or collection caching. Cursor membership/order and
generation fences are unchanged. Default, Graphics, Deleted and category query
shapes remain unchanged. No schema, migration, mutation, dependency or content-cap
change. Four new disposable SQL/wire cases cover paging, read-only/payload denial,
fresh category rename/move/overwrite metadata, strict scopes and corrupt/oversized
fields without repair. Three new frontend cases cover metadata admission, flags,
local formatting and accessible/text-safe markup; Saved projection tests also
assert the detail flag is scoped correctly. The authored native row-action case
now checks time/category/descriptions, but remains unexecuted. All 379 foundation
and 161 frontend tests pass with zero failures/skips, plus lint/format/source/
contract/diff gates. All twelve 1k/2.5k/5k regular/concentrated storage workloads
pass under unchanged guards, with active legacy pages/traversals and catalog
user pages/traversals now exercising richer detail metadata. No native visual,
focus, installed HA or power-loss claim. Saved/Deleted extended-list keyboard
navigation followed in the checkpoint above, retaining page bounds, selection
ownership, text/IME/modal guards and explicit actions. Earlier uncommitted work remains
intact. No commit/push, CI, WPF edits, Green/API/key/board access, demo deployment,
configuration or restart. Existing 38c6a24 installation ZIP is unchanged and
excludes these uncommitted parity changes.

HA-003 Saved row action placement (2026-10-18): inspected WPF SavedLibraryView's
Edit/Delete/use in playground ordering and multiple-selection action visibility.
Saved now renders sibling selection and action controls in a minmax/auto row,
with shared-label icon tooltips and named accessibility groups. Names use text/
attribute APIs, not HTML; buttons are not nested. An action on an unselected row
captures that row's identity/revision/page/projection/session, never the previous
selection. Existing pointed context checks precede the existing load/delete/edit
owners. Inline editing remains inside its row, Cancel restores selection-button
focus, multiple selection hides row actions, and busy/unknown work disables them.
Removed the duplicate Saved footer Edit action; Saved single Load/Delete/Rename/
Move footer controls are hidden, while Graphics/Deleted and reviewed bulk Delete
retain their established paths. No new backend command, metadata query, schema,
storage owner, dependency or item-cap change. Added seven offline markup/routing/
ownership/stale-context regressions; all 158 frontend tests pass. Full foundation
gate passes all 375 tests, zero failures/skips, with lint/format/source/contracts.
Storage code is unchanged in this slice; the prior twelve scale-workload passes
remain the applicable storage evidence, not a newly rerun scale gate. Updated
authored installed scenarios to select item buttons independently of row actions
and use the inline editor. One added browser case covers unselected row targeting,
Cancel/focus, sibling controls, action order and horizontal bounds; it is authored
only, not executed. Native rendering/focus/full extended-list behavior remains
pending with CI. Saved capture-time/category columns followed in the checkpoint
above, using bounded metadata rather than loading every board. Earlier uncommitted work
is preserved. No commit/push, hosted CI, WPF edits, HA Green/API/key/board access,
demo deployment, configuration or restart. The 38c6a24 installation ZIP is unchanged
and does not contain these uncommitted parity changes.

HA-003 Saved extended selection and reviewed bulk deletion (2026-10-18): compared
WPF's staged multiple-Saved confirmation and separate single-item deletion.
Saved now supports page-bounded Ctrl/Shift selection, pressed/count feedback,
clicked-row focus and clearing on page/category/tab/connection/close changes.
Multiple selection hides single-item actions and disables dragging/inline editing;
the shared-label Delete action opens an exact named, Cancel-focused review.
Confirmation freezes user IDs and generation into one `delete_selected` mutation.
Both admitted storage owners prevalidate every active user before archiving in one
existing receipted transaction, including catalog-linked overlay revision changes.
Originals/unselected items are not implicitly deleted, restored or detached.
Deleted preserves payload/capture/order/category snapshot and collision-safe
recovery. The batch does not use the five Graphics undo slots. Count-only receipts
are checked against the frozen selection; unknown replies block new actions,
original-token recovery never reapplies committed work, and refresh failures
explicitly forbid repeating deletion. No schema, migration, dependency or item-cap
change. Six new synthetic foundation cases cover both owners, exact 64/65 limits,
wire/replay, admission, mid-batch/overlay rollback, reply loss and recovery naming;
one additional abrupt-process case covers first archive, overlay and COMMIT phases.
Six new frontend cases cover routing/selection, immutable review, invalid captures,
refresh/recovery and receipt-count admission. Two installed browser cases are
authored only, not executed. All 375 foundation and 151 frontend tests pass, zero
failures/skips, plus lint/format/source/contract/diff gates. All twelve regular/
concentrated 1k/2.5k/5k storage workloads pass under unchanged guards. This is not
native rendering/focus/extended-list keyboard, installed HA or power-loss proof.
Saved single-item action placement followed in the checkpoint above, retaining
inline-edit, selection and pending-operation fences.
Prior uncommitted work remains intact; no commit/push, CI, WPF edits, HA Green/API/
key/board access, demo deployment, configuration or restart. The existing 38c6a24
installation ZIP is unchanged and excludes these uncommitted parity changes.

HA-003 saved-user-only projection (2026-10-18): Saved now requests an explicit
read-only catalog projection, rather than dropping originals from a combined
page. It reuses the existing indexed user metadata/count query owner before
keyset LIMIT; no board payload or original-overlay reads are needed. Distinct
catalog-user-items/catalog-user-categories cursors retain collection, generation,
category/lifecycle, canonical-counter and zero-category-position fences. Flags
are exact Booleans and catalog-only; legacy wire/capability behavior is unchanged.
Fresh Saved is empty; active replacements remain saved user records. Graphics
and Deleted keep their combined views. Frontend scope/count ownership refreshes
on same-generation tab switches and captured context/edit admission retains its
projection. Category removal still reviews the whole category, with an explicit
bundled/user scope warning; an empty Saved filter cannot silently remove a group
containing graphics. No schema, data migration, mutation, dependency or item-cap
change. Added six disposable SQL/wire/authorizer/lifecycle/cursor regressions and
five offline client/panel cases. Two installed browser tests are authored only;
the existing original-restoration expectation now checks that originals return
to Graphics, not Saved. All 368 foundation and 145 frontend tests pass with zero
failures/skips, plus lint/format/source/contract/diff gates. All twelve regular/
concentrated user/catalog 1k/2.5k/5k storage workloads pass with unchanged guards;
regular catalog probes additionally measure user pages/counts and independently
walk every active saved identity. No installed rendering/native interaction or
physical power-loss claim. Saved extended selection and reviewed atomic bulk
deletion subsequently followed in the checkpoint above. Prior parity/editing/backlog
changes remain intact. No commit/push, CI, WPF edits, Green/API/key/board access,
demo deployment, configuration or restart. Existing 38c6a24 ZIP is unchanged and
does not include these uncommitted changes.

HA-003 Saved-row inline atomic editing (2026-10-18): compared Windows
PlaygroundViewModel.SavedEditing and SavedLibraryView before implementation.
Added private `edit` to existing user/catalog wire, domain and receipt owners:
captured identity/revision, name/category validation, one changed item revision
and generation, unchanged payload/capture/order, no-op preservation and original-
token replay. Catalog rename-away/reveal/link effects share the transaction;
existing catalog Rename/Move reuse that owner. No schema, shared contract,
dependency or stored-item limit change. Added disposable wire/reopen/rollback/
lost-reply tests and four abrupt-exit phases around overlay/item/COMMIT boundaries.
Saved copies now support native double-click intent and an accessible Edit action
opening an inline combined draft. Name focus/selection, bounded category paging,
Cancel/Escape, stale-context fences, busy/uncertain guards, duplicate feedback and
post-commit refresh-only recovery are covered offline. Competing row actions are
disabled while editing; originals cannot enter the editor. One authored installed
cancel/duplicate/save/reload case remains unexecuted, not browser focus/layout
proof. All 362 foundation and 140 frontend tests pass with zero failures/skips;
lint, format, source/contract and diff gates pass. All twelve user/catalog regular/
concentrated 1k/2.5k/5k storage workloads pass separately with unchanged guards.
Process-exit probes do not establish physical power-loss safety. Next parity
priority: an explicit bounded saved-user-only projection (the current catalog
Saved tab still includes originals), then Saved extended selection/reviewed bulk
actions and closer row-action presentation. Do not filter a combined page after
retrieval and silently lose paging/counts. AI/mobile/History/scheduling execution
remain deferred/outside this slice. Changes remain uncommitted, including the
preceding parity pass and owner WebSocket backlog note. The existing 38c6a24 ZIP
does not include them. No WPF change, push, CI, demo deployment, Green/API/key/
configuration/restart, physical board access or dependency installation.

HA-003 WPF desktop parity audit (2026-10-18): compared current Windows source
303859d, including Library entry point, gallery key routing/focus, Saved row
editing/actions, Deleted selection/footer and Save default/overwrite focus. New
offline tests reproduced deletion outside carousel focus and Ctrl+Shift+Z invoking
deletion undo before correction. Permanent HA Library now opens Graphics like
WPF; Delete is unmodified and carousel-focus-only. Deletion undo is Graphics-only,
does not consume redo/Alt/text/IME/modal/pending input, and returns focus to the
restored visible item or gallery. Save name Enter uses the existing validated
path, never a category picker, Cancel button or overwrite default; its action
uses imported Save wording/case. Added five offline routing regressions, two
authored installed-browser cases, and updated existing browser scope/read-spy
expectations explicitly rather than weakening payload bounds. All 356 foundation
and 131 frontend tests pass with zero failures/skips; lint, format, source and
contract gates pass. Browser cases remain authored only; no native layout/focus/
IME proof or complete parity is claimed. Storage/schema are unchanged; previous
scale evidence is retained, not rerun. FRONTEND.md records the comparison boundary.
Next parity priorities: Saved row double-click/inline atomic name/category edit,
then Saved extended selection and reviewed bulk actions; rendered desktop bounds
and native focus verification remain pending. Templates/AI/History/scheduling
execution/mobile are not added by this pass. Changes remain local/uncommitted;
the 38c6a24 ZIP predates them and must not be represented as including these fixes.
No WPF edits, push, CI, demo update, install, live HA/key/board access or restart.

HA-003 offline private-pilot package preparation (2026-10-18): owner approved the
local review/commit/package step, not a push or installation. Reviewed the pending
category-cursor and bounded permanent-deletion changes and their synthetic tests.
Fresh pinned checks pass all 356 foundation and 126 frontend tests, zero failures
or skips, plus all twelve isolated user/catalog 1k/2.5k/5k storage workloads with
unchanged guards. Updated PRIVATE_PREVIEW.md's twelve-file static-demo inventory
and added an installed Playground checklist for catalog, save/edit/overwrite,
ordering, deletion/recovery and browser/HA restart persistence. Clarified backup,
code-versus-data rollback, conservative existing-store admission and no live
database copying/reset. Reconciled the admission plan's obsolete opt-in-only
description without declaring its installed gate passed. This reviewed source
is to be committed locally for exact-source archive preparation/inspection;
the ignored archive and its manifest retain source/file hashes. No deployment
admission is implied: installed-browser verification and the documented upstream
heartbeat issue remain open. A live pilot requires explicit owner risk/gate
review and separate backup/copy/install/restart authorization. CI remains deferred
until owner resumes it in November or later. No push, Green/API/key/configuration,
restart, physical board, dependency install or WPF change in this pass.

HA-003 bounded permanent-deletion continuation (2026-10-18): inspected WPF's
Deleted view, captured selected-item confirmation and purge coordinator before
implementation. Added the private purge_selected command to existing legacy/
catalog transaction, receipt and wire owners: 1–64 distinct IDs, exact generation,
all-Deleted prevalidation, count-only receipt, one generation advance, atomic
rollback and explicit original-token reconciliation. Original overlays/package/
reserved names remain distinct; active replacements and unselected items are not
implicitly removed. No schema, stored-item cap, new dependency or shared contract
change. Multiple Deleted selection now shows trash before Restore all selected;
an exact immutable named review focuses Cancel and states irrecoverability.
No mutation before confirmation, no read of purged payloads, and a post-commit
refresh failure cannot invite a second deletion. Selected purged undo entries are
removed without discarding unselected ones. Added disposable SQL and real abrupt-
process probes, offline review/retry/receipt tests and an authored installed
cancel/confirm/reload case. All 356 offline foundation and 126 frontend tests pass
with zero failures/skips; lint, formatting, source/contract and diff checks pass.
All twelve required user/catalog regular/concentrated 1k/2.5k/5k storage workloads
pass in a separate run with unchanged guards. The final JS reconciliation update
also passes the frontend and source gates. Installed-browser/layout evidence is
authored only, not executed. Process-exit evidence is not physical power-loss proof.
CI stays deferred until owner resumes it in November or later. No push/commit,
Green install/restart/configuration, locally stored key or physical board access.

HA-003 offline category cursor correction (2026-10-18): traced menu admission
through the real JS client and SQL page owner. Category positions are zero-based,
but JS required every continuation position to be strictly positive. The menu's
one-category generation probe therefore rejected the first category's position 0.
A new local test reproduced invalid_library_response before the fix (17 focused
client tests passed, one failed). Accept zero only for category cursors in both
legacy and catalog modes; item ranks remain strictly positive. Keep canonical
decimal, signed-64-bit upper bound, collection/generation/identity/scope checks.
No menu focus/scroll heuristic or timeout change is used to mask the rejection.
All 347 offline foundation and 120 frontend tests pass without failures/skips;
lint, formatting, source/contract and diff checks pass. Added a menu regression
using the real client cursor parser, covering both legacy and catalog modes,
besides malformed/zero/maximum cursor positions. Native/browser confirmation is
still unexecuted after this fix. Storage/scale evidence is unchanged, not rerun.
CI and installed-browser execution remain deferred until owner resumes them in
November or later. This pass stays local; no Green, keys, board or deployment.

HA-003 hosted verification blocked (2026-10-18): latest pushed code/test revision
5c48ea45e8cb298d432bff8dc0530cb4029361f6; run 39099696128 started no job steps.
GitHub check-run annotations report: recent account payments failed or the
spending limit needs increasing; check Billing & plans. Do not retry or change
billing without owner direction. This is a scheduler/account hold, not evidence
of a code/test failure on that revision. Previous executable run 39099306098
passed sixteen browser cases before the unresolved category context-menu failure.
The next diagnostic now runs that case first and captures its Library error plus
bounded scroll/menu events. No full browser pass, pilot readiness or Green install
is claimed. Resume the isolated run only after owner resolves the account hold;
no stored HA key, physical board or live HA access is needed. This status note is
committed locally without another push/CI attempt.

HA-003 remaining category menu investigation (2026-10-18): d107d04 run
39098921785 passed sixteen installed browser cases, including mixed native drag,
recovery/replacement and carousel menus in both engines. First unresolved failure:
direct right-click on a newly added category produced no menu entries. The test
already waits for the row to be enabled; no preceding selection click occurs.
Do not attribute this to category-read timing without evidence. Added bounded
synthetic scroll/context/focus/menu state tracing; full browser/pilot gate remains
red. No live HA/key/board access or production menu change is claimed.
Run 39099306098 captured contextmenu with working=false followed by a category-
rail scroll with working=true and cleared choices. Add the visible Library error
to this bounded trace and run the unresolved case first; all other cases remain
collected and required for a successful pass. No focus/scroll production change
is justified until the admission error is identified.

HA-003 mixed-catalog drop investigation (2026-10-18): run 39098098215 passed all
six pattern/solid browser cases, then failed opening the new-category dialog after
an original's successful mixed reorder/reload and cross-category move. No dialog
or alert was present in the captured DOM. Added bounded synthetic drag target/
event/working-state evidence to discriminate missed native drop versus handler
admission; no production fix, sleep, timeout or assertion change is claimed.
Diagnostic run 39098385515 recorded carousel y=274, new-category target y=1119
and no drag events: revealing the off-screen target displaced the source via
whole-dialog scrolling. Bound the desktop sidebar to its own vertical scroll area;
retain the narrow stacked layout. Native tests now reveal the target and require
both source/target in the viewport before dragging. Full browser proof is pending.
Run 39098630719 passed the entire Chromium mixed reorder/move/new-category/reload
case. Firefox failed earlier because the test's (2,2) corner drop landed outside
the rounded button hit area; Playwright identified the parent list intercepting
it. Use a 12-pixel inset for the same before/after halves in catalog and equivalent
legacy drag tests. Native actionability remains enforced; no forced/synthetic drop.

HA-003 browser diagnosis (2026-10-18): run 39097736449 on 68c21ab produced a
concrete first failure. Both engines passed pattern keyboard/density/local-only
gestures and generated load/undo/redo/save/rename/reload (four browser cases).
The existing solid-color tooltip case used programmatic focus after pointer
selection, which does not establish :focus-visible keyboard modality. Updated
the test to Tab away/back and assert actual focus before tooltip visibility;
no CSS/production behavior, timeout or assertion was weakened. Full browser
verification remains pending; do not install the permanent Library on Green yet.
Follow-up run 39097922459 confirmed tooltip visibility, then exposed the same
legacy test reading the draft before the asynchronous original admission/load
completed (Blank instead of Blue). Added observable Library-close and editor-focus
waits before its exact content assertion, matching the passing generated-load case.

HA-003 first hosted catalog run (2026-10-18): pushed 6b2be706a52879b5ee75aac17767b980466692e7
with its local HA prerequisites; run 39096743772 passed both Windows/Linux
foundation/storage and frontend jobs. Isolated HA runtime passed 226 cases and
HTTP passed seven. Browser output recorded failures before the 15-minute job
limit cancelled it at partial completion; no full browser pass or pilot readiness
is claimed. Quiet progress output deferred tracebacks until the end, so the next
diagnostic pass names each case and stops at the first failure. Existing case/job
timeouts, assertions, required discovery and no-skip rules remain unchanged.
No Green, keys, board or production deployment access. WPF commits remain local.

HA-003 installed catalog regression preparation (2026-10-18): continuing without
CI or live access. Added authored browser cases for random/solid/density keyboard
controls, stable slider node/focus, local-only gestures, session cancellation,
exact generated-board load/undo/redo/save/rename/reload and default-original
preservation. Mixed bundled/user drag order, cross-category move and cancel/
confirm-new-category now have catalog-backed reload cases rather than relying
only on the legacy user-only suite. Existing installed cases cover overwrite,
recovery and inline category editing. Browser execution remains pending: the
reviewed runner requires an unprivileged loopback-only Linux namespace and pinned
HA/browser tooling, not this Windows host. No installation, dependency download,
push, CI, live HA/API/key/configuration/restart, board or demo update performed.
Pinned lint/format/contracts/source checks pass; all 346 foundation and 117
offline frontend tests pass without failures/skips. The three new installed
browser cases are authored, not executed. This pass changes tests/docs only;
the previous twelve-workload storage evidence is unchanged, not a fresh run.

HA-003 color-pattern wiring and all-edits commit preparation (2026-10-18): owner
authorized committing all outstanding edits in both repositories locally, including
existing Windows edits; no push or CI. Shared pattern specification/vector/Core
consumer were committed separately as b3186e7f14c957db800ca6a8808763ac2e543c2d.
Authenticated import now pins that revision. Independent Python/browser generators
match all seventeen complete-board vectors. Permanent Library now has random/solid
mode, retained solid color and density controls with stable DOM/focus, session seed
semantics and captured-option loading after original/generation admission checks.
No preview gesture writes SQL, saves or publishes. Updated the authored installed
browser expectation for same-client option retention; execution remains pending.
Fresh pinned offline gates pass 346 foundation and 117 frontend tests, zero
failures/skips; Windows focused Release analyzer build and 17 startup/path/XAML
cases pass with zero warnings/errors/failures/skips. Earlier all-Core evidence is
102 passing tests. All twelve required user/catalog regular/concentrated storage
workloads at 1k/2.5k/5k passed in a separate run with unchanged guards. Final
documentation/browser-expectation edits pass lint, formatting and diff checks.
Full Strict/coverage/native WPF and installed HA/browser remain
unverified. No live HA/API/key/configuration/restart, board, demo update or
dependency install. Historical preparation checkpoints below retain their original
scope; their pending-approval statements are superseded by this checkpoint.

HA-003 random/density contract preparation (2026-10-17): inspected the actual
Windows generator and view-model/Library controls before defining shared behavior.
Three new uncommitted parent files are ready: spec/color-pattern.md,
spec/test-vectors/color-pattern-v1.json and the Core ColorPatternContractTests.cs
consumer. Seventeen complete-board cases independently calculated from the
described seeded stream match the actual Windows generator, including signed seed
boundaries, sparse Black, mode-invariant placement, fractional density and exact
binary64 threshold equality/next-value behavior. No production Windows code changed.
Pinned Release Core analyzer builds pass with zero warnings/errors: 16 focused
graphics tests, then all 102 Core tests, zero failures/skips. This is not full
solution coverage, native WPF or a Strict release gate. The first workflow attempt
hit a sandbox permission error in its disposable Git fixture before compilation;
the same supported workflow passed with the required temporary-folder access.
A permission-review timeout left the first HA patch unapplied; source inspection
confirmed that, and one retry applied the correction. No commits occurred.
While tracing the upcoming controller, found and fixed a real existing HA gap:
use in playground re-read an original default after a solid-color variant preview.
It now revalidates the selected frozen variant and captured identity, ownership,
revision, category, replacement link, lifecycle, mounted selection and generation
before an undoable editor load. User boards retain their typed point-read route.
All 342 HA foundation tests and pinned lint/format/contracts pass. All 112 frontend
tests pass, including the new load route and ten stale-response permutations.
A sandboxed frontend run emitted a startup real-location diagnostic; a clean
required-access rerun passed all 112 without it. All twelve required synthetic
Library workloads at 1k/2.5k/5k pass alone with unchanged guards. No SQL/domain
storage behavior changed. Installed browser/native evidence remains unexecuted;
the existing authored solid-pattern case includes a full selected-variant load.
Next requires owner approval to commit only those three new shared parent files
locally so the authenticated HA importer can admit them. Do not commit existing
Windows edits, push or trigger CI. HA's current contract pin/bytes remain unchanged;
Python/browser consumption of these new cases and random/density UI wiring are
not implemented or claimed complete. No HA/API/key/configuration/restart, board,
demo update, dependency install, production Windows edit, commit, push or CI.

HA-003 bounded bulk recovery (2026-10-17): read WPF's Deleted view and restoration
coordinator before implementing. Permanent Deleted now supports current-page
Ctrl-click toggles/Shift-click ranges with explicit count and selection scope.
Changing page/category/tab or closing clears selection. Multiple selection hides
single-item actions and exposes shared lowercase restore all selected. The catalog
restore all bundled action reads recoverable original metadata across all categories,
not the visible page or user payload collection. Both actions review an exact named
list with Cancel focused and warn that original recovery can archive active saved
replacements. No mutation happens before explicit confirmation.
The existing legacy/catalog worker/transaction/receipt owners now admit
restore_selected with at most 64 explicit IDs and an exact generation. Every member
is prevalidated, originals restore before selected user copies, collisions allocate
unused names, and failures roll back the whole batch. Mixed linked selections keep
both original and recovered user copy active. Generation advances once; replay
returns the original affected count, not another restore or an unbounded reference
list. No schema, retention rule, collection cache or five-undo expansion was added.
Normal completion shows bounded point-read current names. Committed recovery is
distinguished from later refresh failure; uncertain replies retain original-token
reconciliation and block new commands. Shared labels were generated from the same
pinned WPF source; contract bytes/lock are unchanged.
All 342 foundation tests and pinned lint/format/contracts pass without failures or
skips. Ten focused SQL tests cover user-only/catalog recovery, 64-member success,
collision names/content/IDs, originals and linked copies, late failure rollback,
lost acknowledgement, bounded metadata without user payload reads, and abrupt
exits mid-write/before/after COMMIT. All 109 offline frontend tests pass. The first
frontend attempt found two new DOM-fixture wrappers missing their simulated
document; corrected fixtures passed the complete gate.
The first scale attempt overlapped foundation validation and stopped at the 5k
user regular traversal's unchanged 60-second guard. Cause is unconfirmed; it was
not bypassed or relaxed. A complete unchanged isolated rerun passed all twelve
required user/catalog workloads at 1k/2.5k/5k; its 5k user active traversal was
0.328s and catalog active traversal 1.272s. These are desktop samples, not HA Green
performance or an explanation of the initial timing failure.
Two installed browser cases for selection/review/Cancel/actual restored names and
cross-category all-bundled scope were authored but remain unexecuted. Offline
doubles do not establish native focus/rendering or WPF extended-list keyboard/
spoken-output parity. Bulk permanent deletion is separate unfinished work.
Next offline: portable random-pattern/seed/density behavior and remaining WPF
controls; isolated installed desktop verification remains required before a live
pilot. No HA/API/key/configuration/restart, board, demo deployment, dependencies,
WPF edits/build, commit, push or CI. All accumulated HA changes remain local.

HA-003 solid catalog color controls (2026-10-17): read the actual WPF Library
configuration and view-model visibility rules. Its configurable panel is for the
FullColorSolid/Color field pattern, not every color-supporting artwork. Added
solid controls for that active original in permanent Graphics: shared Colors/solid
labels, eight ordered swatches, pressed state, enlarged hover/focus preview and
color name beneath. Other artwork, saved boards and Deleted do not expose guessed
recoloring. An empty configuration track remains to limit preview movement.
The worker-only get_original_variant command returns one exact frozen logical
board and bounded color metadata through the existing serialized service. It
never modifies SQL, receipts, original defaults or ordering. The client validates
identity/ownership/color order/requested color; the panel checks captured selection,
overlay revision/category/link/lifecycle and page generation before changing only
its preview. Explicit use in playground loads that board through existing undoable
editor behavior, without Save/Publish. Closing/reopening uses the catalog default.
Expanded the authenticated shared-label allowlist and regenerated from the already
pinned source; imported contract bytes and contracts.lock.json are unchanged.
All 332 foundation tests and pinned lint/format/contracts pass without failures
or skips. All 102 offline frontend tests pass, including malformed variant reply,
read-only selection, stale selection/page/session, control visibility and tooltip
content cases. Actual SQL point reads compare all 48 admitted color variants with
their complete frozen payloads and verify unchanged store bytes; malformed colors,
extra fields and non-color originals reject without writes. All twelve required
user/catalog regular/concentrated workloads through 5k pass with unchanged guards.
The new installed browser case covers solid preview/focus, default on reopen,
explicit Playground load and no provider publication; it remains unexecuted, not
native rendering/focus proof. The static demo and HA Green remain unchanged.
Next offline: bounded bulk recovery and the remaining WPF pattern controls.
Random colors/seed/density need a portable shared behavior contract beyond frozen
solid variants; this pass does not claim that parity or complete WPF layout parity.
No live HA/API/key/configuration/restart, board, demo deployment, dependencies,
WPF edits/builds, commit, push or CI. Accumulated HA work remains uncommitted.

HA-003 WPF desktop interaction continuation (2026-10-17): followed the owner's
instruction to replicate the current WPF UX as closely as possible. Read the
actual Graphics Library menu/selection/category-editor sources before changing
HA. Added the same Delete-only active item/carousel menu and Edit/Delete category
menu; protected Saved/All and Deleted have no application menu. Right-click selects
and point-revalidates its own item, never a previously selected neighbor. Context
actions recheck captured identity/revision, original type, lifecycle, category,
generation and mounted session before using existing receipted commands.
Category Edit, double-click and the existing rename action now use an inline rail
editor with selected name, shared lowercase save, Enter and Escape. Blank names
disable save; duplicate/stale errors retain the draft. The originating row stays
available for a fast native second click during its own selection read, with all
commands/drag still blocked. One coalesced explicit edit intent may finish only
after that read; failure or changed view/generation/session/connection discards it.
No delay, mutation queue or automatic retry was added. Rows and label hit targets
retain DOM identity through count/selection refresh. Deletion retains a valid
thumbnail window within the current refreshed page and returns keyboard focus to
the gallery, preserving session Ctrl+Z. Existing page navigation is not continuous
WPF scrolling parity.
Keyboard ContextMenu/Shift+F10, arrow/Home/End navigation, Escape/Tab/outside
dismissal, viewport clamping and popup/inline cleanup are implemented without
browser persistence, provider work or a new backend command/schema. Extended the
literal allowlist and regenerated Edit/Delete/Category name/use in playground/
lowercase preview from the existing authenticated WPF commit. Imported contract
bytes and contracts.lock.json remain unchanged; generated labels were not edited
manually. The permanent panel, not the memory-only demo, owns this work.
All 330 foundation tests and pinned lint/format/contracts pass without failures/
skips. Final JS syntax/offline frontend checks pass all 99 tests, including fourteen
new context/inline/gesture cases. Two early failures were new DOM-double fixture
errors (attempting to mutate a frozen target and leaving a mocked items method in
place); corrected fixtures passed the complete gate. After a final label-hit-target
reuse refinement, all frontend checks and source/contract checks passed again.
No SQL/storage rules changed in this presentation pass; the previous twelve
required workloads through 5k remain the latest scale evidence, not rerun here.
Installed Chromium/Firefox cases were authored/updated for actual menus, focus,
geometry, inline duplicate feedback, double-click, delete/undo and Saved protection;
they remain unexecuted locally. Offline doubles are not native browser/rendering,
screen-reader or complete visual-parity evidence.
Next offline: admitted bundled graphic variant/pattern controls and bounded bulk
recovery, continuing WPF layout/gesture matching. Isolated installed verification
remains required before the separately approved live pilot. AI/mobile scope stays
as recorded above. No live HA/API/key/configuration/restart, physical board, demo
update, dependency installation, WPF code/build, commit, push or CI occurred. All
accumulated work remains local/uncommitted; unrelated Windows changes are intact.

HA-003 fresh-catalog installation continuation (2026-10-17): the actual domain
host now constructs a conservative worker-owned installation selector. An
exclusively created private directory permits one exclusive fresh schema-five
creation from the fixed bounded package manifest. Schema/registry/overlays and
full semantic checks finish in the same transaction before COMMIT. The shared
creation boundary retains private permissions, DELETE journal, synchronous policy
and preservation of failed partial files. Existing schema-four stores stay
user-only, byte-preserved, with their current names and no catalog package read.
Existing schema-five stores require full catalog admission. Bounded header
selection never replaces validation or authorizes upgrade/reset/repair/fallback.
The selected owner is exposed only after validation; its explicit service surface
and wire dispatch retain the existing single-worker/cancellation/drain rules.
New synthetic tests cover first use/reopen, thirty originals/eight categories,
replacement receipts and Playground Current, unchanged legacy Candle saves,
unknown/corrupt headers and schema, package/access/redirect/race failures,
unadmitted calls and cancelled setup retaining its worker. Real abrupt exits
before first COMMIT preserve a partial unadmitted file; after COMMIT, reopen
admits the complete catalog without duplication. Existing HA/browser user-only
regressions now explicitly seed legacy stores; separate fresh-catalog host/admin
and browser preview/confirmation/replacement/reload/restore cases were authored.
These isolated HA/browser cases remain unexecuted locally, not passing evidence.
Final pinned lint/format/contracts and all 330 foundation tests pass without
failures/skips. All 85 frontend tests and all twelve required regular/concentrated
user/catalog storage workloads at 1k/2.5k/5k pass with unchanged guards. The first
full-gate attempt found a formatting-only blank-line issue; it was corrected
before the final passing run. Parent repository text policy/diff checks pass for
the backlog-only edits; no WPF code/build work occurred.
Owner scope is recorded above and in the parent RMAP-006 backlog: HA AI waits
until WPF AI is finished; mobile/iPhone is optional bottom-of-backlog work, not
a requirement or desktop acceptance/release gate.
Next offline desktop UX: Library item/category context menus, admitted graphic
variant/pattern controls and bounded bulk recovery, plus isolated installed-
interface verification when its execution is resumed. First-use/catalog activation
is implemented locally, not installed on the owner's HA Green. No live HA/API/
keys/configuration/restart, board, demo update, dependency installation, commit,
push or CI occurred. All accumulated HA work remains uncommitted; unrelated
Windows changes are untouched.

HA-003 catalog frontend continuation (2026-10-17): wired the permanent client/
panel to an explicit content-free catalog capability from the actual service
owner. Catalog/user item types and cursor scopes remain distinct; connection
replacement clears capability without forgetting an unresolved operation.
Mixed visible thumbnails/selection load originals through original point reads,
never user get/edit/delete. Reserved-name Save previews the captured original or
active replacement before explicit confirmation, then binds that review and
immutable draft to replace_original. Generic user saves remain supported.
Original hide/move/purge/restore/new-category drag use dedicated generation-fenced
commands; mixed sorting retains complete metadata permutations. Immutable names
cannot be renamed. Restore-original is Cancel-first and discloses replacement
archiving. Five session undos retain typed references only and refuse an original
undo that could silently archive a later replacement. Lost replies retain explicit
same-token reconciliation/retry, without new work or optimistic content updates.
Pinned lint/format/contracts and all 319 foundation tests pass without failures/
skips. All 85 offline frontend tests pass, including typed reads/routing, stale
reviews/links, captured replacement replay, cross-category drag, atomic new-category
move, Cancel-before-restore and original undo. The HA status assertion was updated
but isolated HA/browser tests were not executed. No new SQL schema or record
mutation rules were introduced in this UI pass; the previous twelve required
storage workloads through 5k remain the latest scale evidence, not rerun here.
Shared lifecycle traces establish the admitted WPF/HA behavior subset, not full
UI parity. Complete Windows category identity/reused-name recovery parity remains
explicitly unestablished by the shared category contract.
Next offline: conservative fresh-catalog first-use/host selection while preserving
existing user-only stores, followed by isolated installed-interface checks. The
actual host still creates schema four; this is not yet an installed catalog UX.
No live HA/API/key/configuration/restart, physical board, demo update, commit,
Git push or CI access occurred. All accumulated candidate work is uncommitted;
unrelated Windows changes are untouched.

HA-003 catalog worker-command continuation (2026-10-17): added a separate bounded
catalog wire adapter selected by explicit repository type inside the existing
single-worker service. The default installation host still constructs the
schema-four user-only owner; neither host selection nor frontend was activated.
Combined item summaries identify originals versus user saves and retain separate
cursor scopes. Explicit original point/review/name lookup and captured-review
replacement preserve immutable installed payloads and generation/revision fences.
Legacy user command/cursor allowlists remain unchanged; shared parsing helpers
retain duplicate/unknown-member, complete-message, size and decimal-counter checks.
The safe WebSocket error allowlist now includes catalog confirmation/review/
lifecycle codes without changing admin/lease/privacy behavior.
Candidate category/name point reads now serve the adapter; name lookup retains
the Flagship filter needed by the existing active-name index. Virtual Playground
read/publication reuses the same owner and changes neither Library generation nor
catalog/user content. Seven new SQL wire/injected-host/service tests cover typed
original/user responses, review/restore/replay, legacy isolation, stale/malformed
requests, exact counters above JavaScript's safe integer, worker-thread parsing,
normal shutdown and caller cancellation with retained ownership/reconciliation.
Final pinned lint/format/contracts and all 318 foundation tests pass without
failures/skips; all 71 unchanged frontend tests and all twelve required regular/
concentrated user/catalog storage workloads through 5k pass within unchanged
guards. This is offline injected-host evidence, not installed HA
WebSocket/browser behavior, first-use adoption or a deployed catalog Library.
Next offline: catalog-aware Library client/panel and first-use/host selection,
then isolated runtime/installability checks before the separately approved pilot.
WPF BACK-061 remains backlog-only. No real HA/API/key/configuration/restart,
board, static demo update, Git push or CI access occurred. All candidate work
remains uncommitted; unrelated Windows changes are untouched.

HA-003 catalog WAL/combined-scale continuation (2026-10-17): added committed-WAL
backup coverage with a retained reader so journal pages cannot disappear before
the copy. The first fixture lacked that reader and failed to retain a WAL file;
the focused corrected test passes, proving the backup includes newly committed
replacement data and corrupt-source rejection preserves main/journal bytes and
creates no target. This is not a switch from the default DELETE policy or a
WAL/power-loss crash certification.
Added required combined catalog/user regular and concentrated-order probes to
the existing network-free storage gate at 1k/2.5k/5k, alongside all existing
user-only cases. Combined baseline sizes include thirty originals and the
remaining synthetic user records. Regular probes stream exact active/Deleted
identities, compare category/global counts, exercise replacement/overwrite/replay
and reopen verified backups. Concentrated probes reject incomplete/duplicate/
foreign/stale orders, then verify mixed original/user identity/revision ordering,
same-token replay and no-op generations. A gate contract requires all four
workload families at every selected size. No larger recurring workload, content
cap, timeout bypass or relaxed memory/latency/semantic guard was introduced.
Final pinned lint/format/contracts and all 311 foundation tests pass with no
failures/skips; all 71 frontend tests and all twelve regular/concentrated user/
combined storage workloads pass. One Windows 5k combined sample: normal startup
0.706779s, traced startup peak 1251658 bytes, maximum traced point allocation
1238581 bytes and mixed reorder commit 1.275154s. These are local observations,
not whole-process memory, HA Green, Linux or UX SLA claims.
At the owner's corrected instruction, WPF hardening was added only to the parent
backlog as BACK-061 (P2); Windows repository text policy/diff checks pass. No WPF
source changes or .NET builds were performed. HA remains the active implementation.
Next offline: candidate-aware host/command/frontend wiring and isolated runtime
checks before the separately authorized real-data pilot. Static demo and live
HA integration/database are unchanged. No HA API/key/configuration/restart,
physical board, Git push or CI access occurred; all candidate work is uncommitted.

HA-003 catalog crash/backup continuation (2026-10-17): added candidate-specific
startup recovery only after SQLite's rollback-required error and the existing
file's application/schema header guard. Native rollback is followed by query-only
full semantic validation; other errors cannot reopen writable or admit/reset data.
The default schema-four guard remains selected by its unchanged public API.
Candidate backup holds a fully validated source snapshot through the native copy,
then semantically validates the copied collection/generation, catalog, user data,
Playground and receipts before reporting success. Targets are exclusive; failed
or interrupted copies remain preserved and unacknowledged. Default copy timeout,
step size and storage policies are unchanged.
New owned child-process fixtures force real abrupt exits before/after COMMIT,
after archive/detach/category writes and during backup. Reopen proves coherent
links/payloads, pending/committed receipt handling and once-only retries. Additional
tests cover header/error-specific guards, validator DML rejection, verified copy
reopen, deadlines and overwrite/source preservation. Pinned lint/format/contracts
and all 307 foundation tests pass with no failures/skips; all 71 frontend tests
pass. Required regular/concentrated 1k/2.5k/5k user-store scale regressions also
pass within unchanged guards. This is not physical power-loss or candidate
WAL/combined-scale/installed-HA evidence.
Next offline: additional catalog backup/journal coverage and combined workloads
through 5k, then host/command/UI wiring and isolated installation checks.
No HA/API/key/configuration/restart/demo/device access, Git push or CI occurred.
All candidate changes remain uncommitted; unrelated Windows edits are untouched.
An owner-requested read-only WPF comparison found transactions, generation fences,
serialized workers, corruption/schema admission and verified migration backups;
its storage tests cover injected disk-full/lock/permission/migration failures.
No equivalent abrupt-exit/operation-receipt suite was located in that review, and
the active editing service still hydrates a complete session. No WPF edits or
fresh WPF test execution were performed for the comparison.

HA-003 catalog receipts/combined reads (2026-10-17): added a separate opt-in
schema-five repository with mandatory read-only startup admission, same-thread
transactions, rollback, once-per-change generation and post-COMMIT results. It
never creates/upgrades/resets stores or registers with HA. Catalog commands use
an explicit allowlist and fingerprint namespace, reusing bounded token retention
and small result metadata. Original review and captured draft are both fingerprinted;
names/boards are never persisted in receipts. Retained retries return the original
result without another user/archive mutation; expired/mismatched tokens reject.
Candidate startup checks original-overlay receipt references alongside unchanged
user/category/purge-marker checks. The default schema-four API remains unchanged.
Combined metadata pages return at most 64 summaries plus a continuation fenced
by collection, query scope and generation. Active/Deleted originals, replacements
and user items share coherent category/global counts; purged originals are excluded
from ordinary Deleted, while archives of removed categories remain in global totals.
Explicit original/user point reads are separate from listing. Payload-denied SQL
tests prove item/category/count queries do not read board payload columns.
Pinned lint/format/contracts and all 300 foundation tests pass with no failures/
skips; all 71 frontend tests pass. New tests cover lost replies, rollback, concurrent
same-token execution, expiry, review/draft binding, no-op generations, cursor
scope/staleness, count consistency and schema/loop/default-API isolation.
Required regular/concentrated 1k/2.5k/5k user-store regressions pass within the
unchanged guards. This does not yet establish combined catalog-scale or
crash/power-loss/backup evidence.
Next offline: candidate-specific crash recovery/admission and coherent backup,
then combined workloads through 5k before host/command/UI wiring and isolated HA
installation checks. A hot journal currently fails closed; no recovery fallback
is enabled. All accumulated candidate changes remain uncommitted. No Git push,
CI, demo update, HA API/key/configuration/restart, installed database, physical
board or unrelated Windows edits were touched. See docs/LIBRARY_CATALOG_STORAGE.md.

HA-003 persistent catalog lifecycle/category continuation (2026-10-17): added a
record-oriented domain mutation owner, reusing user-record rules rather than
serializing the memory reference. Explicit reviews fence the existing complete
preview, catalog/overlay/user revisions and generation. First/repeated replacement,
rename-away, linked delete/recovery/purge and restore-original now operate on the
schema-five candidate in owned temporary transactions. Original names remain
reserved; detached recovery probes the reserved namespace and never overwrites a
newer item. Original IDs cannot be allocated for users. Prior replacement content,
capture/category/rank metadata and recovery IDs are retained.
Implemented metadata-only mixed original/user ordering, no-op/stale membership
guards, atomic new-category moves, and category keep/empty/delete with hidden/
purged assignment handling and identity-safe category recreation after name reuse.
Actual SQL/reopen tests consume all 21 shared lifecycle steps and all four declared
Python category cases, comparing complete retained boards, metadata and links.
Additional injected failures after archive, detach, rank updates and category
changes roll back every record; invalid clock/identity/review/order inputs preserve
file bytes. Pinned lint/format/contracts and all 288 foundation tests pass with no
failures/skips; all 71 frontend tests pass. Required regular/concentrated
1k/2.5k/5k user-store regressions pass within unchanged guards; this is not yet
combined catalog-scale evidence.
No source contracts, Windows edits, runtime schema selection, HA commands, host,
frontend or demo were changed. The candidate remains uncommitted with the preceding
foundation; no Git push, CI, live HA/API/key/configuration/restart or board access.
Next offline: candidate-aware receipted repository admission and combined bounded
pages/counts/original views, then crash/backup/5k combined evidence, host/command/UI
and isolated installation checks. Drag sorting and bundled graphics still precede
the separately authorized real-data pilot. See docs/LIBRARY_CATALOG_STORAGE.md.

HA-003 persistent catalog foundation (2026-10-17): added an explicitly opt-in
fresh-file schema-five candidate, with an authenticated immutable registry and
local visibility/category/order/replacement-link records. Original boards and
variants remain package-owned; SQL stores no original payload copies. Reused the
full existing read-only validator with explicit candidate admission, preserving
the default schema-four runtime and all its checks. Added transaction-local
original hide/move point primitives with revision/generation fencing and exact
no-ops. No runtime command, host, frontend, migration or installed-store activation
is enabled. Nine synthetic temporary-store tests cover reopen, rollback, stale/
Boolean fences, corruption/baseline rejection, reserved-name/link validation,
transaction/event-loop guards and unchanged existing stores. Final foundation
lint/format/contracts and all 277 tests pass with no failures/skips; all 71
frontend tests also pass. Required regular/concentrated 1k/2.5k/5k user-store
storage regressions pass within unchanged guards; these are not catalog-scale
results. See docs/LIBRARY_CATALOG_STORAGE.md for the candidate boundary.
Previous approved HA reference/import work was committed locally as ee620d2;
this new SQL candidate remains uncommitted. No Git push, CI, demo update, HA API,
key/configuration/restart, production-data or board access occurred.
Next offline: atomic catalog replacement/recovery/category/order commands and
reserved-name-aware user admission, then receipts, combined bounded pages/counts,
crash/backup/5k catalog evidence and bundled Library UI/drag integration before
the separately approved real-data pilot. Drag sorting and bundled graphics remain
required before that pilot. Unrelated Windows edits remain untouched.

HA-003 category-removal/recovery continuation (2026-10-17): implemented staged
mixed original/user category removal in the offline reference. Keep/empty moves
all original assignments (including hidden ones) to Saved while prior Deleted
users retain category identity; delete hides originals/archives active users with
one UTC timestamp. Original recovery, first replacement and rename-away stage
category recreation with identity/position preservation and collision-safe names.
Clock/identity/metadata failure preserves every record and leaves no empty category.
Added authoritative category/order specification, four declared shared
cases and an actual Windows subset consumer: all 142 focused Playground/catalog
tests and the Release analyzer build pass with no warnings/errors/failures/skips.
After explicit approval, only the three shared specification/vector/test files
were committed locally in VestaHome as 8ee14c1; unrelated Windows edits remain
untouched. HA imports that complete revision through its hash-locked importer;
all prior contract bytes remain unchanged. The required independent Python
consumer now passes all four cases from real pinned snapshots, not patched
candidate input. The complete offline foundation gate passes all 268 tests with
zero failures/skips, lint/format and contract checks. Complete Windows reused-
category identity parity is explicitly not claimed. Final checks pass: all 71
frontend tests and regular/concentrated 1k/2.5k/5k storage regressions within the
unchanged guards. This is user-store regression work, not a durable-catalog
benchmark. The matching reviewed HA pass is approved for a local-only commit.
Next: review/admit the persistent overlay schema/transactions/receipts and bounded
combined pages/counts before wiring bundled Library UX. No Git push, CI, native
UI, hosted demo update, HA API/key/configuration/restart, installed store or board
access. All unrelated Windows edits remain untouched and unstaged.

HA-003 continuation/visual-preview request (2026-10-17): all eleven public static
demo files were checked against source 8977cc3602e8's existing package and matched
SHA-256; no frontend source changes exist since that upload, so no replacement
was needed. The live review URL remains /local/vestahome-preview/index.html?
review=8977cc3602e8. This was public static-file verification only, not HA API or
installed storage access. The newer lifecycle/ordering work is not visible there.
Extended the independent offline catalog memory reference with provisional
combined original/user views and exact ordering, original metadata moves, category
rename/order, custom-slot preservation through replacement/restore, and atomic
drag-to-new-category. Added nine tests for payload/identity preservation, stale/
invalid/duplicate/hidden-ID permutations, no-op generations, Saved protection,
bad identity admission and new-category atomicity. Original-category removal and
removal of user categories referenced by hidden originals remain blocked.
Pinned lint/format/contracts and all 259 foundation tests pass. Required regular
and concentrated 1k/2.5k/5k storage regressions pass within unchanged guards. This
is user-store regression evidence, not a new durable-catalog scale result.
These additional reference methods still need shared trace admission; no combined
SQL query, durable overlay/schema change, runtime command or UI wiring is implied.
Next: finish that shared category/order/removal admission, then persistent overlay
transactions/receipts, combined pages/counts and actual Library UI/drag integration
before the required isolated checks and real-data pilot. Current HA work remains
uncommitted; no repository push, CI or live configuration/integration/board action.

HA-003 catalog lifecycle continuation (2026-10-17): locally committed only the
three new authoritative lifecycle specification/vector/test files in VestaHome
as 0c9b322, after explicit approval. All 141 focused Windows Playground/catalog
tests pass; Release analyzer build has zero warnings/errors and no required
failures/skips. The exact source subset is hash-imported into HA without changing
any prior contract bytes. Added an independent pure memory reference for original
name reservation, explicit replacements, archive-preserving repeated overwrite,
rename-away, linked deletion/recovery and original/user purge. All four shared
traces (21 steps) pass in both implementations with full retained-board checks.
HA lint/format/contracts and all 250 foundation/71 frontend tests pass. Existing
user-only recovery is reused through one naming-policy hook; SQL/HA/runtime/UI
owners are not changed or wired to the memory reference. Catalog category/move/
order commands remain explicitly outside that reference's admitted scope.
Next: admit the remaining original category/order behavior, then persistent
overlay/schema admission, atomic mutations/receipts, combined counts/paging and
UI/drag before the required synthetic/isolated checks and real-data pilot.
HA changes remain uncommitted in this continuation. No Git push, hosted CI,
native UI, Green demo/integration/database update, keys, restart or board access.
Unrelated Windows changes remain unstaged and untouched.

Shared catalog data admission (2026-10-17): source-local commit f49bcfe freezes
seven categories, 30 original boards and 48 complete color variants, with a
passing Windows Release generator/catalog comparison test. HA imports that exact
committed manifest and specification through the hash-locked importer; all prior
contract bytes remain unchanged. Added strict immutable domain parsing, packaged
data integrity and independent motif/invalid-input checks. No runtime catalog,
SQL/overlay activation or Green installation is implied. Next: shared original/
replacement/hide/recovery behavior and vectors, then transactional overlays and
combined Library paging/counts/drag/UI before the real-data pilot. Local-only
catalog commits are explicitly approved; no repository push or CI is authorized
for this pass. Existing unrelated Windows changes remain untouched.
Validation: pinned local lint/format and contract integrity pass; all 240
foundation and 71 frontend tests pass with no failures or skips. Windows focused
Release validation passed its one catalog comparison test. This data-only slice
does not change storage; the preceding regular/concentrated 1k/2.5k/5k evidence
remains separate, not a new catalog-overlay scale result. No hosted browser or
live integration validation was run.

Owner requested a static preview upload and continuation of catalog work. Added
matching Graphics drag interactions to the explicit memory-only review adapter
so visual testing can cover item/category ordering, cross-category moves,
Cancel/confirm new-category moves and keyboard alternatives. The shared insertion
helper is reused; no fake receipt/storage parity is claimed. All static files
remain the same eleven-file allowlist. Local 234 foundation/71 frontend tests pass.
Built committed source 8977cc3602e8f7886dae7d8de93b7a4d8bcfe138 (archive SHA-256
a27dbc791b7cecefb6ff67599b311d1d01f281beded78712a36681082b86596e), backed up
the existing eleven files under artifacts/private-preview/backups/
before-8977cc3-a576fc72eaf5485c8e8ddbd92ae80b9c, and updated only Green's
www/vestahome-preview static files. Every deployed/public static-response hash
matches the package manifest. Review identity: 8977cc3602e8. No HA API/key,
integration/database install, configuration/restart or physical-board access.
Source was committed locally for the clean-source packager; no Git push or CI
inspection/run was performed. Browser interaction remains owner/isolated-check
evidence to collect, not established by static byte/hash verification.

Owner priority correction (2026-10-17): drag sorting AND bundled graphics are
required before the first real-data permanent Library UX pilot. They must not be
deferred until after installation/user saving. Catalog source inventory is 30
committed WPF presets across seven categories; the portable manifest, identity/
replacement behavior and vectors remain an explicit admission gate. See
docs/LIBRARY_CATALOG_ADMISSION.md for the ordered offline plan through pilot.

HA-003 user drag sorting pass: implemented before/after item and category drops,
complete generation-fenced metadata permutations, protected Saved handling,
cross-category moves, internal-only drag state and explicit naming for drag-to-
new-category. The latter uses one private transaction/receipt for category and
item, preserving identity/rank/payload and preventing partial empty categories.
Keyboard Move/Up/Down and the new-category action remain available; cancellation
and external drops do not mutate. Added pure insertion/stale-drop tests,
transaction rollback/replay/lost-reply tests and isolated browser scenarios.
Local lint/format, 234 foundation/69 frontend tests and every required regular/
concentrated 1k/2.5k/5k storage workload pass. No required failures/skips and no
validation gates were weakened.
Browser interaction remains unverified; CI was not inspected/run, and no live
HA/key/board/preview deployment or commit/push was performed. Next mandatory
feature: shared bundled-catalog admission, then immutable originals/replacement
overlays, combined paging/counts/drag/UI and targeted verification before pilot.

HA-003 category rail/counts and owner UX follow-up (2026-10-17): implemented the
bounded permanent category sidebar with All, paged categories, one retained
off-page selection and protected Saved last. Optional indexed active/Deleted
counts share the category page's SQL snapshot and use decimal-string counters;
global totals include archives from removed categories. Item/count generations
must agree before enabling the rail; stale/failing reads clear counts/targets.
No board payload scan, schema change, stored counts, queue or new dependency.
Existing category paging/picker and keyboard ordering remain available. Added
pure client/rail tests, lifecycle/payload-denial storage tests, counted-page scale
measurements and isolated browser acceptance cases (not executed in this pass).
Also narrowed demo/permanent Save to 320 pixels, slowed local transition Preview
threefold without changing publication timing or virtual Current, and retained
the combined native date/time picker per the owner's explicit preference. The
pending Preview transition border remains included. Local lint/format, 231
foundation/67 frontend tests and all regular/concentrated 1k/2.5k/5k storage
workloads pass. At 5k, the counted 32-category page measured about 5.4 ms and
13.3 KiB peak traced Python allocation on this machine, within unchanged guards;
this is synthetic local evidence, not Green performance or browser rendering.
Owner requested ignoring CI for now; no hosted CI, commit/push, Green demo update,
integration install, HA API/key/configuration, restart or board access this pass.
Owner requested the full path to real permanent-item UX testing after this pass.
Recommended next: targeted isolated installed-mode UI verification when resumed,
then an exact-source private pilot package; review target HA baseline and the
documented unresolved upstream WebSocket lifecycle deployment gate before any
installation decision. Obtain explicit backup/copy/restart approval, install only
the integration, set up no-key Playground and test real user Save/load/edit/
overwrite/category/delete/recovery operations plus reload/restart persistence.
The store is integration-private SQLite on HA, not the Recorder/history database.
Use the owner's authenticated UI or a task-supplied key if separately needed;
never retrieve a local HA key. Owner subsequently required drag sorting and the
bundled catalog BEFORE this pilot; see the newer checkpoint/plan above. Schedules/History/sync/search/AI/
mobile/public distribution remain separate or deferred.

HA-003 Preview transition border follow-up (2026-10-17): added the theme divider
border and secondary background to Preview transition/Stop, preserving existing
geometry and focus treatment. Added a computed-border browser assertion; hosted
preview remains unchanged until the next authorized update. All 63 frontend tests,
test-source lint/format and diff checks pass; browser rendering remains unverified.

HA-003 compact command-row follow-up (2026-10-17): owner requested a shorter
Publish, a wider expanded transition menu and right-aligned tuning numbers.
Publish now uses only the 44-pixel bottom action track (also when wrapped);
now/schedule shares the input track instead of inflating the shared label row.
The expanded menu prefers 360 pixels independently of the compact closed picker,
bounded by viewport space. Step size/Delay text is right-aligned with unchanged
equal widths, 32-by-26 steppers and integer limits. Expanded the existing isolated
Chromium/Firefox geometry assertions for these requirements. The editable heading
now consumes the existing pinned WPF Playground literal through the label importer;
transition/Library Preview wording is unchanged. The temporary schedule summary
also uses canonical picker display names, shared tuning labels, explicit delay
units and spaced, wrapping segments instead of raw strategy names. The schedule
dialog places Date and time/Repeat on one 2:1 row, with Repeat on the right and
Board full width above; very narrow viewports stack the inputs without overflow.
Added isolated browser geometry assertions for the shared row. Local validation
passes: 228 foundation and 63 frontend tests, lint/format, pinned-label integrity
and diff checks. The expanded browser geometry assertions have not yet run in CI.
Owner requested uploading the preview for testing: built committed source
4bacf926943c0b682262a7904f8e8df8e231ca51 and replaced only the eleven static demo
files, after a verified local backup under
artifacts/private-preview/backups/before-4bacf92-96172a8c30a64f179b885f02f997272b.
All deployed files and unauthenticated static HTTP responses match the package
SHA-256 manifest; archive SHA-256 is
ff23e2a427bb34cbbedd3ba93308dbe805f4c7153c5a8baa4b274bc43d87a9b6.
Review URL identity: 4bacf926943c. This is a locally tested static UI review,
not completed hosted browser verification or an installed integration/Library.
No HA API/key/configuration, restart, database or physical board access occurred.

HA-003 virtual Current animation and command-row refinement (2026-10-17):
added a separate visual Current owner reusing the shared logical timeline and
existing cancellable player. It animates accepted virtual changes only; initial
load/reconnect and context/finish replacements snap, status/editor changes do not
restart, newer targets start at the rendered frame, and stale callbacks are fenced.
Reduced-motion mode settles the accepted final board without replay. Detach,
target/connection changes and unavailable/unloaded streams cancel owned timers;
media listeners are explicitly removed. Durable Current/copy/export and draft
history remain independent. The coordinator publishes a defensive, bounded
in-memory transition hint only after accepting a commit; startup/Refresh clears
it, failed/unknown commits cannot advertise it, and physical snapshots are
unchanged. No schema, protocol mapping, dependency or live HA/key/board changes.

Owner additionally requested Preview below the tuning inputs, bottom-aligned with
the dropdown and a shorter inline Publish, plus equal input widths and usable
steppers. Shared grid/subgrid tracks now own that geometry; explicit 32-by-26
up/down buttons preserve the same integer limits and disabled Classic behavior.
Added deterministic visual/session tests, expanded isolated HA commit/hint tests,
actual browser virtual publication/supersession/reduced-motion/detach/target/unload
checks, and desktop geometry/stepper assertions. Local lint/format, 228 foundation,
62 frontend tests and every required regular/concentrated 1k/2.5k/5k workload pass.
Implementation source 5f4c9b2 passed all five jobs in
[run 39075930126](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39075930126):
228 foundation/62 frontend per Windows/Linux lane, all required scale workloads,
225 isolated HA, 7 HTTP and 94 Chromium/Firefox cases. No required failures,
warnings or skips; no gates were relaxed.
With the owner's explicit eleven-file approval, backed up existing static files
locally under artifacts/private-preview/backups/before-5f4c9b2-b5b9a5d408f648ae9e9d0d3fb6bbf2a9
and replaced only the eleven demo files in Green's www/vestahome-preview.
All source, deployed and public static-response SHA-256 values match the reviewed
archive (774ab85dfd6841eadfaa09311e73f2a8dd81d90f36c34cce0bacc6be995428b8).
Hosted review identity: 5f4c9b29b45a. The demo remains disconnected/memory-only;
no permanent Library/integration install, HA API/key/configuration, restart or board
access occurred. The installed Current lifecycle evidence is isolated CI only.
Next offline items: category rail/counts and drag sorting; bundled catalog requires
separate shared admission. Live integration installation/backup/restart still
requires approval. The owner's $0 GitHub budgets were not changed; the verified
run was not blocked. CI efficiency review (including documentation-only triggers)
is a follow-up, not permission to weaken required implementation verification.

HA-003 bounded user-only Graphics carousel pass (2026-10-17):
added a separate Graphics view over the existing user records, four rendered
thumbnails at a time within the existing 32-summary pages, explicit window
navigation and page-relative position. Saved/Deleted remain flat metadata-only
lists. The canonical read-only board renderer supplies thumbnails and detailed
Preview; accessible item names hide decorative thumbnail cell descriptions.
Visible payload reads are sequential, revision/lifecycle/category-checked and
collection-generation-fenced before rendering the batch. No partial stale batch,
payload cache, background queue, list-all API or optimistic destructive target.
Selection and transfer still fetch/revalidate independently; no draft/publish
side effect from browsing. Close/reconnect clears transient page/window state.
Pure tests cover the four-payload bound, sequential ownership and stale/detached/
failed read fences; isolated browser cases cover fetch counts, paging/navigation,
logical glyph/color rendering, unchanged draft/undoable transfer, stale generation,
minimum desktop bounds, keyboard delete/undo and session cleanup. No schema,
contract/dependency, Green install/static update, key or board access changes.
Local lint/format, 228 foundation/57 frontend tests and every required regular/
concentrated 1k/2.5k/5k storage workload pass. Implementation source 3b31478 passed
all five jobs in
[run 39074021458](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39074021458):
228 foundation/57 frontend per Windows/Linux lane, every required scale workload,
224 isolated HA, 7 HTTP and all 90 Chromium/Firefox cases; no required failures,
warnings or skips. No tests/gates were relaxed. The existing hosted demo remains
unchanged. Next offline priority: virtual Current animation and
lifecycle parity. Bundled catalog admission, category rail/counts and drag sorting
remain separate presentation/contract work; live install/backup/restart and the
expanded static bundle still require separate approval.

HA-003 category management and keyboard ordering pass (2026-10-17):
added revision-checked category rename, protected Saved-last pickers, empty-only
removal without confirmation and explicit Cancel/Keep items/Delete items for a
nonempty category. Captured generation/revision fences the whole removal; stale
confirmation requires reopening. Group archive remains durable Deleted, not five
single-board undo entries. Original-receipt reconciliation refreshes categories
and closes the nested modal only after confirmed commit. Keyboard-accessible
category/item Up/Down gathers a coherent metadata-only complete permutation in
bounded pages, never sorts only the visible page, and preserves the existing
5000-identity request budget without a content cap. Added pure budget/race/order
tests and isolated real-browser category/recovery/order/lost-reply scenarios.
No schema, imported contract, dependency, live HA, stored-key, board, hosted-demo
or installation/configuration changes. Local gates pass 228 foundation and 55
frontend tests, lint/format and every regular/concentrated 1k/2.5k/5k storage
workload. Corrected implementation source 2b1e424 passed all five jobs in
[run 39072575885](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39072575885):
228 foundation/55 frontend per Windows/Linux lane, every regular/concentrated
1k/2.5k/5k storage workload, 224 isolated HA, 7 HTTP and all 84 Chromium/Firefox
cases. No required failures, warnings or skips; no live installation evidence.
Review also added an async rename-focus regression test, retained Saved-last for
an off-page Move category and reduced ordering scratch data to ID/revision only.
Initial source c4caca1 passed all four Windows/Linux lanes plus isolated HA/HTTP;
82 browser cases passed and both engines exposed the already-corrected rename
focus regression. Both assertions pass in the verified follow-up without relaxing
or skipping them.
Remaining offline presentation priority: bounded carousel/thumbnails, then virtual
Current animation/lifecycle parity. Drag sorting and bundled catalog admission
remain separate; Green integration/backup/restart and expanded static deployment
still require separate authorization.

HA-003 permanent user-only Save/Library UI pass (verified 2026-10-17):
mounted the authenticated client independently of board selection/health. Added
complete-draft Save, cross-category collision preview/explicit overwrite, paged
Saved/Deleted lists and category picker, selected-board Preview, undoable transfer,
separate rename/move, category creation, Delete key, five deletion undos, restore
and confirmed purge. Protected Saved stays available without loading all category
metadata; item payloads are retrieved only on demand. Unknown outcomes retain the
original receipt through modal close/reconnect and expose explicit storage retry/
reconciliation/original retry, never a new automatic save. Busy controls/async
modal fences preserve draft/focus and prevent stale success. Shared frontend naming
consumer now serves both real and synthetic panels; production capabilities expose
the already admitted naming data. The disconnected demo remains memory-only and
uses its own explicit composition-root mode. New bundles contain eleven static
files, exceeding the prior eight-file approval; no HA Green update/install,
configuration/restart/API/key/board access occurred. Added isolated real-browser
acceptance cases rather than a new browser project/dependency. Current scope is
user saves and detailed list preview, not bundled catalog/carousel, category edit/
order/drag UI or complete Windows parity. Next: exact-source local/hosted evidence,
then remaining offline presentation increments. Live installation stays separate.
Initial UI source f8b4d2e passed all 12 new permanent-Library browser scenarios
across both engines (58 browser cases passed overall); 16 existing theme cases
exposed an editor-error locator now matching all five new modal error regions.
Scoped the editor assertion to main and added modal error-color checks, preserving
all theme/reset/focus assertions. Follow-up refinement prevents an old selection
remaining a destructive target after a stale read, limits recovered deletion undo
to the original open Library session, refreshes/closes nested edit/purge after
reconciliation, and clears stale empty-state text before unavailable admission.
Three pure panel-state tests complement a new real-browser stale-selection case.
Final implementation source e0a835a passed all five jobs in
[run 39070217120](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39070217120):
228 foundation/50 frontend per Windows/Linux lane, all required regular and
concentrated 1k/2.5k/5k workloads, 224 isolated HA, 7 HTTP and 76 Chromium/Firefox
cases, no required warnings/failures/skips. Local exact-source gates passed too.
Prepared only the source-identified package under ignored artifacts/private-preview/
e0a835a61755 (SHA-256 74cbc6807e7192e395544fbeccbd22a1d39adedc72b205d4dc6ed27f90134766).
It was not copied to HA; the hosted eight-file demo remains at c4f1ab22e7e9.

Next offline increments, in priority order (no live HA/key/board or owner visual
confirmation needed): category rename/removal and ordering presentation against
the existing atomic commands; richer user-item carousel/thumbnail presentation
with bounded retrieval; animated virtual Current parity and lifecycle checks.
Bundled catalog admission remains a separate shared-identity/vector gate.
Actual integration/private-database installation, coherent Green backup/restore
and restart need separate authorization. Replacing the newly expanded eleven-file
static demo also needs separate approval; no such action is implied by this pass.
AI, search, mobile, sync and distribution remain deferred/separate.

HA-003 authenticated permanent-Library command pass (verified 2026-10-17):
owner directed continuation on work requiring neither approval nor a board; visual
confirmation is not a prerequisite. Added independent admin-only status/retry and
bounded request dispatch through the existing single-worker service. Worker owns
strict JSON parsing/serialization and receipt-bound prepare/execute/reconcile;
all item/category lifecycle/order commands use the existing transactional rules.
Indexed collision preview spans all categories. Pages stay payload-free and bounded;
64-bit counters use decimal strings rather than unsafe JavaScript numbers.
Unknown fields/duplicate members/invalid inputs produce safe constant errors.
Connection-close leases prevent private late replies entering HA's closed-socket
debug logger; role/identity/owner/shutdown fences block stale responses while the
admitted SQL worker stays owned. No board entry, provider I/O, new dependency,
schema/import change, live HA/key/board/config access, install, restart or hosted
demo replacement. Added disposable SQL/worker and actual HA dispatch tests for
normal lifecycles, duplicate/stale inputs, unknown commit replies, cancellation,
disconnect/revocation/replacement, safe errors and failed-admission Retry.
Local gates pass 228 foundation, 47 frontend and all required storage sizes.
Initial source ceaf41a passed all four Windows/Linux jobs; isolated HA passed 221
cases and found three tests waiting only for foreground idle while WebSocket
responders are background tasks. The corrected tests explicitly await both
worker and lease completion before checking replies/restoring ownership; no
production timeout or gate changed. Added a pure frontend Library client with
immutable request capture, one local admission, full-precision receipt counters,
bounded response validation, reconnect fencing and explicit original-token
reconciliation/retry. Unknown or expired outcomes block new mutations rather
than allocating a replacement token. It is not mounted in the workspace yet.
Corrected source 0b56074 passed all five jobs in
[run 39068985678](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39068985678).
Evidence: 228 foundation/47 frontend per Windows/Linux lane, every required scale
size, 224 isolated HA, 7 HTTP and 62 Chromium/Firefox cases, no failures/skips.
Next: permanent frontend/controller wiring using this
command; deployment still needs separate authorization. AI/search/mobile/
distribution remain deferred. Visual review can happen independently.

HA-003 Playground/command-layout pass (verified 2026-10-17):
owner approved board-free onboarding and clarified that it must be WPF-style
Playground, not merely a Library-only label. Added a unique no-key virtual target;
real Flagship setup remains read-verified. Explicit virtual Publish commits one
bounded Current board in private schema four before success, with local revision/
timestamp, reload/backup/crash preservation and no physical I/O, saved item,
Library generation, History, schedule or sync side effect. Unknown replies require
explicit local Refresh; cancellation/unload retain/drain the admitted write.
Prior undeployed schemas are preserved/rejected, not silently migrated/reset.
Shared subscription ownership and transition preflight were extracted without
changing physical provider policy. Virtual labels/status never claim device
observation/readback. Animated virtual Current interpolation remains a follow-up;
existing simulated transition Preview still works.

Rebuilt the command grid to follow WPF placement: Clear/Library left; Alignment,
Transitions, Publish center; schedules/history, save, Settings in a vertical right
rail. Shared subgrid tracks align actual controls/action bottoms, not wrappers.
Removed duplicate Preview-heading actions and the demo's extra Publish-footer
management button. Reuse existing memory-only review dialogs in those slots;
installed unimplemented actions stay disabled, Settings links to HA configuration.
Expanded generated labels from the same authenticated pinned WPF blobs, not
uncommitted parent edits. Added real-target/virtual publication tests and existing
Chromium/Firefox geometry checks at 1280/1024/800 desktop widths. No new dependency,
live HA API, stored key, board or production config/data access during validation.
The separately approved static-only Green update is recorded below.
Local strict gates pass 221 foundation/40 frontend cases, plus all required
1k/2.5k/5k startup/backup/page/order workloads; no required failures/skips.
Local rendered review caught the static demo's missing HA icon-component owner:
right-rail icons are now inline SVG with visible theme fallbacks. Closed transition
selection is graphic/name only; option descriptions remain available when open.
Virtual failure/retry wording refers to local Current, and successful explicit
Refresh clears the stale failure outcome without replaying publication. Updated
the demo schedule-count assertion to its icon's accessible name, not removed text.
Initial source 569fc2c passed all foundation/frontend/storage/HA/HTTP checks;
browser checks exposed old tab-order/text expectations after the command move
and a new test's tuple-fixture unpacking error (50 browser cases passed). Corrected
the tests to assert the new Clear-first keyboard sequence and icon accessible
name, retaining focus/theme and publication checks without changing timeouts.
Corrected source c4f1ab22e7e9 passed all five jobs in
[run 39067511161](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39067511161):
221 foundation/40 frontend per Windows/Linux lane, all required regular and
concentrated 1k/2.5k/5k workloads, 208 isolated HA, 7 HTTP and 62 Chromium/Firefox
cases, no required failures/skips. Prior-source failures remain above as evidence;
no assertion, deadline, isolation or quality gate was weakened.

After that exact-source CI passed, owner-approved backup/replacement updated only
the eight static demo files in HA Green's www/vestahome-preview directory.
Verified originals are retained locally under ignored artifacts/private-preview/
backups/before-c4f1ab2-4e57945185c142b89109b6106116b4c6. All eight share hashes and
HTTP 200 response bytes match PRIVATE_PREVIEW.json from source c4f1ab22e7e9.
Archive SHA-256: c36064d3fd3ac51aa02666b988b6f949d68b4320af6262b9d84380ed6e3dc98e.
Hosted source banner and command-row rendering were checked in the in-app browser;
the owner's Windows/Firefox visual confirmation remains distinct evidence.
Preview URL: /local/vestahome-preview/index.html?review=c4f1ab22e7e9.
No integration/database installation, configuration change, HA restart, API/key or
board access occurred. Hosted Library/scheduling remain memory-only prototypes;
the durable virtual Playground was tested only in isolated HA, not installed on
Green. Owned temporary localhost review servers were stopped.
Next: owner visual review, then authenticated permanent Library commands/UI
(offline implementation/isolated CI; no live HA needed). Actual integration/private
store installation and backup/restart validation require separate authorization.
Animated virtual Current remains open. Mobile, AI, search and distribution remain
deferred.

HA-003 HA-owned Library lifecycle pass (verified 2026-10-17):
domain setup now retains one executor-backed Library owner and normal-stop drain,
independent of board entry unload/removal. Private path is config/vestahome/
library.sqlite3, never www, Recorder, another integration's .storage or a Windows
database. First use requires exclusive private-directory creation; an existing
directory with missing/partial/invalid/unsupported data is never silently reset.
Directory/database redirects are rejected; failed admission retains safe status
without disabling unrelated board features. Stop closes admission, waits up to
60s within pinned HA's stop budget, and retains ownership on incomplete drain.
Tests cover fresh/reopen, interrupted creation, missing/foreign/future data,
type/permission/loop guards, singleton setup, cancellation, board removal and
normal/timeout drain. Initial source 73a9c91 exposed a test-double signature error
in the isolated stop-timeout case (page_items supplies keyword arguments); 201
other isolated HA cases passed. The first correction still let the harness execute
the MagicMock on-loop; use a real synchronous replacement and assert worker-thread
identity. Production timeouts/admission and quality gates are unchanged. Local strict gates pass 216 foundation/39 frontend cases and
all required scale sizes. No new dependency, Library command/UI, board-free onboarding,
live HA/key/board access or Green deployment. Next: authenticated command boundary
and durable frontend; live installation/backup/restore requires separate approval.
Corrected source eec8fd2 passed all five jobs in
[run 39066283114](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39066283114):
216 foundation/39 frontend per Windows/Linux lane, every required scale size,
202 isolated HA, 7 HTTP and 54 Chromium/Firefox cases, no failures/skips.

HA-003 exact-order/storage-fault pass (2026-10-17): admits complete 5000-UUID
permutations within 256 KiB without partial ordering, silent chunking or a Library
capacity cap. Required 1k/2.5k/5k concentrated-category probes verify every revised
member, original receipt replay, no-op preservation and semantic readmission.
Local 5k admission/commit took 0.089/0.778s, under 1 MiB traced Python each (not
native/RSS or HA Green evidence). Actual SQLITE_FULL quota tests cover atomic
overwrite rollback/same-token retry and source-preserving failed backup. Abrupt
restore tests cover rollback of category recreation and lost post-COMMIT replies.
Local foundation: 209 passed, no skips. Source 8382eff passed all five jobs in
[run 39064932628](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39064932628):
209 foundation/39 frontend on both Windows/Linux lanes, every required scale and
concentrated-order size, 197 isolated HA, 7 HTTP and 54 Chromium/Firefox cases,
no failures/skips. See LIBRARY_STORAGE_VALIDATION.md for bounds and exclusions.
No live HA, stored keys, board, production data or preview deployment. Next:
integration-owned first-use/lifecycle and authenticated commands, then durable UI;
Green installation/backup/restore checks still require separate approval.

HA-003 scale-ceiling update (2026-10-17): owner reduced the recurring maximum
test workload to 5000 items (anticipated maximum about 2500). Required sizes are
now 1000/2500/5000 in the same Windows/Linux CI lanes. This is a test ceiling,
not a product capacity limit; no content trimming or eviction. Historical 10k/50k
measurements below remain evidence, not current test requirements. Integrity,
memory, deadline, crash/recovery and no-skip gates remain unchanged. All three
local sizes passed; the 5k sample used 21.56 MiB with 1.22s normal startup and
93 KiB peak traced Python allocation (not native/RSS). Full local gates pass
205 foundation/39 frontend tests. Source 3524317 passed all five jobs in
[hosted run 39063393647](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39063393647):
all 1k/2.5k/5k sizes and 205 foundation/39 frontend cases on each Windows/Linux
lane, 197 isolated HA, 7 HTTP and 54 Chromium/Firefox cases, no required failures/skips.
No live HA, keys, board or Green
changes. Next remains bounded ordering beyond 512 IDs and remaining storage fault
checks, then authenticated HA commands/UI, followed by separately approved Green
installation/backup/restore checks.

HA-003 Library scale/crash pass (2026-10-17): added the required network-free
1k/10k/50k temporary-store gate to both Windows/Linux foundation lanes. Measures
normal/traced startup, bounded first/continuation/deep pages, exact complete
active/Deleted traversal, filled receipt history, real receipted mutations and
coherent backup/reopen. Local 50k sample: 217.5 MiB file, startup 11.88s, first/deep
pages 13.1/10.9ms, peak traced Python startup allocation 106.9 KiB (not native/RSS).
Ten abrupt-child/recovery-guard tests, three probe/policy cases and two backup-
budget tests bring the local foundation count to 205; all pass, as do 39 frontend
cases and all three scale sizes. Real hot-journal tests exposed read-only admission's recovery gap;
only SQLITE_READONLY_ROLLBACK plus valid existing private header/schema can now
request one native SQLite rollback, never reset/migrate or manually alter journals.
See LIBRARY_STORAGE_VALIDATION.md for reproducible commands, bounds and exclusions.
Initial source 38a9c8e passed Linux scale/crash, but Windows 50k backup exceeded
the prototype two-second copy budget in run 39062210832. The runtime default is
now a bounded 30 seconds, with explicit positive overrides up to 60; original
short-budget/default expiry and invalid-budget tests preserve incomplete/backup
retention behavior. No workload, memory, warning, integrity or no-skip gate was
removed. Source 0332163 passed all five jobs in run 39062814030; current
workloads/verification are owned by the newer checkpoint above. No live HA, keys, board
or preview deployment. Next: resolve bounded ordering beyond 512 IDs before
activating large-category ordering; then authenticated HA ownership/commands/UI.
Green hardware/backup/restore validation remains separately authorized. Process
crashes are not proof of power-loss, disk-full or damaged-media recovery.

HA-003 startup and async Library ownership pass (verified 2026-10-17): added read-only
semantic admission for the private schema/records/receipt window using bounded
identity batches, one board decoder and a cooperative deadline. Corrupt/missing/
old-schema stores are preserved, never initialized/reset as an empty success.
Added an unwired loop-affine service with startup readiness, one retained executor
job, immutable argument snapshots and no waiting queue. Caller cancellation or
shutdown timeout cannot cancel SQL, release admission or claim rollback; detached
safe outcomes avoid shielded-exception logging. Close drains and remains closed.
Domain conflicts/invalid names remain usable; storage failures require explicit
readmission. No new dependency, schema migration, production path or HA registration.
Twenty-two new foundation tests cover semantic corruption preservation, valid
recovery/receipts/statistics, real worker cancellation before/after COMMIT, busy
admission, detached failure privacy and startup/close cancellation/timeouts.
Local pinned gates pass 190 foundation/39 frontend tests, no failures/skips.
Two additional isolated HA tests exercise the real host executor/loop.
Implementation 37f6644 passed all five jobs in
[hosted run 39060222976](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/39060222976):
190 foundation/39 frontend tests on each Windows/Linux lane, 197 isolated HA,
7 HTTP and 54 Chromium/Firefox cases, no failed/skipped required tests.
No live HA, keys, board or preview deployment.
Next: 1k/10k/50k performance/resource and crash/recovery evidence,
then authenticated HA ownership/commands/UI wiring; live Green validation stays
separately authorized.

HA-003 bounded retry receipts and paging pass (2026-10-16): private schema three
adds request-bound reserved operation tokens, atomic original-result metadata and
a latest-256 reservation window. Expired tokens reject rather than silently replay;
retries return original IDs/revisions/generation even after subsequent item changes
or purge. No raw names/boards in receipts. Bounded generation/scope/collection-fenced
keyset pages return metadata only; maximum 64 entries, no OFFSET/list-all. Explicit
request/result/reorder budgets are documented in LIBRARY_DESIGN.md as provisional
engineering bounds, not collection capacity or a frozen HA/sync protocol.
Fifteen new disposable-store tests include actual post-COMMIT lost acknowledgement,
same-token concurrency, rollback/pending, all command outcomes, eviction/expiry,
reopen/backup, malformed requests/cursors and equal-rank ties. The new event-loop
guard test uses a fake running-loop indicator because a real Windows loop opens
an internal socket forbidden by the unchanged offline gate. Local pinned gates
pass 168 foundation and 39 frontend tests, no failures/skips. Implementation
bc56fba passed all five jobs in
[hosted run 38996196064](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38996196064):
168 foundation/39 frontend cases on each Windows/Linux lane, 195 isolated HA,
7 HTTP and 54 Chromium/Firefox cases, no failed/skipped required tests.
No live HA, keys, board or preview deployment.
Next: semantic startup validation and async admission/cancellation/drain, then
scale/crash/resource measurements before authenticated command/UI wiring.

HA-003 durable user-record mutation pass (2026-10-16): continued the approved
private SQLite candidate, without installing it. Schema two implements separate
user records, frozen BLOB namespace keys/unique active indexes, stable category
positions, local ranks and minimal purge markers. Domain rules and SQL mapping
are separate from the connection/transaction owner; commands never load/persist
the entire memory Library. Includes durable create/overwrite+prior-version archive,
rename/move/delete/restore/purge, category removal with keep/archive, stable-ID
category recreation and exact generation-fenced ordering. No-ops do not advance
revisions/generation. Point reads validate stored records; no list-all API added.
Old undeployed schema-one candidates fail closed without migration/reset.
Twenty-one new repository tests exercise all five shared lifecycle traces, all
seven recovery cases and frozen name-comparison vectors through actual SQL,
reopen/backup, concurrent duplicate saves/overwrites and injected grouped-write/
pre-commit rollback. Local pinned foundation gate passes 153 tests, zero failures/
skips. Source 31a4f4b passed all five jobs in
[hosted run 38995262526](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38995262526):
153 foundation/39 frontend tests on each Windows/Linux lane, 195 isolated HA,
7 HTTP and 54 Chromium/Firefox cases, no failed/skipped required tests. The
current canonical maximum-vocabulary 132-cell JSON measures 2564 bytes, below the
8192-byte per-record candidate guard; this is not a collection-scale benchmark.
No HA API, keys, board, production path or new
preview deployment. Remaining before wiring: bounded receipts and generation-
fenced paging, semantic startup admission, async cancellation/drain and measured
1k/10k/50k/crash budgets. Search/mobile/AI/catalog/sync remain separate/deferred.

HA-003 permanent Library storage started (2026-10-16): first isolated SQLite
safety candidate implements explicit missing-path creation, collection identity/
protected Saved, transactional initialization/rollback, safe read-only reopen and
verified non-overwriting backup. Rejects active-event-loop calls; owns/closes each
connection on its worker thread. No production path, HA import/wiring, records,
receipts, migrations or UI persistence yet. Eleven temporary-store tests cover
reopen, corrupt/empty/future/foreign preservation, rollback, busy retry, coherent
WAL backup, deadline failure and safe errors. Local pinned foundation gate passes
132 tests, no failures/skips. Source 7877187 passed all five jobs in
[hosted run 38993825320](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38993825320):
132 foundation/39 frontend tests on Windows/Linux, 195 isolated HA, 7 HTTP and
54 Chromium/Firefox cases, no failed/skipped required tests. Next: record-level durable
mutations and bounded receipts/pages, then async admission/drain and scale/crash
measurements before authenticated wiring. No live HA, keys or board needed.

HA-003 desktop labels/clipboard fix (2026-10-16): owner requested Publish instead
of Send board and shared WPF wording/case. Import an explicit literal-only AppText
subset from the existing authenticated parent revision; generate/check shared HA
labels without runtime .NET/checkout access. A single-bit copy now exports 1x1
logical JSON rather than the entire preview, preserving colors/blanks and allowing
paste into the final cell. Added foundation, frontend and reused two-engine DOM
regressions, including exact Publish/now/schedule case. Local pinned offline
foundation (121 tests) and frontend (39 tests) gates pass with no failures/skips;
Source d2df0ac passed
52 browser cases, but its synthetic Library route omitted shared-labels.js (two
engine failures); the route now reuses the package MODULES inventory, and HTTP
asset checks include the module. No assertion, isolation or warning gate weakened.
Owner approved backup/replacement of the eight static demo files after checks.
Corrected source 7877187 passed all five hosted jobs (run 38993825320). Backed up
the seven existing files into ignored artifacts/private-preview/backups/
before-7877187-648263178b61447d949551acf1da5f64 and replaced exactly eight static
files; all deployed share and HTTP 200 bytes match the authenticated package.
Preview URL: /local/vestahome-preview/index.html?review=7877187e2014.
Package SHA-256: 60755b129f51672a9c79aceae87b8d0989d2bc37ca62a61183b4cc9f75b36338.
No HA API/key/configuration/restart/physical board access or database/integration
deployment occurred. The hosted Library remains a temporary memory-only demo.

HA-003 desktop command-bar/scheduling UX (2026-10-16): owner requested alignment
fix and scheduling presentation, approved Grid structure and backup/replacement
of exactly seven static demo files after checks. The command bar now has semantic
Alignment/Transitions/Publish sections, shared row subgrids and nested Type/tuning
controls with explicit narrow-desktop stacking. Added a demo-only scheduling
module: captured immutable board/transition, target/future local time/recurrence,
visible demo zone, Cancel/Escape and memory-only editable/deletable drafts.
There are no schedule timers, HA commands, persistence, actual execution or sync;
DST/quiet-hours checks are explicitly not implemented. Installed Schedule remains
disabled. Local 119 foundation/38 frontend tests pass; reused two-engine browser
flow covers geometry, future-time errors, captured preview and zero sends. Hosted
browser execution passed for source 46e3479 in hosted run 38991062605 (all five
jobs; 195 HA, 7 HTTP and 54 browser cases). First seven-file deployment verified
all copied hashes, but the hosted browser retained a prior index.js without its
renderBoard export while an uncached HTTP read returned the new export. Added
full-source versioned URLs throughout the private preview module graph, with a
packaging regression preserving installed assets unchanged. Cache-safe source
6bb9020 passed all five jobs in hosted run 38991565378: 120 foundation and 38
frontend tests on each Windows/Linux lane, plus the existing isolated HA/HTTP/
browser gates. Under explicit owner approval, backed up and replaced exactly the
seven static files; every deployed digest and HTTP 200/source 6bb9020f5cf2 passed.
The hosted browser then opened Schedule successfully without cache clearing.
Archive SHA-256: b582daf3612f40ba448a332bb3f463e5d26560df0e8f2ed62e59a8f2b0a662d4.
Recoverable original six-file demo: artifacts/private-preview/backups/
before-46e3479-e845830859bd45129c32c85d279fc944; intermediate seven-file bundle:
before-6bb9020-24bd7be1198c49b1b0b56ba3736238db in the same ignored backup area.
Owner acceptance of the new scheduling presentation remains pending. No new
browser dependency, live API/key/config/restart or board access. The backend
Library storage continuation remains separate from this requested UX pass.

HA-003 user category/lifecycle/order pass (2026-10-16): parent 1afc88a admits the
user-only local reference semantics and five synthetic traces, imported through
the authenticated contract lock without changing existing name/bit/animation data.
The pure memory model now supports category rename, protected Saved, current-
generation category removal with explicit keep/archive choice, stable-identity
category recreation after names are reused, and exact category/item ordering.
Deleted snapshots retain the observed category label; lifecycle changes preserve
capture metadata, and stale/no-op/failure results cannot partially publish groups.
Fifteen added Python tests include the five shared traces, Unicode category
recovery, failed staged restoration, stale membership/order confirmations and
clock failures. Local 119 foundation and 35 frontend tests pass, no required skips.
Implementation c5506f0 passed all five jobs in
[hosted run 38984199522](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38984199522):
119 foundation/35 frontend tests on each Windows/Linux lane, 195 isolated HA,
7 HTTP and 54 Chromium/Firefox cases, no failed/skipped required tests. Parent
1afc88a passed its full Release/Debug hosted run 38983975556; Windows runtime is
unchanged and that run does not establish category/order conformance.
No durable store/HA command/UI action or new
demo deployment is added. The approved browser demo remains the earlier temporary
adapter, not these backend category operations. Full Windows category/order parity
remains explicitly unverified; Windows runtime is unchanged. Next HA-003 pass:
transactional SQLite candidate in isolated temporary stores, with measured query/
receipt/admission budgets and rollback/reopen/cancellation/backup checks before
HA command wiring. No live HA, key, owner content or physical board is required.

HA-003 / BACK-060 recovery continuation (2026-10-16): owner confirmed the deployed
temporary Save/Library prototype works and requested continuation. Accepted the
presentation checkpoint; this is not durable-store or installed-HA acceptance.
Parent 6f1297c fixes the actual Windows recovery truncation and admits seven
shared recovery cases, independently consumed through the Python domain and JS
prototype restore paths. Cases cover complete supplementary characters, mixed
UTF-16 boundaries, first unused suffix gaps, trimming, all-category case matching
and non-expanding casing. Assert restored identity/category/content and untouched
newer items, not just the resulting label. Local 104 foundation and 35 frontend
tests and contract/source/text gates pass. Parent non-native Release analyzer
build and actual-session focused test pass with zero build warnings/errors.
Source 6a30f8e passed all five jobs in
[hosted run 38981658604](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38981658604):
104 foundation/35 frontend tests on each Windows/Linux lane, 195 isolated HA,
7 HTTP and 54 Chromium/Firefox cases; no failed/skipped required tests. Parent
6f1297c passed hosted run 38981537956: 100 Core, 715 Integration and 7 Debug/native
tests with zero build warnings/errors or failed/skipped required tests.
No new demo files, HA API/key/device
access, dependency, durable schema, catalog or sync adoption in this pass.
Next: remaining category/record lifecycle and ordering admission, then a measured
transactional adapter in isolated temporary stores; no live HA/board access needed.

HA-003 Library approval/first foundation (2026-10-16): owner approved the design
and authorized starting implementation. Parent 917250b admits only Library naming
and the protected Saved identity; zero-warning Release analyzer build/four focused
.NET tests verify the actual ordinal comparer across Unicode, trim/UTF-16 bounds
and identity. HA authenticated that committed subset without adopting the larger
draft sync protocol or catalog. Independent Python and JS consumers exercise the
shared name vectors. Added a pure immutable in-memory domain model with validated
create/overwrite/recovery/rename/move/delete/restore/purge and stale-revision fences.
The explicit synthetic demo now prototypes Save/Library, preview-before-overwrite,
temporary Deleted/recovery, five deletion undos and one-step-undoable Load, with
no Library command/API or durable browser/HA storage. Installed HA UI does not
mount the prototype. Reused the two-engine isolated browser fixture for a focused
synthetic workflow; no new browser/toolchain dependency. Local 103 foundation and
34 frontend tests plus source/contract/text gates pass. Implementation 8cf4ee0
passed [hosted run 38979358115](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38979358115):
all five jobs, 103 foundation and 34 frontend tests on each Windows/Linux lane,
195 isolated HA tests, 7 HTTP/lifecycle checks and 54 Chromium/Firefox cases;
zero failed/skipped required tests. Shared source 917250b also passed the parent's
full Release/Debug CI run 38978283246. With separate owner approval, authenticated
the old five hosted files, backed them up, and deployed exactly six static demo
files (including library-review.js) from 8cf4ee0. Verified every deployed digest
and HTTP 200/source banner 8cf4ee0cf1e3. Package SHA-256:
`767b2d3b227dd56df24226e3af12706775d839c1b1e865a583a6f97ac68b4a11`.
Recoverable originals: ignored artifacts/private-preview/backups/
before-8cf4ee0-b1687cf5935e405bb9d4dc44b5783393. No HA API, key, integration,
configuration, restart or board access; only the approved static files changed.
Owner subsequently accepted the prototype as recorded above. Next gates: remaining
lifecycle/catalog vectors, then measured transactional storage/HA command admission. Search,
mobile, AI, sync and public distribution remain deferred.

BACK-060 / HA-003 Unicode parity follow-up is resolved by the continuation above:
the Windows restore suffix no longer splits supplementary characters. Actual
Windows, Python domain and JS prototype paths now consume the same recovery-name
cases. This proves those naming cases, not complete transaction/catalog parity.
Parent TODO owns cross-product follow-up and broader validation evidence.

HA-003 Library design pass (2026-10-16): owner requested next-step item 2 only.
Added docs/LIBRARY_DESIGN.md with Save/Load presentation, all-category/family name
matching, explicit preview-before-overwrite, stable identity/category/order and
recovery copies, collision-safe restore/five-deletion undo, and immutable catalog
originals/user replacements. Recommend one HA-instance content collection and a
private record-level SQLite adapter rather than browser/Recorder/whole-snapshot
storage. Documented executor/cancellation/transaction ownership, durability/error/
backup gates and preserved future search/sync options. Identified shared-contract
gaps (Unicode naming, identities, replacement links, lifecycle and ordering),
without changing/importing draft schemas. No runtime implementation, dependency,
demo deployment, live HA, key, production data or board access. Design/presentation
approval remains required before implementation. Local documentation/text checks
and the pinned 92-test offline foundation gate passed; no runtime/UI behavior
changed and no new HA/browser execution is claimed. Next: owner approve the
recommendations, then the small shared contract/vector admission and fake-only
domain/UI prototype; live access is not required.
The owner approved the Save/Library flow, user-saves-first/catalog-later scope and
private SQLite recommendation; the original approval gate is satisfied.

HA-003 desktop editor pass verified/deployed (2026-10-16): source 8d6c837 passed
[hosted run 38971440833](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38971440833),
all five jobs: 92 foundation and 31 frontend tests on each Windows/Linux lane,
195 isolated HA tests, 7 HTTP/lifecycle checks and 52 Chromium/Firefox cases;
zero failed/skipped required tests. This supersedes pending notes below. Editor
review, transition controls and multi-bit selection are implemented/tested, with
the auxiliary control row removed. No mobile/scheduling/library scope expansion.
Built private-preview archive SHA-256
`670695bd8b734184d3a7531763736982a378f2891c4c8e4a28f80baaee2e9b9d`.
Under existing owner approval, verified the previous five hosted files against
the known 7c15309 package, backed them up, and replaced exactly those five static
demo files. All deployed hashes and HTTP 200/source banner 8d6c83704875 verified.
Recoverable originals: ignored artifacts/private-preview/backups/
before-8d6c837-5e6341b4cee9434d8c5c6b248b8d8398. No HA API/key/config access,
integration installation, restart or physical-board I/O. Next: owner Firefox
acceptance after hard refresh, then reviewed saved-library contract/presentation
work without live access. Installed HA/board acceptance remains separate; mobile,
WebKit, schedules/sync and public distribution remain deferred/separate work.

HA-003 desktop command-bar/selection continuation (2026-10-16): owner confirmed
items 1–3 mean editor review, remaining transition controls and multi-bit selection.
Added Classic/provider-default omission, bounded whole-number tuning, immutable
send options and local Stop-capable forward-flap preview. Preview order derives
from the Python planner, with JS tests consuming the existing shared activation/
flap vectors and a fake-clock single-timer cancellation/replacement regression.
Added rectangular drag/Shift-click/Shift-arrows/Ctrl+A, group color/delete/type,
selection-aware undo and logical-color rectangle copy/paste matching the Windows
canonical clipboard document shape. Alignment remains whole-board. No new
dependency, native-code exposure, mobile scope or live HA/API/key access. Local
92 foundation/31 frontend tests pass. Implementation 297c400 passed all five jobs
in hosted run 38970696701, including the expanded Chromium/Firefox cases. Final
review refinements add top-left text paste over a selection, drag-button-loss
cleanup, Preview-only redraws, centralized timing constants and extra browser
detach/current-node assertions; fresh hosted verification pending for those.
The prior row-removal commit 7166570 passed all five hosted jobs in run
38969742289; no demo deployment yet. Owner review of newly hosted controls remains
required after the combined package is validated and deployed.

HA-003 desktop control-row removal (2026-10-16): owner requested removing the
entire auxiliary Row/Column/Type/Copy Preview/Undo/Redo row and visible position
text to match Windows. Keyboard copy/paste/history remain; Home/End replace the
endpoint selectors and position feedback stays screen-reader-only. Updated
browser checks to use public keyboard actions and assert removed controls stay
absent. Local/hosted verification passed as recorded above. Scope of items 1–3
is confirmed and the continuation is recorded above.
No live HA, board or key access; hosted demo not yet updated by this pass.

HA-003 alignment addition (2026-10-16): owner requested whole-Preview alignment now.
Added the six themed icon buttons with occupied-bounds semantics traced to Windows'
VestaboardMessageAlignment, including logical colors, preserved gaps, independent
axes and top/left odd-center bias. Changed operations are undoable and reset the
caret to bit one; blank/no-op operations do not add content history. Added pure
all-six/edge/no-op/undo tests and extended existing desktop UI checks. Local/hosted
verification passed: delivery 7c15309 passed hosted run
[38967342959](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38967342959),
all five jobs, 195 HA tests, 7 HTTP/lifecycle checks, 48 Chromium/Firefox browser
cases, 92 foundation/23 frontend tests on each Windows/Linux runner; zero failed
or skipped required tests. Built package SHA-256
`74614930226d3396055728eea0ae2d7f3ca8215600727bcc04f8955a9ab353f6`.
With explicit owner permission, backed up and replaced exactly the five static
demo files at www/vestahome-preview and verified every copied digest plus the
public static page's source banner. Original five files remain recoverable at
ignored artifacts/private-preview/backups/before-7c15309-71bea29c594e4a1e85e4ec1277f6accd.
No other HA files/keys opened, integration installed or HA restart performed.
New controls still need owner acceptance; earlier Windows checks apply to the old
demo, not these additions. This passing checkpoint supersedes earlier pending
execution entries below. Command-bar functional parity is now an explicit direction;
Classic/default, step size/delay, preview transition and HA-owned schedules remain
follow-ups. Multi-select/mobile control are not implemented or resumed by this pass.

HA-003 desktop editor continuation (2026-10-16): owner explicitly resumed the
graphical/described transition dropdown, Ctrl+C/V and right-click color controls.
Added native copy-event draft export, the existing six strategies' themed static
Windows-like illustrations/descriptions, and a single-bit color/Blank palette with
keyboard access, cancel/focus return and undo. Mobile control and multi-select
remain deferred/not implemented. No native protocol mapping or new dependency.
The first copy CI run 38965838094 passed 44 existing cases but failed two new cases
because role-based lookup excluded the closed modal. Changed only that assertion
to inspect the cleared DOM field directly, retaining visibility/focus/no-send and
clipboard isolation checks. Extended desktop tests now also cover copy-event
payload, pointer/keyboard palette access and transition selection. Local 92
foundation and 21 frontend tests pass; fresh hosted verification pending. Owner
approved backing up/replacing only the five demo files after CI passes, no restart
or other HA file/key access. Production/library storage is not part of this slice.

HA-003 desktop copy slice (2026-10-16): added explicit Copy Preview and Copy
Current to the workspace, plus Copy Current on the compact card. Secure-context
clipboard writes are user-triggered; unavailable/denied writes expose selected
read-only text in a keyboard modal without clipboard reads or false success.
Non-text tiles export as spaces, with all six 22-character rows preserved.
Corrected automatic-wrap/newline double advance so full-board exported text can
paste back atomically. Local pinned lint/source, 92 foundation and 19 frontend
tests pass. Added focused desktop modal/snapshot/selection/focus/round-trip/no-send
checks in the existing two-engine harness; hosted execution pending. No new browser
infrastructure, mobile scope, live HA access or hosted-demo replacement. Saved HA
library continuation remains next after this pass; shared identity/persistence
contract alignment precedes storage implementation, not browser-local saving.

HA-003 owner review (2026-10-16): Windows static demo editing, external paste,
undo/redo, layout/finish/card navigation and draft protection checks 1–5 passed
according to owner; native iPhone check 6 deferred. The reported clipboard issue
was copying board contents, not paste; explicit Copy Preview/Current is the
current implementation pass. Editing follow-ups requested: right-click color
with keyboard equivalent, multi-bit selection and graphical/described
transition picker comparable to Windows. They are not implemented by the copy
pass. INTERFACE_DESIGN.md records the presentation boundary; retain HA theme
styling and review selection gestures/undo grouping before those later changes.
Owner additionally deferred iPhone/mobile control, not just its acceptance test.
Keep the active copy/editing work desktop-focused; do not expand into mobile
keyboard/touch controls until explicitly resumed.

Owner priority change (2026-10-16): defer WebKit and further browser infrastructure.
Removed only the inventory-only CI job; existing Chromium/Firefox and runtime
gates remain. Prepared a versioned private-preview package builder and install/
removal guide. The board-free path uses the existing real editor/card with a
clearly labeled disconnected demo adapter, relative module paths and API-denying
CSP; Compose stays in the demo. No production demo config entry, fake key or setup
verification bypass. Production configuration still requires a successful board
read. Local pinned lint/format/source, 92 foundation tests and 16 frontend tests
passed. Delivery c654913 passed hosted run
[38951843203](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38951843203):
all five jobs, 195 HA tests, 7 HTTP/lifecycle checks, 44 Chromium/Firefox cases and
92 foundation/16 frontend tests on each Windows/Linux runner, zero failures or
skipped required tests. Prepared known preview source
`c65491380675e9010b6601145cc221f4ca807847`, integration version 0.0.1, at ignored
`artifacts/private-preview/c65491380675/VestaHome-Assistant-private-preview.zip`.
Archive SHA-256: `8b1f9e4b3af0394556afe3b0c3de416177da2a9d5e1961fbdc91d31da07427cd`.
Independently verified all 40 payload files against its embedded manifest. This
completes preparation/board-free-path confirmation, not live installation or
native iPhone acceptance. No live HA access, installation, restart, key retrieval,
upload or public release. Next requires the owner's target HA version/file-copy
method and explicit approval to copy only the static demo; no API key needed.

HA-003 WebKit admission preparation (2026-10-16): inspected the exact official
revision 2370 ZIP without extraction/execution. Recorded hash/redirect/size,
60 entries/15 internal library links, launcher/WPE wrappers and lack of standalone
license notices in a separate unadmitted candidate record. Existing browser
admission still permits only Chromium/Firefox. Added a read-only disposable Linux
CI prerequisite inventory and synthetic parser/platform tests, preserving all
existing runtime/browser gates and timeout/isolation rules. No package installation,
live HA, stored key, physical board, local browser or Linux installation. Local
pinned lint/format/source, 87 foundation and 16 frontend tests passed. Delivery
1004574 passed hosted run
[38949653366](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38949653366):
all six jobs, 195 HA tests, 7 HTTP/lifecycle checks, 44 Chromium/Firefox cases,
87 foundation/16 frontend tests on each Windows/Linux runner and the read-only
prerequisite inventory; zero failed or skipped required tests. Inventory found
30 installed and 21 missing packages; candidate record retains the missing list
and source run. Next: review missing package provenance/licenses and transitive
changes, complete bundled notice/source review, implement narrowly contained
library-link handling, then admit/execute WebKit with all existing cases. This
is preparation, not delivered WebKit coverage; no live access/owner action needed
for that next isolated admission work. Owner authorized commit/push.

HA-003 Safari/WebKit assessment (2026-10-16): reviewed official Playwright browser/
emulation guidance, exact 1.64.0 WebKit metadata/launcher/native dependencies and
HA Companion troubleshooting guidance. Recommend adding required Linux WebKit
coverage through the existing suite after artifact/license/archive/system-library
review. WEBKIT_VALIDATION_PLAN.md records the admission sequence, unchanged
isolation/quality gates and separate actual Safari/Companion/native-input/speech
requirements. No binary admitted/downloaded/installed, dependency change, live HA,
stored key or board access. This is planning evidence, not a WebKit passing result.
Local pinned lint/format/source, 84 foundation tests and 16 frontend tests passed
without failures/skips. Owner authorization to commit/push retained. These local
checks do not execute WebKit or establish Apple-device support.

HA-001 upstream lifecycle re-review (2026-10-16): aiohttp 3.14.5 is the latest
official release, but its server WebSocket source is byte-identical to pinned
3.14.4. The reviewed immutable master snapshot also lacks the closed-state guard.
HA 2026.10.1 pins 3.14.4; no dependency override, downloaded code execution,
production patch or broadened cleanup is justified. Added required isolated
characterization of normal queued/existing timer cancellation, disabled heartbeat
and exact-owner/idempotent cleanup alongside the existing late-data reproducer.
Review evidence and future fix-admission criteria are in HA_TEST_ENVIRONMENT.md.
Local pinned lint/format/source, 84 foundation and 16 frontend tests passed.
Delivery 58ee152 passed hosted run
[38947739012](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38947739012):
all five jobs, 195 isolated HA tests, 7 HTTP/lifecycle checks, 44 Chromium/Firefox
browser cases and 84 foundation/16 frontend tests on each Windows/Linux runner;
zero failed or skipped required tests. This completes the current source re-review,
not upstream defect resolution or unmodified-lifecycle release readiness. No live
HA, keys, boards or Windows HA installation; commit/push authorized by owner.

HA-003 profile/theme and two-engine slice verified (2026-10-16): delivery
aa0f8da passed hosted run
[38945446306](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38945446306):
all five jobs, 195 isolated HA tests, 5 HTTP/upstream checks, 44 installed-browser
cases (22 each in Chromium and Firefox), and 84 foundation/16 frontend tests on
each Windows/Linux runner; zero failed or skipped required tests. The actual HA
profile picker, Light/Dark controls, saved preference/reload and default reset
pass at desktop and 390px widths in both engines. Synthetic paste/composition
cases pass in both engines, but are not native IME/system-clipboard evidence.
Local pinned lint/format/source and both offline gates also passed. No live HA,
stored keys, board access or Windows browser/Linux installation. Owner authorized
commit/push. Remaining native input/speech and broader browser evidence is below;
this does not close every HA-003 release gate. Earlier failed runs are retained
as investigation history, superseded by this passing checkpoint.

HA-003 first two-engine run 38944331356 (f66c737) passed 38/44 browser cases;
both reviewed binaries installed and ran under the existing isolation. Profile
reset navigated before HA's asynchronous theme preference save; checks now await
observed picker/local/backend preference agreement and default computed color.
Firefox's synthetic ClipboardEvent constructor uses dataType/data rather than
the supplied DataTransfer; fixture now supplies both constructor forms and
asserts the exact event payload before dispatch. No product handler, clipboard
permission, assertion, isolation or timeout policy was weakened. Fresh local and
hosted verification pending; the manual native-input/speech checklist is authored,
not passing native-device evidence.

HA-003 Firefox matrix slice (2026-10-16): reviewed exact Playwright-selected
Firefox 157.0/revision 1555 archive/hash/build metadata/embedded licenses without
executing it locally. Added required Chromium+Firefox parameterization of every
installed browser case, preserving synthetic auth, namespace/origin isolation,
fatal warnings, cleanup and all assertions. No product dependency or automatic
system-package installation. New admission regressions reject missing engine
review, bad provenance/hash/size/root, duplicate/oversized archive paths and
extraction before digest verification. Browser/context cleanup also runs after
context creation, evidence collection or context-close failure. Local pinned
lint/format/source, 84 foundation tests and 16 frontend tests passed; hosted matrix
execution pending. Owner approved commit/push as needed.

Profile run 38943492052 passed 20 browser cases; the two new profile cases reached
reset but a broad Home Assistant text selector also matched the sidebar title.
Scoped selection to the actual open Theme dialog, preserving picker/radio/reload/
reset assertions. This correction is included in the next matrix validation.

HA-003 profile theme UI slice (2026-10-16): added two installed-browser cases
for actual HA theme picker/mode controls, navigation, reload retention and reset
at desktop/390px. No injected theme events, CSS tokens, owner profile, stored key
or board access. Theme persistence remains separate from component-local draft
discard on navigation/reload. Production code/dependencies unchanged. Local and
hosted validation pending. Owner approved commit/push as needed. Additional-browser
provenance/pin review is the next isolated part of this pass.

HA-003 backend-selected theme slice verified (2026-10-16): added six installed-browser
cases for real HA-managed named light/dark themes, authenticated selection/reset,
desktop/390px live propagation and dashboard-to-workspace navigation. Assertions
retain draft, undo, focus, Current, physical finish and explicit-send boundaries;
computed text/help/error/action contrast uses the shared existing measurement.
The sole disposable installation owner accepts optional synthetic theme config;
default fixture behavior, dependency pins and isolation policies are retained.
No production change, live HA/key/board access or new browser dependency.
Local pinned lint/format/source gate, 81 foundation tests and 16 frontend tests
passed with no failures/skips. Initial hosted run 38941648687 passed all
four offline jobs, 195 HA and 5 HTTP/upstream tests, plus 18/20 browser cases.
Two new dashboard cases incorrectly expected empty text for Blank's canonical
space glyph; corrected the rendered assertion and added an explicit 132-logical-
Blank assertion. Theme/draft/focus/finish assertions and isolation are unchanged.
Corrected delivery 06b0857 passed hosted run
[38942061325](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38942061325):
all five jobs, 195 isolated HA tests, 5 HTTP/upstream checks, 20 installed Chromium
browser cases and 81 foundation/16 frontend tests on Windows/Linux; no failures
or skipped required tests. Owner approved
commit/push after local checks and isolated CI verification. This is not native
IME/screen-reader, profile-theme UI or additional-browser-engine evidence.

HA-003 accessibility/focus slice verified (2026-10-16): atomic polite read-health
and delivery regions, Current/editor description relationships, unchanged live-text
node preservation and synchronous focus recovery for self-disabling actions.
Added required isolated browser cases for labels/status, Refresh focus recovery,
connection loss/reconnect and authenticated target changes with retained draft,
plus a synthetic accessible custom theme's text/action contrast. Local pinned
lint/format/source gate, 81 foundation tests and 16 frontend tests pass without
failures/skips. Installed Linux/browser passing evidence is recorded below;
authored cases alone are not passing evidence. No live HA/key/board access or
dependency changes.
Owner authorized commit/push and isolated CI verification for this pass.
Initial hosted run 38931753378 passed four offline jobs and 12/14 browser cases;
the two Refresh cases lacked a fake read beyond fixture setup. The isolated
transport failed instead of reaching a board. Added an explicit scoped fake read
for the Refresh action without changing production or isolation behavior; fresh
hosted verification passed at 6f601a3 in run
[38932209677](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38932209677):
all five jobs, 195 socket-free HA tests, 5 HTTP/upstream checks, 14 actual
Chromium/HA browser cases and 81 foundation/16 frontend tests on Windows/Linux,
zero failures/skips. This evidence completes the isolated label/status/focus and
synthetic custom-theme slice, not all HA-003 release gates.
Remaining HA-003 release gates include native mobile/IME, actual screen-reader
output, real custom-theme selection and additional browsers.

HA-003 keyboard/input/theme slice (2026-10-16): added required installed-browser
cases for keyboard history/navigation/deletion, focus escape/return, bottom-row
errors, synthetic DOM multiline paste and atomic rejection, deferred composition
commit, and inherited light/dark tokens independent of physical board finish.
Centralized visible keyboard focus rings for buttons/selectors/links. Composition
uses explicit DOM listeners; workspace detach clears unfinished capture/session
state without discarding the committed draft. Reattachment and resumed typing are
covered by both width cases. Delivery 956aa77 passed hosted run
[38908886855](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38908886855):
all five jobs, 195 socket-free HA tests, 5 HTTP/upstream-regression tests and
9 actual Chromium/HA browser cases; 81 foundation and 16 frontend tests on each
Windows/Linux runner. No failed/skipped required tests. Local lint/format/source
and frontend gates pass. Initial test failures were reconciled with exact option
indices (the pinned driver serializes value= as valueOrLabel) and actual typed DOM
events rather than generic dispatch fallbacks. Owner approves commit/push.
No dependency, live HA/key/board,
system clipboard access or local browser installation. DOM-generated composition
is not native mobile/IME evidence; screen-reader/custom-theme/browser-matrix gates
remain open.

HA-001 actual-browser slice (2026-10-16): reviewed exact Playwright/pyee wheels,
shared graph edges and hash-pinned Chromium headless archive. Added a separate
unprivileged loopback-only Linux network-namespace gate, ephemeral synthetic auth
and browser contexts, shared actual-HA installation fixtures, and required browser
cases for workspace typing/undo/fake Send/current separation at desktop/390px plus
dashboard resource/custom-element/Compose navigation. Delivery 6146559 passed
hosted run [38906047109](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38906047109):
all five jobs, 195 socket-free HA tests, 5 HTTP/upstream-regression tests and
3 actual Chromium/HA browser cases; 81 foundation and 16 frontend tests on each
Windows/Linux runner. No failed/skipped required tests. Local lint/format/source
and frontend gates pass. Initial browser failures exposed missing core shell
services, HA's synthetic pending-HTTP confirmation and a default-dashboard setup
assumption; the fixture now loads real core commands, confirms its memory-backed
HTTP trial and explicitly creates a named test dashboard. No production patches,
forced clicks or JavaScript-error exemptions. Owner approved commit/push.
No live HA/key/board or local browser/WSL install.
Remaining: native mobile/IME, screen-reader/focus/theme/browser matrix (isolated
browser/HA; owner participation for actual devices), pinned upstream heartbeat fix
review before unmodified-baseline readiness, then separately authorized live HA
and physical-board checks. Never retrieve locally stored HA keys.

HA-001 disposable HTTP/frontend environment slice (2026-10-16): reviewed the
official baseline's exact frontend asset wheel and added optional hash-required
Linux-only installation. Separate loopback-owned-port policy and HA HTTP tests
exercise real frontend/dependency setup, served navigation/assets and authenticated
WebSocket commands with synthetic auth/storage and fake board reads. Explicit
dashboard resource/card configuration round-trips; setup itself leaves resources
untouched. Original socket-free suite remains separate and unchanged in policy.
Delivery ba42227 passed hosted run
[38901325275](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38901325275):
all five jobs; 195 socket-free HA tests and 5 disposable HTTP/upstream-regression
tests, plus 77 foundation and 16 frontend tests on each Windows/Linux runner.
No failed/skipped required tests. Local lint/format/source and frontend gates pass.
Owner approves commit/push. No Windows HA/WSL/browser installation or live
HA/key/board access. Never retrieve locally stored HA keys.

Prioritized next steps:
1. Owner-check deployed desktop editor: Windows review checks 1–5 passed for the
   initial demo; the new update now includes copy shortcuts/HTTP copy fallback,
   single-bit palette, graphical transition picker and six alignments. Hard-refresh
   Firefox and confirm source 7c15309eb1cb. No key/board needed.
   iPhone/mobile control and testing are deferred until explicitly resumed.
2. Remaining desktop command-bar parity: review Classic/provider-default semantics,
   step size/delay controls and local transition preview before implementation.
   Current graphics are static ordering illustrations, not animation playback.
   Use existing provider contracts and fake-only validation; no live access needed.
3. Multi-bit selection: review desktop gestures, range copy/color/alignment and
   undo grouping before implementation. No mobile scope or implicit send.
4. Saved HA library continuation: align stable identity/persistence contracts and
   review the first save/load presentation before implementing durable storage.
   No browser-only pseudo-library or cross-application sync in this editor slice.
5. Installed HA interface verification later: separate target/version/access and
   restart approval. Current production setup requires a reachable physical board;
   no board-free config flow is implemented. Use only owner-supplied credentials
   for agent-led live access; never retrieve locally stored HA keys.
6. Upstream closed-heartbeat defect remains a deployment gate: the current source
   re-review found no fix in latest 3.14.5 or the reviewed master snapshot. Revisit
   when a relevant upstream fix/compatible HA baseline exists, using the documented
   admission checks; test cleanup is not a production fix (isolated Linux only).
7. Actual publication/readback verification (physical board and separate approval).

Deferred: WebKit/additional browser infrastructure, public/HACS distribution,
AI/search/OnAir migration and cross-application sync remain outside this pass.
Native Safari/Companion/VoiceOver evidence remains scoped to actual device use;
the existing checks remain, but no further browser tooling is being added now.

HA-001 upstream lifecycle follow-up: aiohttp 3.14.4 can rearm a closed WebSocket's
heartbeat on a late auth-rejection close-frame callback. A required regression
records it; HTTP invalid-auth tests explicitly dispose only their own already-
closed response's heartbeat. Product code is not patched and unrelated lingering
resources still fail. Re-review an upstream fix/baseline before claiming
unmodified HA lifecycle/release readiness (isolated Linux only; no live access).

HA-001 registration validation slice (2026-10-16): added actual non-listening
HA HTTP/static-handler and panel-registry checks for packaged modules, denied
paths, frontend startup order, idempotence and administrator-only panel listing.
Delivery 96751c5 passed hosted run
[38897076643](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38897076643):
all five jobs; 195 isolated HA tests, 70 foundation and 16 frontend tests on each
Windows/Linux runner, no failed/skipped required tests. Local lint/format/source
and frontend gates pass. Initial hosted failures corrected test-only aiohttp
assumptions: missing-file status is deferred until response preparation, which
requires frozen application signals. Preparation uses memory writer doubles.
No network guard changes, dependencies, live HA/key/board access. Owner approved
commit/push. Full disposable browser install
remains open: review pinned HA frontend assets and a separate loopback-only
harness first (isolated HA only, no owner's key). HA-003 input/accessibility
review follows (isolated browser/HA only). Live HA and physical-board checks need
separate permission; locally stored HA keys must never be accessed.

HA-003 first frontend slice (2026-10-16): package-owned, dependency-free dashboard
card and admin workspace implemented, with Current above direct-typing Preview.
Python-owned typing metadata, explicit Refresh, static/panel registration after
HA frontend setup, transient drafts, bounded undo/redo, atomic paste/overflow,
target/stream fences and no reconnect replay. Added exact Node built-in checks
on Windows/Linux CI with deny-network test guards; no npm/HA runtime dependency.
Delivery d29aec5 passed hosted run
[38894183689](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38894183689):
all five jobs, 70 foundation and 16 frontend tests on each Windows/Linux runner,
plus 184 isolated HA tests; no failed/skipped required tests. Local
lint/format/source/syntax checks also pass.
Synthetic browser review verifies typing,
undo/redo, explicit demo send (Current unchanged), disconnect gating, target draft
retention and 360px bounds. No live HA/key/board access. Owner approved commit/push.
Remaining: HA-001 disposable HA installation/resource/navigation checks (isolated
HA only); HA-003 touchscreen keyboard/IME, screen-reader, theme and browser checks
(isolated browser/HA only). Real HA/physical-board checks remain separately
authorized and are not required for continued offline development.

HA-003 Current/status boundary (2026-10-16): admin-only cached reads/subscriptions
implemented with complete logical Current, stale/read health, successful-read UTC
time and separate send/readback outcomes. No network request on get/subscribe.
Streams have per-connection/entry budgets, ordered/deduplicated snapshots and
unsubscribe/disconnect/unload cleanup; late callbacks/replaced runtimes cannot
publish. Revoked administrator access terminates content. Synthetic actual-HA
dispatch/lifecycle tests pass: delivery e6d03ab passed hosted run
[38891782809](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38891782809),
all three jobs, 177 isolated HA tests and 68 foundation tests on each Windows/Linux
runner, no failed/skipped required tests. Local lint/format/source checks pass.
Owner authorizes
reviewed commit/push and isolated HA CI. No live HA/key/board access. Frontend
packaging and direct board typing remain the next HA-003 slice (offline + isolated
HA tests, no live access); HA-001 disposable installation checks follow.

HA-003 send boundary delivered: 1e7f435 passed hosted run
[38890031602](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38890031602):
all three jobs, 68 foundation tests on each Windows/Linux runner and 153 isolated
HA tests, no failed/skipped required tests. Actual command dispatch verifies admin
admission, bounded/strict input, foreign/unloaded target rejection, safe failures,
one send/no optimistic Current update, duplicate-send rejection and entry unload
during POST. Approved board-first layouts are preserved under docs/design.
No live system/key access or new dependency. Next HA-003: authenticated bounded
Current/status reads and subscriptions with lifecycle tests; then package the
approved dashboard/workspace frontend and implement direct typing with keyboard,
paste/overflow, undo/redo, mobile and accessibility checks. HA-001 disposable
installation checks follow separately; runtime UI is not implemented yet.

HA-003 approved layouts/send boundary (2026-10-16): owner approved the revised
desktop/mobile workspace (Current above editable Preview) as well as dashboard
cards. Disconnected approved mockup sources preserved under docs/design; no text/
VBML/template editor in first-release UI. Added admin-only authenticated send
command through the existing coordinator with strict logical-message admission,
safe outcomes and no optimistic Current update. Actual HA dispatch tests authored
for permissions, invalid input/options, unavailable targets, failures and concurrent
sends and actual entry unload during POST. Local foundation gate passes all 68
tests, lint/format/source checks; hosted HA execution pending. Frontend remains unimplemented. Owner
authorized reviewed commit/push and isolated CI, not live HA/board/key access.

HA-003 layout feedback (2026-10-16): dashboard card presentation approved. Desktop
and mobile workspace must place read-only Current board on top and editable
Preview below, both visible by default. Conversation mockups rerendered with direct
board typing and no separate text/VBML/template editor. Workspace revision remains
for review; frontend is not implemented. No live HA/board/key access or commit/push.

HA-003 first-release UI scope: owner approved direct typing on the editable board
only, with no separate text/VBML/template editor. Cell selection/typing, navigation,
Backspace/Delete, paste, undo/redo and mobile keyboard access belong to the draft;
Current remains read-only and sending is explicit. Prior editor-based mockups are
superseded, not approved implementation instructions. INTERFACE_DESIGN.md owns
the revised scope and remaining input/layout verification gates. Existing compiler
backends remain; richer editor surfaces/color painting are later scope. Next:
revised board-first desktop/mobile mockups for review, then logical-message Send
actions and frontend work. This update is documentation only; not yet committed.

HA-003 interface review (2026-10-15): owner approved the two-surface direction
(compact dashboard card and full workspace), HA-native blue/theme support and
functional rather than identical desktop parity. Four disconnected desktop/
mobile mockups and owning INTERFACE_DESIGN.md now describe the proposed layouts,
current/draft/preview/outcome separation and review gate. Detailed layout approval
is still pending. Browser checks exercise text preview/card composition, complete
132-cell grids and 360/320-width bounds; no console errors. The source is design
evidence only, not a packaged frontend or a protocol/compiler implementation.
Owner authorized this design pass's commit/push. No live HA/board/key access,
runtime changes, new dependencies or resumed deferred features. Next: owner review,
then validated Send actions and the separately reviewed frontend boundary.

HA-002/003 coordinated-operation slice (2026-10-15): one per-entry gate now owns
GET/POST admission, rejects concurrent sends and cancels/fences obsolete reads.
Send acknowledgement remains separate from observed current data. One 15-second
delayed verification read works with polling disabled and records match/difference/
failure without resending. Manual refresh/new send/shutdown supersedes verification;
closure drains owned reads, sends and verification. Typed internal outcomes hold
no message/key/origin. Event-gated tests cover late cancellation-suppressing reads/
POSTs, serialization, readback, preflight preservation and cleanup. Local gate
passes 68 foundation tests. Delivery e37b36f passed hosted run
[38839338911](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38839338911):
all three jobs, 68 foundation tests on each Windows/Linux and 129 isolated HA
tests, no failed/skipped required tests. Verified serialization, no optimistic
current update, one readback with polling disabled, readback mismatch/failure,
supersession, invalid-preflight preservation, cancellation before/after dispatch,
late success/error fencing, unchanged health/no stale reauth and actual entry
unload during POST. No Send action/UI is exposed yet. Owner
approved commit/push and CI verification. No real HA/board/key/production-data
access, dependency/shared-contract change, new Send service or Windows edit.
Initial hosted run 38839144218 passed 127 HA tests but two late-error checks found
HA 2026.10.1 marks CancelledError as read failure. Added a narrow pinned refresh
wrapper and notification-generation fence to retain prior health/error only for
cancelled/obsolete work. Genuine error mapping remains unchanged; no test or quality
gate was weakened. The fresh hosted result above verifies the correction.

HA-002 bounded-send slice (2026-10-15): explicit logical-message encoder and one-
attempt POST backend implemented, including six strategies and strict preflight
validation. Unsupported Flagship glyphs fail before HTTP/session allocation.
Request-scoped keys, no redirects/proxies, bounded deadline/body and safe typed
errors retain isolation. Transport/ambiguous acknowledgement reports delivery
uncertain, never an automatic resend or a physical-display success claim. Read/
send session policy is centralized without changing connector ownership. Local
foundation gate passes 68 tests. Delivery 7c4f7b5 passed hosted run
[38838293683](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38838293683):
all three jobs, 68 foundation tests on each Windows/Linux and 107 isolated HA
tests, no failed/skipped required tests. Validated exact logical encoding,
transition preflight, one POST/no follow-up GET, request policy, safe statuses,
pre-header/body failure, timeout/cancellation, acknowledgement budgets and session
detachment. Existing read/config/entity/animation tests remain passing.
Owner approved reviewed commit/push and CI verification. No real board, HA, key,
production data, shared-contract edit or new dependency. This backend is not yet
wired to a service/coordinator; full HA-002/003 remains open.

HA-003 Connection/Refresh delivery 591d4b8 passed hosted run
[38837389795](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38837389795):
all three jobs, 64 foundation tests on each Windows/Linux and 78 isolated HA tests,
zero failed/skipped required tests. Verified real entity/service registration,
cached first state, privacy, latest-read connectivity, refresh failure/recovery,
polling preference, entity subscriptions, unload/reload and stable registry IDs,
refused unload and cancelled/failed platform setup cleanup. This completes the
connection-status/refresh slice, not visualization, compose/send or full HA-003.
No real system or credentials were used. Prior pending notes below are pass history.
Next is HA-002 bounded publish transport with synthetic-response tests.

HA-003 connection/refresh slice (2026-10-15): Connection diagnostic binary sensor
and Refresh button are implemented with translated names, shared device grouping,
config-entry-scoped stable IDs and coordinator subscription ownership. Status
means latest-read success; no private board content is written to state attributes.
Refresh remains admitted on failure and uses the existing bounded/batched read
path; there is no send/enable/key change. Platform failure/cancellation/unload and
reload/registry/privacy/recovery tests are authored for isolated HA CI. Local
foundation checks pass all 64 tests; actual new HA runtime execution is pending.
Owner approved commit/push after local checks and CI verification. No live HA,
board, credentials, new dependency, shared-contract edit or Windows change.
Initial CI 38837242573 passed 76 HA tests but rejected a deprecated test-only
device lookup and a subscription-context assertion. Use the device ID already
owned by the entity registry and explicit per-entity coordinator contexts; no
warning filter, skip or assertion removal. Fresh hosted verification follows.

Animation delivery b582b97 passed hosted run
[38826195435](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38826195435):
all three jobs, 64 foundation tests on each of Windows/Linux and 69 isolated HA
tests, zero failed/skipped required tests. Both shared-vector consumers pass;
the normal HA event loop also passes preview completion and close/drain. Source
e461f38 has 96 Core tests locally; broader Release/Debug execution is tracked by
[38826184656](https://github.com/bradleymauk/VestaHome/actions/runs/38826184656),
not inferred from Core-only validation. Preview remains an in-memory foundation,
not an HA entity/action or hardware-timing verification. Earlier pending notes
below are individual pass history. Next: HA-003 entities/actions/visualization
and HA-002 bounded send, keeping current board state distinct from preview.

SPEC-006 animation slice (2026-10-15): owner approved commits/pushes in both
repositories and CI verification after local checks. Source e461f38 owns shared
activation, flap and exact-tick timeline recipes. Python now independently plans
them and provides an in-memory player with cancellation, generation fencing,
rendered-state supersession and task drain. All 64 foundation tests and imported
vectors pass locally under the unchanged no-network audit; two normal-host-loop
tests await isolated HA CI. Core Release analyzer build
and all 96 tests pass with zero warnings/errors/skips. No new dependencies,
hardware/API/key/production-data access or local native UI. Preview is not wired
to HA entities/actions and does not prove physical timing/direction. Earlier
pending notes below are pass history, not current status.
The initial full gate blocked Windows asyncio's internal socket pair as intended;
the single-thread test loop now forbids I/O and needs no socket. Windows also
rejects an empty select descriptor set, handled by the test-only no-I/O selector.
Production asyncio and validation security policies remain unchanged.

Shared rejection delivery: authoritative Windows commit 80dd40e and Python
consumer 412cea2. HA run
[38823479555](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38823479555)
passed all three jobs: 57 foundation tests on each of Windows/Linux and 67
isolated HA tests, no failed/skipped required tests. Both local consumers also
passed all 41 shared rejection cases; Core Release analyzer build and all 95
Core tests passed. The Windows broader Release/Debug validation is tracked by
[38823375601](https://github.com/bradleymauk/VestaHome/actions/runs/38823375601),
not inferred from the local Core-only result. Positive vectors remain passing;
error codes/declared paths, duplicate rejection, discarded-branch syntax and
Unicode whitespace/type-error precedence now match for this corpus. No live
system access or local native windows. Earlier pending notes are pass history.
SPEC-006 remains open for animation and behavior beyond the frozen corpus.

SPEC-006 shared rejection slice (2026-10-15): owner approved reviewed commits/
pushes and CI verification in both repositories. Authoritative source 80dd40e
adds 41 composition-invalid-v1.json cases, recursive duplicate rejection and
bounded full-source template scanning. Python authenticates that exact committed
snapshot; all prior schema/value/vector hashes remain unchanged except the two
owning specifications. Local Core analyzer build is warning/error-free with 95
tests passing. Local Python gate passes 57 tests, including all 41 shared typed
codes and declared paths plus all prior positive vectors. Hosted CI is pending.
No device/API/key/production-data access, new dependency or native local UI run.
Initial sandbox Git-fixture denial was resolved through approved-access workflow
execution, not a gate change. First source push hit a transient GitHub commit_refs
failure; remote tip was checked and the unchanged commit then pushed successfully.

VBML/template delivery 922e2ca passed hosted run
[38822360641](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38822360641):
all three jobs, 56 foundation tests on each of Windows/Linux and 67 isolated HA
tests, no failed/skipped required tests. Every existing composition vector now
has an independent compiler consumer: 16 text, two VBML and one safe template,
including complete-cell/portable round-trip assertions. Extra authored safety and
layout cases passed on both platforms; HA lifecycle/edit coverage remains green.
This verifies the current bounded compiler slice, not full negative-case parity,
animation, publish, hardware or installability. No live API/device/key access.
Prior pending-execution notes below are retained checkpoint history.

SPEC-006 VBML/template slice (2026-10-15): owner approved commit/push and isolated
CI verification. All 19 existing composition vectors now compile independently
through text, VBML or templates, with complete logical-cell assertions. The new
local gate passes 56 tests. Extra tests cover strict input/errors/paths, props
before decoding, raw precedence, overlays, flow, justified layout, all private
VBML values and Local API Filled exclusion, template branches/injection/limits.
Added authenticated VBML/template contracts at the unchanged source revision;
private code generation separates VBML and Local API maps. No new dependency,
official package reuse, live compose/API call, key, board or production data.
Hosted execution is pending. Full SPEC-006 remains open: animation and broader
shared negative vectors/Windows reconciliation are still required. Python rejects
duplicate VBML members and malformed/nested template constructs; Windows has
permissive cases, so these authored safety tests are not full negative-case parity.

SPEC-006 text delivery 8af245e passed hosted run
[38821320033](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38821320033):
all three jobs, 46 foundation tests on each of Windows/Linux and 67 isolated HA
tests, no failed/skipped required tests. All 16 shared text vectors compile/throw
independently with full 132-cell, warning and typed error/index assertions. New
edge tests pass on both platforms; existing HA read/edit/lifecycle tests remain
green. No live API, device, key or production data access. Text slice verified;
SPEC-006 remains incomplete for VBML/templates and animation. Earlier pending
execution notes below are checkpoint history, not current state.

SPEC-006 text slice (2026-10-15): owner approved commit/push and CI verification.
Pure logical formatter independently consumes all 16 pinned text vectors (12
successes, four typed failures), complete cells/round trips and ordered warnings
with UTF-16 source indices. Local gate passes 46 tests, including extra alignment,
full supported text vocabulary, exact capacity/overflow, normalization, surrogate,
invariant-casing, immutability/redaction and invalid-input/option checks. Formatting
and error contracts are authenticated imports at the unchanged source revision;
no new dependency, generated expected message, native public input, HA/board/key
access or upstream spec edit. Hosted result remains pending. VBML/templates and
animation remain outstanding; this is text parity, not completed SPEC-006.

Connection editing/key-replacement delivery ba4b4d6 passed hosted run
[38819285746](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38819285746):
all three jobs, 38 foundation tests on each of Windows/Linux and 67 isolated HA
tests, no failed/skipped required tests. Verified optional key retention, required
reauth key, failure/cancellation without save, duplicate rechecks, concurrent and
abandoned forms, same-entry update and actual reload/old-coordinator release.
This completes the planned fake-tested HA-002 setup/read/refresh/edit foundation,
not full HA-002/live-device acceptance or HACS readiness. No real HA, board, key,
production data, new dependency or shared-contract change was used. Prior pending
execution notes below are retained checkpoint history, not current state.

HA-002 connection-edit/reauth slice (2026-10-15): owner approved commit/push and
isolated Linux verification. Implemented read-verified reconfigure and reauth,
optional keep-key semantics for edits, required new key for reauth, same-entry
update/reload, stale-form/entry/flow guards and duplicate rechecks. New actual HA
tests are authored; local foundation gate passes 38 tests. Hosted execution is
pending this delivery. No dependency/contract changes, real credentials/devices,
enablement, send, sync or deployment. HA-002 delivery status remains partial until
the full required isolated suite passes; no physical-board parity is claimed.

Refresh/lifecycle delivery 4a2b291 passed hosted run
[38812300356](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38812300356):
all three jobs, 38 foundation tests on each of Windows/Linux and 47 actual HA
tests, no failed/skipped required tests. This verifies listener-driven timing,
polling opt-out/manual refresh, batching, stale-state recovery, active-read drain,
late-result rejection and entry setup cancellation with synthetic inputs only.
The native HA runtime_data deletion assertion is corrected without runtime or
quality-gate changes. No real HA/board/credentials were used. HA-002 remains open
for reauth/reconfiguration; no entities, user-facing refresh action or live-device
parity is claimed. Earlier pending/retry notes below are checkpoint history.

Refresh checkpoint e9321fa passed both foundation jobs in hosted run 38812098709;
46 HA tests passed, with one unload assertion and its fixture cleanup failing.
The pinned HA config_entries.py explicitly deletes runtime_data after successful
unload; tests incorrectly expected None. Corrected to assert NOT_LOADED and absent
runtime_data, and use entry state for cleanup. The read had drained successfully;
no runtime behavior, isolation or required test gate was weakened. Hosted retry
must pass before this lifecycle slice is declared verified.

HA-002 refresh lifecycle slice (2026-10-15): BoardCoordinator and synthetic HA
regressions are implemented locally. HA owns listener-driven 30-minute timers,
manual debounce, first-refresh admission and stale/availability transitions;
application shutdown cancels/drains a read and rejects late publication. No entity,
manual UI action, reauth, send or real-system access is included. Local foundation
gate passes 38 tests; owner authorized this pass's commit/push and isolated Linux
verification. Hosted execution remains pending. Dependency pins and shared
contract baseline are unchanged.

Final setup-flow checkpoint d71b0dc passed hosted run 38810947658: all three jobs,
38 foundation tests on each of Windows/Linux and 38 isolated HA tests. This
supersedes the earlier whole-path-test pending note below.

Setup-flow delivery 7f220de passed hosted run
[38810729567](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38810729567):
38 foundation tests on each of Windows/Linux and 37 actual HA tests, no required
skips/failures. A final whole-path test additionally joins the real flow validator,
transport and decoder with only the HTTP/session boundary faked; its hosted result
is pending this evidence checkpoint. Earlier pending-execution notes below are
retained pass-time evidence, not current status. HA-002 remains incomplete until
ongoing refresh/coordinator lifecycle and reauth/reconfiguration are implemented.

HA-002 next slice (2026-10-15): owner authorized committing/pushing this reviewed
setup-flow pass and verifying isolated Linux tests. Existing-key manual config
flow, bounded read-only verification, generated private mapping, initial entry
load/unload and synthetic regression tests are implemented. No enablement, send,
polling, entities, reauth, sync or live-system access is included. Local foundation
gate passes 38 tests; actual HA flow/client/entry execution awaits the authorized
push. No new dependencies or dependency-lock changes. The existing contract
revision now additionally imports authenticated bit-values.json, not edited values.
Credential storage/backup/HTTP limits are explicit in the form and architecture.

Isolated HA environment delivered in 3811a5f. Hosted run
[38809677882](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38809677882)
passed all three jobs: 33 foundation tests on each of Windows/Linux and six
actual HA fixture health tests on Linux. Local foundation gate also passed all
33 tests. No failed/skipped required tests; the documented resolver experimental
warning and narrowly guarded upstream deprecation exceptions remain visible policy,
not a claim of a warning-free third-party dependency graph. The reviewed graph
contains 152 exact artifacts, including two explicitly reviewed source builds.
No real HA server, board, credentials or production data were used. This closes
test-environment admission only; config flow, transport, coordinator and HACS
installability remain incomplete.

## Checkpoint investigation history (superseded status, retained evidence)

Run 38809125100 confirmed that the harness records every socket rejection and
rejects any such attempt at teardown, independently of caught exceptions/warnings.
The deliberate socket/DNS probe now runs in a minimal isolated child under the
same audit guard. The HA process makes no attempts and its tracker/assertions are
unchanged. No sockets/DNS were admitted by the previous failures. All other five
health checks continued passing. The complete health gate remains required.

Hosted run 38808886618 reached actual HA tests: five passed. The network-denial
test observed the intended harness warning emitted before SocketBlockedError, so
fatal warnings stopped that deliberate rejection case. The test now asserts the
exact warning plus exception, rather than suppressing warnings or weakening the
network guard. Temporary config/storage, event detachment and logging denial had
already passed; the full six-test health gate still requires a green hosted run.

Retry 38808698484 reached backoff._async, a second caller of the same deprecated
API. Before changing the scope, inspected all matching call sites in the exact
hash-verified wheel: only _decorator and _async use it. The same exact warning is
now scoped to those two modules, with both exercised by the local regression;
unrelated/application warnings remain fatal. Actual HA health remains pending.

Retry 38808410682 advanced past the first upstream warning, then stopped on
backoff 2.2.1's asyncio.iscoroutinefunction deprecation during HA import. Added only
that measured exact warning/module/category with a backoff-version guard, retaining
fatal application warnings. Dependency installation and both foundation lanes
passed again; actual fixture execution is still pending this correction.

First Linux environment checkpoint 8d1ade2 installed its complete strict dependency
graph successfully in hosted run 38808126512. Both foundation lanes passed. HA
fixture collection stopped on the exact upstream HomeAssistantApplication/aiohttp
subclass DeprecationWarning. Added an exact message/module/category exemption,
guarded to HA 2026.10.1, with a regression proving unrelated warnings remain fatal.
This is a documented upstream exception, not a warning-free upstream claim or
permission to weaken the application's warning gate.

HA-002 isolated Linux environment pass (2026-10-15): owner authorized committing/
pushing this reviewed pass and verifying hosted Linux tests. Current local
foundation/policy gate passes 32 tests. Exact Linux metadata resolution covers
152 packages; license/advisory/artifact snapshot has no missing declarations or
PyPI advisory records. Binary-only resolution exposed two upstream source-only
dependencies; reviewed/pinned exceptions and a hash-constrained backend are
documented, without weakening the foundation gate. No HA is installed on Windows.
Six actual HA fixture health tests are prepared for the new Linux job; execution
is pending the authorized checkpoint. Fake-response config-flow tests follow only
after this fixture environment passes; no actual config flow/client is claimed yet.
The uv build-hash experimental warning is retained, not reported as zero warnings.

Checkpoint repair b516136 is pushed. Hosted run
[38801130403](https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/38801130403)
passed the exact foundation gate on Windows and Linux (21 tests), following the
captured YAML failure. The new HA-002 preparation below is a separate local slice,
not included in that hosted evidence.

Delivered foundation: 37e1cf7 on main; Windows handoff: 48bfba5. First hosted run
38800717081 failed before jobs started. A local YAML parser reproduced the
dependency command's unquoted `: ` syntax failure. Corrected to a folded block
scalar and added reviewed hash-locked PyYAML 6.0.3 plus a required parser and
regression case. This follow-up is part of the approved checkpoint validation;
no prior CI success or HA runtime parity is claimed.

Owner authorized commit/push of the reviewed foundation on 2026-10-15, followed
by continued HA-002 work. Earlier uncommitted/unauthorized statements below are
pass-time history, superseded for this checkpoint. Run the exact local gate,
deliver this foundation, and inspect its hosted Windows/Linux results before
claiming CI parity. Live HA/device/credential access remains unauthorized.

## First foundation slice

- [x] Separate private repository and independent local checkout.
- [x] Hash-pinned offline contract import and drift controls.
- [x] Immutable logical 6 by 22 message and strict portable JSON.
- [x] Consume shared portable rejection vectors and success-message fixtures.
- [x] Validate and record this slice before treating it as complete.

Evidence (2026-10-15): CPython 3.12.14 offline gate passed 13 tests, zero
warnings/errors/failures/skips. Includes all 18 shared negative-message cases,
the success fixtures' expected-cell round trips and every logical schema value.
The gate blocks socket operations; import reads authenticated committed Git blobs,
never uncommitted source or network content. Text policy covers LF/UTF-8/no trailing
whitespace and Python syntax. This is not a full linter/type-checker/coverage/HA
runtime/HACS/device pass. No dependencies were installed. Changes remain local and
uncommitted; no new commit/push was authorized for this slice.

Initial file creation hit an external-checkout directory permission boundary;
creating the owned test directory with approved access resolved it. Initial text
check caught the GitHub README's CRLF checkout; authored foundation files were
normalized to LF without changing hash-pinned contract bytes.

## Next slices, in order

1. HA-003 / HA-002: revise/review direct-board-typing layouts in INTERFACE_DESIGN.md
   before frontend implementation; expose logical-message Send actions, then build
   direct board editing and read-only Current. No text/VBML/template UI in the first release.
   Coordinated read/send/readback verification is the current pass above, not yet
   a user-ready Send feature. Connect
   preview lifecycle with explicit ownership; current device state stays distinct.
   Keep all three CI jobs and fake-only isolation. SPEC-006 corpus
   expansion follows discovered edge cases, never a claim of exhaustive parity.
2. HA-001: review HACS metadata/brand assets/installability alongside working entities;
   the initial manifest alone is not release readiness.
3. Separately authorized disposable HA installation testing, then real HA/device
   testing when available. No physical board is currently available. Distribution
   readiness remains deferred; test installation does not authorize publication.

Windows gateway BACK-055 and cross-application sync BACK-054/056 are separate.
AI, search, OnAir migration and release distribution remain deferred.

## HA-002 pure input preparation — 2026-10-15

Added immutable/redacted existing-key input drafts and pure HTTP-origin/key
validation. Five synthetic tests cover canonicalization, explicit port preservation,
invalid/credential-bearing/control-character URLs, IPv4/hostname admission,
header injection, safe repr/errors and immutability. All 26 current tests and
lint/format/text/contract/YAML gates pass locally on pinned CPython, zero warnings/
errors/failures/skips. This code is not an HA config flow or verification/client;
no inputs are saved or transmitted. Official auth/networking docs were rechecked,
without executing API examples. No real keys or production data were accessed.

No Linux environment is installed locally (WSL was checked read-only; not installed
or changed). Next review/lock the HA/test-harness transitive graph for hosted Linux
and establish actual isolated HA fixtures before config-flow/platform imports.
Do not install HA into Windows or claim the foundation workflow tested HA itself.
Then implement fake-tested config flow, bounded transport and coordinator lifetimes,
followed by SPEC-006 composition parity and HA-003 presentation/actions.
This preparation and evidence update remain uncommitted after the delivered
foundation checkpoint. Full HA-001/HACS installability and HA-002 stay incomplete.

## Toolchain foundation pass — 2026-10-15

- [x] Selected released HA 2026.10.1 and compatible test harness 0.13.372 as the
  future platform baseline, without installing either or claiming a full graph lock.
- [x] Exact CPython 3.14.8 and Ruff 0.17.1; reviewed licenses/distribution pins,
  official Windows archive SHA-256 and two binary Ruff wheel hashes. Private
  bootstrap completed under artifacts/tooling; no system Python/PATH/registry edits.
- [x] Required Ruff lint/format, exact runtime/tool versions, fatal warnings,
  contract/text integrity, nonempty/no-skip/no-expected-failure test gate.
- [x] Read-only, immutable-action Windows/Linux CI uses the same gate. This is
  source/contract evidence only until an authorized push produces a hosted run.
- [x] Seven automation contracts cover wrong versions, commands/timeout bounds,
  result admission, actual blocked socket/DNS attempts, workflow pins and locked
  dependency/bootstrap constraints. All 20 tests passed on pinned Windows Python,
  zero warnings/errors/failures/skips. An isolated source copy with its own empty
  Git metadata passed the same gate using the private interpreter; it had no
  neighboring spec checkout or imported Git history. This is not a cloned-commit
  or Linux runtime pass. Ruff import/format fixes were mechanical and left imported
  contract/generated-value bytes unchanged.
- [x] Bootstrap PowerShell syntax and a one-time pinned PSScriptAnalyzer 1.24.0
  selected-safety-rule check passed. That review reused the Windows checkout's
  verified development analyzer only; HA builds have no cross-checkout dependency.
  Persistent cross-platform PowerShell linting is not part of the current CI gate.

No HA imports/connections, real credentials/devices, dependency graph for HA,
manifest/config flow, native tests, deployment or publication were used. No new
commit/push authorization was given; both repositories' new work remains local.
