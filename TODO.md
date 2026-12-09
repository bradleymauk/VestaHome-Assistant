# VestaHome Assistant work status

Live task status is in [Assistant Issues](https://github.com/bradleymauk/VestaHome-Assistant/issues).
The one private [Development Project](https://github.com/users/bradleymauk/projects/1)
is a cross-product view. The parent VestaHome TODO provides the Issue migration
index. Existing BACK/ENG/HA IDs and acceptance boundaries are preserved.
See [FRONTEND.md](docs/FRONTEND.md) for implementation ownership.

## Historical evidence archive — live tracking moved 2026-12-06

December 9 local documentation reconciliation preserves the public reader
pages and current developer instructions at [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
The documentation home, contributor entry points, guide links, and tracking
ownership references are reconciled; release qualification remains separate.

December 9 local development-folder cleanup is recorded in
[repository layout](docs/REPOSITORY_LAYOUT.md). Test lanes and original pins are
preserved; no product change, Git publication, CI run, or HA deployment is claimed.

All dated work-status and pending/complete statements below are retained evidence
at their recorded candidate, not a competing live backlog. Later references to
the parent TODO as canonical are superseded by repository Issues. Installed
acceptance, deployment and release readiness must be updated in the owning Issue.
No implementation or previously completed acceptance is reopened by migration.

## BACK-161 HA Green platform preparation — 2026-12-09

Before the change, two entry platform waits were 25.95 s and 25.32 s, of
which only 28.4 ms was inside the measured module body window. The entry
totals were 26.08 s and 26.16 s. Earlier HA Green worker sampling captured
unrelated integration imports on Core's dedicated import worker during the
same pre-body wait. No worker sample was taken on the December 9 baseline.

After the code-only deployment and one Core restart, the import batch took
441.8 ms in the integration setup, including 14.7 ms of executor queue
time and 403.2 ms of worker time. Both entry imports hit HA's cache. The
entries completed in 382.4 ms and 3,124.5 ms. The integration setup
completed in 8,209.4 ms, including 5,440.3 ms for Library startup.
The workspace and Library loaded a category count and preview. Debug
logging was confirmed enabled. No physical-board publish was performed.
The backup contains only the four changed Python files under
`/config/vestahome-code-backups/platform-startup-20261209`.

## BACK-161 HA Green Library initialization — 2026-12-09

The original Library startup phase took 5,440.3 ms at 08:55 ET. The code-only
diagnostic restart at 09:03 measured 3,689.1 ms, including 3,564.9 ms for the
snapshot and 4.6 ms to open SQL. The first optimized run at 09:09 measured
6,881.9 ms, including 6,772.2 ms for the snapshot. The final code-only restart
at 09:13 returned in 4,973.5 ms, including 4,852.2 ms for the snapshot.
Connected validation was 240.3, 2,468.0 and 172.7 ms in the three instrumented
boots. Worker CPU was 823.7, 825.7 and 763.3 ms. These measurements show where
startup spends time and do not establish a repeatable installed speedup.

On a disposable 400-Board/200-Rotation fixture, a competing Python thread
increased the same complete admission from 47.6 ms wall / 46.9 ms CPU to
10,802.3 ms wall / 78.1 ms CPU, with identical admitted metadata. This demonstrates
the effect of interpreter contention on the validation workload. It does not
identify the thread or lock responsible for the installed waits.

Startup reuses only exact immutable manifest/run decodes, reads catalog registry
and overlays together, streams category rows, and scans ownership lineage once.
The original snapshot, integrity, timestamp, authorization and recovery checks
remain in place. The Library reopened with its category count and preview and
debug logging was enabled. No physical-board publication was performed.

## BACK-161 HA Green Library worker contention — 2026-12-09

Temporary in-Core sampling used native thread CPU and runnable clocks, wait
classes and code labels only. The 09:38 ET traced startup spent 12.21 s in
Library initialization. The worker accrued 0.90 s CPU and 10 ms runnable
wait. HA's import executor accrued about 7.0 s of CPU with Matter import
frames sampled and 1.46 s with Samsung TV import frames sampled. At 09:41 ET,
the 4.19 s restart placed worker futex samples inside receipt-reference reads,
Board saver and deletion validation, and Rotation validation. The calibrated
wait addresses did not identify an exact userspace mutex.

An offline SQLite metadata test with competing Python work reduced wall time
from 1.66 s to 0.45 s by returning one bounded page per SQLite result, with
identical rows. The deployed code batches those handoffs for receipt references,
ownership and attribution while retaining the existing checks, receipt
precedence, fresh snapshot, deadlines and recovery. The 09:46 ET traced
restart took 3.67 s. Remaining waits in Board and Rotation scans coincided
with CPU time on the import executor under OpenAI Conversation import frames.
The normal startup logger was restored and the temporary sampler was removed.
The two clean restarts measured Library initialization at 1,979.5 ms and
2,540.3 ms, with 736.8 ms and 753.2 ms of worker CPU. Overall integration
setup took 7,711.9 ms and 16,520.6 ms. Native removal reconciliation was
the slowest stage on both clean runs. The browser loaded Library previews
on both boots and verified 271 Board category entries on the second.
Debug logging was left enabled. No physical-board publication was performed.

## BACK-121 automatic Library upgrade

HA startup now runs registered Library upgrades before admitting clients.
Source validation covers schema 7 through 9 to 10, product-bound receipt migration,
backup failure, interrupted cutover,
and held client admission. Installed HA Green migration and Linux HA startup
qualification remain pending. [Upgrade and recovery](docs/CATALOG_UPGRADE.md#connected-note-library-startup-upgrades-back-121)
owns the procedure and contract for future steps.

## BACK-121 / BACK-150 / BACK-158 Note Library follow-through

The shared dashboard card now admits Playground Assistant Note, renders the
verified visible frame, and opens the corresponding workspace editor. The
dashboard card and workspace refresh Current from its own post-commit scope.
Installed dashboard placement, reconnect and visual acceptance remain open.

Note writes signal the existing observation carrier without invalidating
Flagship views. Open Note views revalidate authorized metadata after peer
changes. HA pages the category rail and separates preview admission and
Schedule refresh from Note mutation outcomes. A Note observation retries an
overtaken metadata read in the same view and reuses a preview only for the
same revision and authority. Note Saved and Deleted use the shared
category-wide Board selection and bounded verified batch sequence. Permission
metadata comes from the same connected role policy as Flagship. An uncertain
reply stops later writes, and original lookup does not resume them. Note
clipboard input uses the shared Playground editor and retains its rectangular
plain-text fit check. Paired Windows receipt review
checks both collection generation and policy revision. The existing HA Schedule
client owns product-aware reads, writes, and original lookup for both products.
Note keeps its typed payload and persisted original checkpoint. Rotation moves
use the compact Note peer delta, and immediate Rotation changes use the verified
receipt delta when supplied. Note History uses the existing exact deletion
review. Recovery checks the retained original and never starts a deletion.
Schedule list and preview reads for both products honor the active view through
the final response. A retired read cannot replace the current schedule scope.
The Library dialog shares Board page retirement, verified projection reads, and
selected preview admission across products. Manual and peer refreshes use the
current view scope.
A same-view refresh keeps authorized rows visible while metadata is pending,
and a refused authority clears the view. Note and Flagship use the same policy
check before replacement rows are read. Note keeps display proof separately from
write readiness so a transient failure cannot bypass the next policy check.
Library browse windows, category rails and bulk review share one traversal for
row and continuation admission. The rail keeps its generation and request-budget
checks, and bulk review still checks permissions and closing authority.
Saved and Deleted Board lists now share row adoption across products. Offline
tests cover mid-refresh selection and scroll changes, category fallback, and
incoming Flagship rows held until the closing authority check.
Note and Flagship Board renames use the same metadata-only Library peer delta to update the
admitted row and keep page anchors. A pending frame for the old revision
retires and counts remain unchanged.
Note and Flagship use the same original-outcome review flow and Board dialog,
with verified live and Deleted frames and a closing policy proof. After
confirmation both check the retained receipt before acknowledging an unknown
outcome. A retired review leaves the original available for later lookup.
Installed acceptance
still needs the held-preview and role-change scenarios.

Board paging now validates the same cursor fields for Note and Flagship,
including collection, generation and query scope. A Note point read and a
retained preview use the same board identity, revision, category and lifecycle
checks. Cached frames cannot survive a mismatched row.
The Note gallery uses the existing Board details batch for a visible window
with multiple missing frames. A stale batch falls back to exact point reads
for the still-current tiles. Authority loss retires the projection.
On same-scope refresh, a retained Note row accepts local selection and focus.
Only an admitted replacement page may start the new selected preview or act
on the record.
The continuous Board list also resumes a keyboard range after rebuilding
an overtaken window. Both products require matching authority, retained
range and boundary rows, and the same view and focus. It can try one more
append before retiring the selection intent.
Initial and refreshed Board windows use the same cursor fallback and
closing proof. The projection carries the admitted cursor to both callers
and the Flagship catalog supplements.
Overtaken page or category metadata stops admission before optional catalog
frames are requested. The closing authority proof still gates adoption.
Flagship Saved and Deleted use the same selection controller during a move
and during regular browsing. Selection and focus paint immediately. The
move-time path excludes captured targets and only changes local selection.
A stale selected Note preview requests its current category window once and
admits a replacement frame only against the refreshed row.
The Note Rotation source gallery and the cold Flagship fallback show admitted
rows while visible frames load. Add and drag require the exact current frame
in those projections, with independent authorization for publication and
subsequent writes. A reply from a retired expander cannot repaint its source
tiles. Flagship can still use the existing bounded observation snapshot when
it already includes verified frames.
The shared Rotation browser retires an overtaken preview in place when an
exact-revision read reports that the row changed. Metadata, row focus and
scroll survive while the browser refreshes the scoped catalog.
Rotation row Edit and Copy use the same active-product admission for button
state and dispatch. An unresolved outcome for an inactive product does not
disable the reviewed actions in the active one.
Saved and Deleted reconcile the preview window once when exact reads begin.
Each later reply paints only its matching row.
Both products use the same Rotation gesture queue. A queued action captures
the active client and its connection generation, exact row and access scope.
A replacement client or unresolved original retires waiting actions before dispatch.
Both products publish verified move receipts before filling the remaining
preview window after queued writes.
Continuous Saved and Deleted Board paging uses the shared page and authority
reader for both products. The closing policy proof still fences each append.
Initial and positioned Board loads share invalid-cursor recovery, scoped to
the requested category. Closed and superseded Note reads retire quietly.
The continuous list owns Note Saved and Deleted scroll paging.
Flagship and Note selected Board previews share one latest-selection lifecycle.

The shared Rotation commands now admit Note definitions under the Note
Library scope, with product-scoped metadata and preview reads. The saved
definition and original receipt survive reopening the shared store. The
connected Rotation permit and scheduler now bind the exact Assistant Note
target and use the shared run and occurrence ledgers. Offline tests exercise
immediate and scheduled publication, read-only lookup of run and Schedule
receipts, and Flagship isolation. The shared connected Schedule renders Note
Rotation frames through its existing preview. Explicit Resume checks the
visible Note target. On the attached Schedule ledger, Hide persists the
connected Note Rotation pause in the same transaction as visibility. Show
leaves paused occurrences for explicit Resume. Note and Flagship use a
shared Library page admission check and the same authorized read dispatcher.
The Library binds shell actions once across products and retires Note through
the shared dialog lifecycle, including when a browser close event is delayed.
Rotation catalogs share the Library read retry policy and cancel backoff when
their section or tab retires.
Both Board projections share opening authority admission. Flagship also
passes the view check to its category and supplemental reads and reuses
the opening policy for the Rotation blank source.
Both products now admit the loaded Board window and category rail together.
Flagship adds its existing catalog originals and Rotation blank source to
the same proof. A retired view stops before dispatching further reads.
Note and Flagship use the same Board row metadata updater. Verified changes
keep the row and action nodes in place while exact revision checks still
replace outdated previews. Saving a rename respects focus outside its row.
Category-only moves repaint the category field without rebuilding the
author badge or identity text.
Saved and Deleted now use one inline Board preview painter for frame
reconciliation and attribution. Each caller still admits its selected
record against the active Library scope and exact revision.
Library rows and tooltips,
History, and Schedule use the same stored-frame preview renderer. The Note
Library toolbar and row load actions both revalidate the exact selected record.
The existing Rotation editor uses typed Note metadata, previews, save receipts
and the exact Assistant Note target for publication and Schedule. The shared
Schedule ledger holds typed Note Board and Rotation playback state. Note Rotations
now use the existing Saved and Deleted Rotation controller for typed previews,
selection, category counts and receipt recovery. The shared Board page reader
rebuilds the loaded window when a scoped refresh overtakes a continuation.
Both products use the same Schedule change envelope and original lookup
lifecycle. Connected Save attaches the overwrite review to the prepared
record and revision. The registered upgrade to Schedule schema 4 moves
the Note occurrences and originals into the shared Schedule payload in the
same transaction as the matching History state update. Interrupted migration and
post-commit original lookup have disposable fixture coverage. Installed
migration and desktop acceptance remain open.

## Library tab navigation — 2026-12-03

The shared Library measures category insets from the scrollport before rows
arrive, separates Board list scroll by view and category, and keeps deferred
Rotation previews from reclaiming keyboard focus. All 1,946 offline frontend
tests passed.

The navigation build `011ca3750bad6a228cecab3e` matched all 161 served frontend
asset hashes. Desktop smoke navigation selected Saved, Deleted, Rotations, and
Boards without a Refresh Library prompt. The held-preview case was verified
offline. The subsequent alignment build `4947e7dcea4d679e7b62d324` passed all
1,946 frontend tests. After Core restarted, its served alignment module matched
the tested source, the browser showed `board` and `row`, and VestaHome debug
logging was confirmed enabled.

## HA-003 reconnect continuity — 2026-12-01

The standalone startup loader and mounted workspace now use the same
reconnect card treatment and recovery actions. The Codex browser observed
both installed views and the original panel returned automatically after
Core restarted. A disposable Playground edit reappeared after the panel
finished loading and the Library opened in the same tab. All 506 runtime
hashes matched and VestaHome Assistant debug logging was enabled afterward.
The draft handoff remains in memory in the current browser document.

## Boards refresh during concurrent moves — 2026-12-01

BACK-150/158. A live HA diagnostic queued three disposable Boards while a
second Codex tab had Boards open. The first deployment reproduced the
access-change banner and recorded `phase refresh reason stale_generation`.
The corrected read retries either stale response from page one under the
same verified authority. The active Rotation editor retains its existing
revalidation behavior. All 1,867 isolated frontend tests passed.

Installed asset revision `2039d12bf4c7441eea6bda58`. All 504 HA runtime
files matched after deploying the Boards and latest native calendar
updates. Core restarted and debug logging was confirmed enabled.
In the corrected browser run, Boards updated from 73/0 to 70/3 without
the access banner. The return move briefly showed Updating Library and
recovered automatically to 73/0. The disposable boards were returned to
their original category. The automated 73-board Saved drag left counts
unchanged, so it provides no large-batch result.

The December 1 2:28 p.m. Eastern cross-app repeat verified the large peer
update. While the owner moved 73 Boards in WPF, the open HA Boards tab
showed Updating Library and then changed the source from 73 to 0 and
category `a` from 0 to 73 without manual refresh. The access-changed
banner was absent across 62 browser samples.

BACK-150/158 progressive counts. The next installed HA build reads active
category counts in one authorized snapshot while the existing Boards page
refresh verifies rows and thumbnails. The browser keeps its last verified
row authority. It uses only newer count snapshots from that same collection
and policy revision. All 2,558 offline foundation and 1,869 frontend tests
passed. Core restarted, debug logging was confirmed enabled, and the
browser used asset revision `b79115d49f03dd1d7b2903c7`.

An installed two-tab HA test showed all intermediate counts, from 103/0
through 102/1 and 101/2 to 100/3, and the reverse move restored the fixture.
The first observed count change was 0.47–0.48 seconds after queue admission
and final counts appeared at 0.92–1.13 seconds. Six verified count reads
took 31–192 ms. No access-change banner appeared.

The owner-operated December 1 2:45 p.m. Eastern WPF repeat verified 73/73
in 16.00 seconds to WPF count paint, with one successful local journal
replacement retry. HA's first browser sample showing 72/1 arrived 0.37
seconds after the drop. It sampled intermediate count pairs while the
full Boards read retried, kept the paired total at 73, and showed 0/73
at 16.39 seconds without an access-change banner or manual refresh.
The 73 HA count reads took 78 ms at the median and 179 ms at the 95th
percentile. The prior run first showed updated HA counts at 15.47
seconds and reached WPF count paint at 14.13 seconds. These are two
individual runs and do not isolate a cause for the WPF elapsed difference.

The follow-up to the reported blink keeps the verified Boards surface
while coherence checks retry, and leaves the independent counts live.
Asset revision `f85eb0d72cd7d63076686cbd` was deployed with the friendly
Diagnostics Data timestamp. All 504 runtime files matched, Core restarted
with debug logging enabled, and all 1,868 offline frontend checks passed.
Two Codex tabs verified the three-board move and its reversal. Intermediate
counts appeared, all five visible gallery buttons stayed present, and
neither Updating Library nor the access-changed banner appeared in the
samples. Diagnostics displayed the friendly timestamp and exact tooltip.

## Current Library move attribution retention — 2026-12-01

The December 1 full runtime deployment included BACK-078 automatic
attribution retirement, BACK-162 Workflow Diagnostics and BACK-150/158
bulk-move performance. All 504 runtime files matched the checkout.
Verified code backups are `bulk-move-parity-20261201-125304318` and
`full-runtime-parity-20261201-125545751`. Core restarted in the Codex
browser, VestaHome debug logging was enabled, Saved loaded 239 Boards
and 179 Rotations, and admin Diagnostics Data refresh advanced the
snapshot timestamp. Live disposable purge/History verification, non-admin
Diagnostics visibility and matched 73-item timings remain open. No
offline historical attribution removal was part of this deployment.

The next HA deployment includes the BACK-078 offline tooling follow-up
(`attribution_retention.py`, `content_admin.py` and their current runtime
dependencies). It reports separate `expired_history` and `purged_library`
counts. The handoff recorded 2,555 offline checks and the storage scale
gate passing. Verify installed `review-attribution --help` and debug
logging. Live maintenance requires the separate stopped-host workflow
and matching backup in [CONTENT_BACKUP.md](docs/CONTENT_BACKUP.md#attribution-retention-back-078).

The December 1 follow-up installed all 12 runtime differences and verified
the 504-file runtime against checkout. It includes the calendar views and
deep links, Diagnostics styling and expanded offline attribution tooling.
The Codex browser confirmed Core returned after restart and integration
debug logging stayed enabled. Backup: `ha-followups-20261201-131350688`.

BACK-078 extends the existing offline maintenance command to exact eligible
Board and Rotation move stamps within the current Library. The approved
plan binds the exact keys and verified backup. Current revisions, outstanding
reservations, retained receipt references and unfamiliar subjects stay
protected. Existing retired-scope rules are unchanged. The disposable
regressions verify removal, retained and pending original lookups and
complete archive recovery. The pinned foundation gate passed 2,537 tests.
The three focused cases also passed, including the additional connected
Rotation case. No installed data maintenance was performed.

Category-only `move`, `move_original` and `rotation_move` no longer add
operation or revision actor stamps. Caller authorization, participant
validation, mutation receipts and original lookup still use their existing
owners. The disposable connected test commits both Board and Rotation moves
at the configured attribution limit, verifies their original receipts, and
confirms a different actor cannot recover them. Existing stamps still follow
the offline maintenance path. The pinned foundation gate passed 2,539 cases,
and the synthetic Library scale gate passed through 2,500 items.
Both BACK-078 runtime files were deployed on December 1 under code backup
`flagship-attribution-capacity-20261201-155443`. All 503 runtime hashes match.
After Core restarted, the Saved Library loaded 238 boards and VestaHome
Assistant debug logging was confirmed enabled. Installed mutation and offline
cleanup evidence remain open.

The HA attribution limit was raised to 20,000 on December 1. All 40 focused
attribution and recovery tests passed, including admission of entry 20,000
and rejection of entry 20,001. The one-file deployment verified all 503
runtime hashes and retained code backup
`flagship-attribution-20000-20261201-160036`. After Core restarted, Saved
loaded 238 boards and debug logging was enabled. Offline removal still
requires a stopped host, a fresh exact plan and a verified matching backup.

The local BACK-078 candidate also omits actor stamps for Board category renames
and Rotation category metadata updates. The disposable connected fixture
reproduced the capacity rejection before the change. It now verifies both
commands at capacity, checks that the existing stamps are unchanged and
recovers each original receipt for the authorized actor only. The 23 focused
checks include connected Board and Rotation Restore. All 2,541 offline
foundation tests passed, and the synthetic Library storage gate passed through
2,500 items. The category-metadata writer was deployed on December 1 after
hash-verifying the previous runtime file and its code backup
`flagship-attribution-category-20261201-112317`. Core restarted and Library
readiness returned after a transient startup wait. One disposable Board and
one disposable Rotation each moved from Deleted to Saved through Restore in
the Codex browser. Integration debug logging was re-enabled and verified.
Offline removal remains open in the parent backlog. See the stopped-host
procedure in [CONTENT_BACKUP.md](docs/CONTENT_BACKUP.md#attribution-retention-back-078).

The local BACK-078 follow-up also omits stamps for Board and Rotation category
creation, Board category ordering and Board item ordering. A disposable
connected fixture reproduced the prior failure at capacity, then verified the
four commits, unchanged pre-existing attribution, ordering authorization and
actor-bound original lookup. All 2,542 tests in the pinned offline foundation
gate passed, including transaction integrity, Restore, History and schedule
creator recovery. Installed deployment and cleanup of older stamps remain
separate in the parent backlog.

BACK-078 expands the local exact-key cleanup to archived category creation,
Board ordering and unreferenced placement stamps. The sealed December 1
snapshot reproduces 1,130 additional candidates after the first cleanup.
The 84 focused checks and all 2,544 offline foundation tests passed. The
expanded rule is awaiting installation and a fresh stopped-host review.

## Flagship Board setup and Library diagnostics — 2026-11-30

Installed the Board setup tile alignment and Library availability diagnostic
updates. All 503 installed runtime hashes matched the local candidate. The local
checks passed 1,856 frontend tests and 16 Library service tests. Core restarted,
VestaHome Assistant debug logging was confirmed enabled, and the Saved Library
opened with 238 boards listed under All categories. The setup tile layout was
covered offline. The 73-board move interruption still needs a classified cause
from a future occurrence.

## Flagship progressive Saved rows and Core timing — 2026-11-30

Deployed seven runtime files with a verified code backup. All 503 installed
hashes matched. Core restarted, the Saved Library loaded in the Codex browser,
and VestaHome Assistant debug logging was confirmed enabled. Local gates
passed 1,856 frontend and 2,535 foundation tests. The offline regressions
cover Board and Rotation rows appearing between receipts, category counts
after navigation, and an automatic 70-receipt timing summary. Installed
acceptance of the summary and row behavior awaits a live 70-item move.

## Flagship peer-read recovery and bulk timing — 2026-11-30

Deployed both frontend updates with verified Samba backups and matched all
503 installed runtime hashes. The pinned suite passed 1,851 tests. Core
restarted on the final candidate, Saved loaded in the Codex browser, and
VestaHome Assistant debug logging was re-enabled and confirmed. Offline
checks cover queued category navigation, repeated stale pages with the same
authority, and the timing summary. The next user-driven bulk drop remains
the installed acceptance for count-paint timing and the peer-overlap case.

## Flagship dashboard handoff and Library navigation — 2026-11-30

Deployed seven frontend modules over Samba with a verified code-only backup.
All 503 runtime files matched the source hashes. The pinned frontend suite
passed 1,845 tests with zero skips or failures. Core restarted and the Codex
browser verified populated Library categories, removal of the draft reminder,
and Choose dashboard opening Dashboards in a separate tab while VestaHome
remained open. VestaHome Assistant debug logging was re-enabled and confirmed.
The deployment also includes the pending Saved-move keyboard navigation and
stale read recovery changes. Installed overlap acceptance remains open.


## Flagship rotation drag and Saved move feedback — 2026-11-30

Deployed three frontend modules over Samba after a verified code-only backup
and matched all 503 runtime hashes. The pinned frontend suite passed 1,841
checks. The candidate makes eligible Rotation Browse name buttons draggable,
shows a name preview for empty rotations, hides Add category from the Boards
expander on Rotations, and keeps normal in-flight Saved moves from showing
original-outcome controls over Deleted. Uncertain receipts still halt the
remaining moves and expose recovery. Core restarted and the Codex browser
confirmed debug logging enabled and Library categories loaded. Native drag
acceptance remains open.

## Flagship Library row editing and move concurrency — 2026-11-30

Local changes give the rotation editor one track height and use the same
full-row metadata form for Saved Boards and Rotations. Deleted can accept a
recovery action while a Saved move finishes, including a purge confirmation
that closes before the queued write starts. The pinned gates passed 1,840
frontend and 2,534 foundation tests. Six frontend modules were backed up and
deployed over Samba, and all 503 runtime hashes matched. Core restarted and
the raw log showed fresh VestaHome DEBUG and Library read timing records after
debug logging was enabled. The Codex browser measured a 154 px rotation track
both empty and with its first board. Saved Board Cancel and Rotation Escape
restored their display rows. A disposable Board restored and saved an inline
rename. A second disposable Board showed the exact purge target and survived
Cancel. Browser drags left the destination count at zero, so installed action
overlap remains open. The `Codex QA 1130 95485` fixtures remain staged in Saved
and Deleted for the next overlap check.

The subsequent offline overlap probe used the exact 503-file candidate,
production gesture and receipt owners, and disposable SQLite. It passed
22 overlap, changed-target and lost-reply scenarios with no HA connection.
The Flagship BACK-130/150/158 entry records timings and the remaining
installed acceptance boundary.

## Rotation editor Clear deployment — 2026-11-30

The Flagship update was deployed over Samba and all 503 runtime files matched
the candidate manifest. Core restarted with VestaHome debug logging enabled.
After the startup recovery check, the installed Library opened in the Codex
browser. Clear shared Preview's caption row, appeared to its left after adding
a board or changing the frequency in an unsaved draft, and disappeared after
reset. Preview remained centered and the caption row retained its height.
The pinned frontend gate passed all 1,824 tests.

## Rotation delivery idle feed — 2026-11-30

The Flagship idle-feed update was deployed with all 503 runtime files
verified against the candidate manifest. The Library loaded its catalog after
Core restarted, and integration debug logging was re-enabled and confirmed.
The pinned isolated gate passed 22 cases, including cursor recovery. WPF's
installed timing log confirmed the idle-feed marker and cadence. Bulk move
timing remains tracked in the owning VestaHome backlog.

## Library and Home Assistant Settings parity — 2026-11-29

Saved Board and Rotation editors replace the display row and use the WPF
260-pixel category scrolling cap with a fixed Add footer. Activities aligns
the checkbox, name and description. Home Assistant Settings has a Calendars
tab with read-only schedule guidance and a link to the native Calendar page.
The first Samba deployment verified all 503 package files and restarted Core.
Installed Codex browser checks measured both editor layouts and category lists,
confirmed the Activities alignment, and opened the native Calendar route.
VestaHome debug logging was enabled after the restart. The checks made no
Library edits or Activity preference changes.

The dashboard resource follow-up uses the documented stable
`/vestahome-static/index.js` URL and imports the active versioned module.
The two-file follow-up was installed over Samba, all 503 runtime files matched,
and Core was restarted. The public loader returned HTTP 200 with `no-store`
and imported frontend revision `87f964cf31e36b9a097edb97`. The installed
workspace and guide loaded, and debug logging was verified enabled. The
guide reported that the existing dashboard resource needed a one-time update.
The owner authorized updating the existing JavaScript module entry in place.
HA listed the stable resource and the existing Vestaboard card rendered on Home.
The final frontend gate passed 1,824 tests with zero failures or skips.
Two disposable crash cases timed out in the initial foundation run and both
passed on focused rerun. Native HTTP test cases still require the Linux gate.

## Presentation reuse deployment — 2026-11-28

The complete offline frontend and foundation gates passed 1,820 and 2,530
tests respectively. The installed 503-file bundle matched the qualified
source manifest. After a Core restart, frontend revision
`d0f067283aa504fdfcc80ac5` loaded and the Library recovered without manual
intervention. Saved Boards and Rotations loaded, the rotations content pane
rendered at 702 CSS pixels in the observed desktop viewport, Advanced
showed the pinned actions, and the Library reopened after close.

Core logged the existing setup warning and a 14.15-second platform import.
The Library loaded in the same restart. This smoke check used read-only UI
interactions. The parent review records performance evidence and the remaining
native acceptance boundaries.

## Local Saved drag parity — 2026-11-27

Saved Boards/Rotations now have single/multi-drag, shared category ordering and
fixed add-category targets beneath the scrolling rails. Complete frontend gate:
1,791 passed, zero failures/skips; complete pinned offline foundation: 2,529 passed.
Parent WPF presentation packet: 290 passed with zero-warning Release build.
Parent TODO BACK-130/150 and SAVED_CATEGORY_DRAG_2026-11-27 own
the current evidence and installed acceptance boundaries. Existing calendar and
concurrent release-document changes are preserved. No commits, pushes, remote CI,
package release; no WPF/Firefox control or AI changes. Owner subsequently
authorized HA deployment/restart. All 502 runtime hashes match; frontend identity
0f765ebfe7aefb9751cf38e1 is loaded, Saved Boards/Rotations and History reads work.
Parent HA_DEPLOYMENT_LOG_REVIEW_2026-11-27.md records exact evidence and limits;
live drag mutations and native WPF input are not claimed qualified.

## Local calendar navigation — 2026-11-27

The owner prohibits commits, pushes and remote CI until told otherwise. This
supersedes the earlier delivery authorization below. The current local increment
adds `view calendars` to the Schedule/History header and shares plain native-link
construction with Advanced references and About. It preserves managed panel and
receipt-recovery ownership; no backend, package, deployment or restart change.
The parent VestaHome TODO BACK-121/130 and BACK-111/146 remain the status owners;
its CALENDAR_NAVIGATION_CLEANUP_2026-11-27 report owns local evidence and installed
acceptance limits. This file does not create another cleanup queue.

## Single Note development

The separate Note branch follows the matching VestaHome branch's
`spec/vestaboard-note.md` and `spec/scheduling.md` under RMAP-007, SPEC-007,
and BACK-121. The 3 by 15 logical message and simulated Classic Local API
read/send path are implemented. The independent admin Playground Assistant
Note now has a separate editor and stored current frame, with offline
publication, conflicting revision and reload coverage. Paired read, publish,
and original-only recovery after a lost reply pass the disposable
Windows/Python gateway scenario. Note visibility and favorite changes
persist independently, and the paired scenario verifies WPF receives
hidden state and can still recover an original receipt. Typed Assistant Note
schedules and durable hidden-target pause and resume pass offline. The paired
test reopens the Assistant schedule owner, verifies that showing the Note
preserves its pause, and confirms that missed occurrences do not replay
after reopening. Settings retains access to the hidden Note. The schedule
picker keeps the captured target visible and tests exclude hidden or
cross-product candidates. Installed editor and paired UI acceptance remain open.
The Note fault fixture verifies a failed save and a lost result after commit,
restart one second before, exactly at, and one second after the due time,
and both commit orders of Hide racing dispatch. Repeated ticks leave a newer
frame intact.
The offline editor fixture verifies bounded arrow navigation, atomic paste
with Heart, and focus returning to the editor or Settings launcher. Desktop
layout and resizing still need installed acceptance.
The simulated Note Local API adapter checks cover bare and wrapped readback,
one exact Classic publish, geometry and encoding rejection, HTTP and
transport failures, and uncertain acknowledgments without replay. Installed
physical Note setup, publish, and readback remain open.
The shared read-only setup verifier accepts a declared Note or Flagship and
checks the matching frame geometry with one authenticated read. Existing
native Settings edits retain the saved product, omit the special-bit selector
for a Note, and verify changed addresses and credentials using that product.
Add Board and native configuration-file import now register a read-only
physical Note in Settings. The connection test and cached Current use the
same HA coordinator. Physical Note workspace editing, physical publication,
and paired transfer remain open.
Virtual Note Current checks the bound Schedule ledger without
expanding its entries or original outcomes.
The matching .NET Note adapter now follows the same publish acknowledgment
rules. Offline tests exercise the 16 KiB boundary and a separate read after
uncertain delivery without reposting.
The offline paired receipt test fills the 256-entry window, verifies that an
expired original returns no receipt, and confirms the latest frame is unchanged.
Offline Note clock cases cover spring-gap skip, weekly wall-clock continuity,
fall-fold single delivery, and direct catch-up to the next future occurrence.
Skipped recurring Note occurrences now retain separately identified Missed
snapshots linked to their series, with a spring clock-gap explanation. The
latest 100 missed rows have a separate capacity from live schedules, and
reopening never resends a missed row.
Note and Flagship share the one-minute dispatch grace and collision priority.
A one-time occurrence takes priority, then stable schedule ID breaks ties.
For the same target and due instant, other occurrences are retained as Missed
with a conflict explanation. Offline coverage includes one-time Rotation
publication taking priority over a recurring Board. Rotation recovery also
requires fresh review when the observed board or original outcome changes.
Installed scheduling and recovery acceptance remains open.
Note and Flagship now share portable JSON admission while keeping their exact
dimensions and glyph rules. Offline checks cover malformed and other-product
frames plus missing, unknown and Note product values in Flagship setup imports.
The latest disposable Windows/Python run passed independent reopen, paired
publication and original-only recovery, and hidden-schedule pause and Resume.
The paired test retires the Windows lease after publish and lookup replies,
reopens copies of both Note stores, and verifies original recovery without
another send. The restored frame, visibility, paused schedules and missed
records remain intact. The dedicated offline `backup-note` and `restore-note`
commands cover this Store alongside the content-only bundle. Staging pauses
active schedules, preserves receipts, and refuses an existing destination.
The Note tools verify staged data before publishing the final path. Abrupt
exit tests cover both backup and restore, with the original file intact and
a successful retry. The HA host filesystem path remains to be verified.
Both recovery tools passed the paired offline rehearsal. The original
pairing recovered the receipt without replay, another pairing left the
checkpoint intact, and explicit Resume applied the next future frame once.
Installed backup and recovery remain open.
Selecting a Note schedule now reads only its captured preview at the reviewed
revision. The list remains metadata-only. Stale actions refresh the list for
review without replaying the requested change.
Paired Note recovery validates stored receipt identities, commit revisions and
the current-frame fingerprint before returning an outcome. Invalid records
stay in storage for investigation.
The browser Note editor clears its draft, published frame and schedule preview
when the connection, signed-in user or administrator access changes. Offline
tests cover old replies and scheduled follow-up requests across that change.
Note Library saves and lifecycle changes use the displayed generation. Newly
persisted browser receipts carry exact verification evidence across reloads.
If the original receipt is unavailable, an explicit current-generation review
can clear the checkpoint without replay. An intervening write requires another
review. Paired Note pages now admit atomic Delete, Restore, and permanent
purge selections through the shared Library commands. Confirmed purge requires
a Note-only Deleted selection and its receipt binds the captured generation
and exact affected count. A verified mutation patches a complete paired Note
first page when fresh metadata proves the next generation and unchanged
policy, preserving untouched DOM rows. A save reads only the newest metadata
row and a removal reads category counts without an item page. Paginated or
unverified views reload normally. The Windows gateway rehearsal covers a dropped
purge reply and a restarted Assistant owner with zero resends.
Saved Note rows use the shared rename and move commands for inline rename
and single-row category drops. They carry the reviewed product, revision,
collection, generation, and policy. The original-outcome path stays shared
with the other Note Library commands.
For typed paired Note publication, authority loss immediately before
commit rolls back the frame, receipt and History together.
Physical Note qualification waits for hardware. Note Array and Cloud API
remain deferred.

## Current delivery reconciliation — 2026-11-26

The owner has explicitly resumed commit/push, main-branch integration, remote CI,
and a final coherent Samba deployment/readiness check. This supersedes the Git/CI
holds recorded in the dated evidence below; package publication, physical test
publication, WPF/Firefox control, AI changes and DPAPI/WACK remain outside scope.
The parent VestaHome TODO Production review roadmap remains the single active
backlog owner. Earlier dated entries are evidence of their exact candidates, not
current delivery restrictions or competing next-work lists.

All three repositories have only main and no stashes/open PRs. WPF's integrated
source is committed at 956904e; Shared has no producer change and needs no release.
Assistant 8591f84 passes complete Validation 45861874193 and verified bundle
45863500755, including 364 native HA and 11 real HTTP cases, exhaustive OS shards,
frontend, scale and all 14 browser partitions. Native execution resolved real
unload-result, retired-runtime and passive-observer defects; status observation
no longer acquires content-view/History/polling admission. Native calendar cases
now compose registered services, actual isolated SQL and real entity permissions.
Trusted seed/target-discovery boundaries remain explicit, not mutation admission.

That candidate was deployed with a code backup and all 500 runtime hashes
verified. HA-started and Library/Saved/204 Rotations readiness were observed in
the Codex browser after restart. Startup import delay remains a measured finding,
not a claimed performance fix. The final contract promotion authenticates the
committed WPF source through the existing import owners; two missing rotation
labels are now allowlisted and a strict region/allowlist regression prevents
recurrence. Final current-main validation/deployment follows this promotion;
the parent main-delivery report owns the exact evidence and acceptance limits.

## Previous candidate evidence

2026-11-26 actual connected calendar SQL: three new offline cases retain real
roles/settings/schedule-change/store/read owners. Public/private target filtering
does not write; retired bindings reject late results; corrupt schedules remain
refused/unmodified without disabling unrelated Library admission. Complete
corrected pinned foundation: 2527 passed, zero failures/skips. Module fixture reuse
avoids duplicate test discovery. Registered native cases remain source-only;
combined service/actual-SQL, native permissions/HTTP/lifecycle execution is open.
Retained-receipt profiling preserves the two-reference bound and does not reproduce
the installed slow base span. All 500 runtime files match; no deployment/restart.
Parent TODO 18/16/62/27 and CALENDAR_SQL_PROVENANCE_STARTUP report own evidence.
No runtime, Git/remote CI/package or AI changes.

2026-11-26 calendar service qualification: four authored cases in
tests/ha/test_native_calendar_service.py invoke real registered calendar service,
entity, authority and retained projection owners with synthetic snapshot/target
data. Target/privacy/rename/range/DST/read-only assertions are source checked,
NOT Linux-executed. Twenty-one existing offline calendar/read/SQL tests pass.
All 500 installed runtime files still match; no deployment or restart needed.
Parent TODO 18/16/27 and HA_CALENDAR_DOC_CONTRACTS_2026-11-26.md own evidence and
remaining actual connected-snapshot SQL/native permissions/lifecycle acceptance.
No runtime/AI/Git/CI/package changes in this source-only test continuation.

2026-11-26 native import accounting: current and pinned-baseline HA source showed
our timing split omitted native WAIT_IMPORT_PLATFORMS context. Restored around
uncached public-loader await; no new loader/cache/task or timeout. Two old-path
regressions reproduced; eleven platform / 2524 full offline tests pass, no skips.
One runtime file deployed with verified backup, 500 hashes, restart and connected
Library readiness. Native phase-accounting acceptance remains open; no startup
speedup/root-cause claim. Parent TODO 62/27 and HA_NATIVE_IMPORT_ACCOUNTING report
own current evidence. Git/CI/package holds and all data/security limits remain.

2026-11-26 startup attribution continuation: 400/2500-board disposable validation
medians 49.15/242.21ms do not reproduce installed library_start 14128.6ms. Final
setup log now retains bounded slowest-worker queue/executor/work/return and
inclusive section clocks; no validation/authority/recovery behavior changes.
Thirteen focused / 2522 complete offline tests pass, zero failures/skips. Two
diagnostic modules deployed with verified backup and all 500 runtime hashes;
restart and connected Library readiness observed. Root cause/speedup unproven.
Parent TODO 62/27 and HA_STARTUP_ATTRIBUTION_2026-11-26.md own evidence/status.
Native Linux qualification, Git/CI and package publication remain held.

2026-11-26 authorized Stop deployment: native_actions.py was the sole changed
installed runtime file. Backed up and replaced; all 500 runtime hashes verified.
HA restarted through Codex in-app UI; connected Library, Saved Boards and all
204 Saved Rotations load. Snapshot cca540e04a4a160f1babdca21229cd63a25bc0a4;
frontend unchanged at 49e33eca8154a568de844eae. Startup still took 20205.0ms,
including library_start 14128.6ms; no speedup/root-cause claim. Four additional
physical/Playground registry disable/rename/unload-refusal cases are authored and
pinned source-checked, NOT Linux-executed. Parent TODO 17/18/27/62 and
docs/validation/HA_STOP_DEPLOYMENT_REGISTRY_2026-11-26.md own status/evidence.
Earlier NOT-deployed notes below are historical source checkpoints. No Git action.

2026-11-26 Stop outcome/lifetime follow-up (NOT deployed): disposable SQL faults
reproduce late postclaim errors escaping as refusal and early target-gate release
on cancellation. The repair retains possible writes as uncertain, keeps original
evidence and drains owned work before cancellation releases the target. Preclaim
refusal, existing worker budgets and no replay/ACK/compensation stay intact. Four
new native cases are authored (eleven in test_native_stop.py total), not native
execution passes. Parent TODO 17/27 and docs/validation/HA_STOP_OUTCOMES_2026-11-26.md
own evidence/remaining native acceptance. No restart, deployment or Git action.

2026-11-26 native Stop follow-up (NOT deployed): six offline terminal-state
subcases reproduced incorrect stopped results. The source now returns idle for
an already-terminal Assistant original after unchanged authority/ownership checks,
without a write or new interruption. Unknown/foreign/uncertain protections remain.
Seven additional native service/real-authority/SQL fixture cases are authored;
they are not Windows foundation or Linux execution passes. Parent TODO slice 17
and docs/validation/HA_NATIVE_STOP_2026-11-26.md own qualification and remaining
postclaim/registry/calendar gates. No restart, deployment or Git publication.

2026-11-26 native lifecycle fixture review (NOT native-executed): eleven additional
cases in tests/ha/test_native_features.py cover review refusal, same-service-task
cancellation cleanup, entry unload during source admission, trigger filter/detach
and calendar late-result/privacy boundaries. Runtime modules and installation are
unchanged. These are authored assertions, not Linux or installed passes. Parent
TODO slices 17–18 own remaining gaps; parent docs/validation/
HA_NATIVE_LIFECYCLE_REVIEW_2026-11-26.md maps evidence and limitations. Exact-candidate
Linux/native execution, native stop/uncertain/foreign outcomes, registry lifecycle
and registered calendar API/privacy/DST acceptance remain open. No Git, remote CI,
deployment/restart, WPF/Firefox control or stored-key access in this review.

2026-11-26 deployment/continuation: snapshot 20c99f826f3e5c43bdb76bd45df2dbbe976bef3e,
frontend 49e33eca8154a568de844eae, 500 verified runtime files are installed and
restarted. Connected Boards/Saved Boards/204 Saved Rotations load. The previous
16-second import wait did not recur; three Library validation warnings remain.
Fast DEBUG import values are unavailable, so no root-cause/speedup claim. Parent
TODO owns active work; parent docs/validation/DEPLOYMENT_SHARED_SETTINGS_2026-11-26.md
records delivery, limits and the separate local Shared profile/WPF Settings pass.
Earlier NOT-deployed wording below describes the preceding source checkpoint.
No WPF/Firefox control, AI changes, Git/package publication, stored-key access,
production SQL changes or content publication occurred.

2026-11-26 local slices 62/3/13: HA gains bounded before-body/window/tail import
diagnostics; no competing loader or queue-time claim. All 30 bundled captions and
seven category captions use identity-keyed imported AppText, preserving user/
renamed names and frozen artwork/wire identities. The new frontend module is in
the explicit product preview allowlist; graph completeness remains required.
WPF delegates typed-bit interpretation to the existing presentation input owner;
draft/history/authority/receipts remain with their original owners. Parent TODO
and docs/validation/THREE_AUTONOMOUS_SLICES_2026-11-26.md own current status and
qualification. These changes are NOT deployed. No WPF/Firefox control, AI changes,
Git/package publication, key access, production SQL or physical writes.

2026-11-25 authorized catalog/startup delivery: all 499 runtime files match
snapshot 472e0cb531d0b1e420bb32c97fcaa5c9f8a8d607 after a verified 13-file backup/copy.
Restart and connected Boards/Saved Boards/204 Saved Rotations readiness observed
in Codex browser; loaded frontend is 8024808c5946270603c875df. Post-delete repair,
Color Field text import and module probes are now installed. No live deletion or
publication was performed this pass. WPF launched without control and remains
running (first render 738.1ms; Library ready 3449ms). HA import waits still take
16.3–16.7s with no >=1s module-body warning in the observed group; native loader
queue/locks/pre-execution costs remain unresolved. Parent TODO owns active status;
parent docs/validation/CATALOG_STARTUP_DEPLOYMENT_2026-11-25.md records exact
evidence and native/Linux/release limits. The earlier NOT-deployed checkpoints
below are historical and superseded by this delivery. Git/CI remain held.

2026-11-25 catalog follow-up (NOT deployed): parent BACK-132/slice 3 owns remaining
presentation-key work. Actual wire tests cover all 30 default payloads and 48
variants, 29 replacement/hidden/restore lifecycles and the intentionally protected
Color Field refusal. The visible Color Field label now references generated
shared AppText; only the reviewed Playground text hash/allowlist changed, not
protocol/artwork pins or logical names/IDs. Prior deletion/startup fixes remain
local and await native acceptance; no repeat live mutations or deployment.
Parent docs/validation/CATALOG_PARITY_HARDENING_2026-11-25.md records integrated
gates and exact limits. Final backend 2510 and frontend 1767 pass, no failures/skips;
parent Core graphics 21 and picker contract pass with zero-warning/error builds.
Current and preceding scoped source hashes are verified; native/installed limits
remain open. No Git publication, WPF/Firefox control, AI-tab changes,
key access or production-SQL changes.

2026-11-25 next local investigation (NOT deployed): Saved rotation delete's
post-commit access error is reproduced and fixed under parent slice 12/BACK-111/146.
Verified own deletion detaches only the editor's exact saved identity/revision;
draft content and fresh source checks remain. Single/bulk/Browse and original-only
recovery share the helper; lost replies retain the binding until verified lookup,
never replay. Full frontend 1767 and backend 2509 pass, zero failures/skips;
exhaustive disjoint backend coverage and 14 scoped source/test hashes recorded.
Slice 62 adds fixed-label
own-module import spans and current-thread CPU to separate module work from HA's
loader wait; import order/cache/lifecycle remain HA-owned. This is attribution
preparation, not a demonstrated startup speedup. Current installed candidate remains
97798aadee507dc2535e8f489f26d15404c08904. Parent TODO owns remaining acceptance;
docs/validation/POST_DELETE_STARTUP_INVESTIGATION_2026-11-25.md records local
gates and limits. No restart/deployment, Git publication, WPF/Firefox control,
AI changes, keys, production SQL or live mutations in this pass.

2026-11-25 selected startup/native follow-up: parent roadmap 62/24/25/32 owns
the remaining work. Initial native metadata is HA-started/unload-owned, with a
single complete-pair fresh-scope retry only for retired ownership. Full pinned
foundation passed 2507 (1411 + 1096), no failures/skips; unchanged frontend retains
exact-byte 1763-test evidence. The coherent 499-file candidate was backed up,
hash verified, deployed and restarted. Connected WPF passive samples all reach
Library ready, with one catalog observation each. Native virtual refresh, saved
publish, rotation minimum refusal, two-blank start/stop, actual script trace and
filtered Activity are observed. Ten generic Device trigger choices and separate
native calendars are registered. Recording-off retained v1 publication events;
original preferences/drafts restored. Test rotation is stopped and recoverably
Deleted, not purged. Its post-delete access error is a result-presentation follow-up
under BACK-111/146; no replay or permission bypass. Native selector UUID captions
and newer By target discovery remain BACK-139 presentation follow-ups.
Installed publication exposed off-loop status notifications: synchronous native
listeners now declare HA callback ownership. Full 2507-test callback follow-up
passed; one file redeployed with all 499 hashes checked, backed up and restarted.
Fresh 22:24:54 virtual publication updates native Activity/sensors without callback,
thread or admission error. Final restart still shows 13.3/17.4-second platform
imports; no stable import speedup is claimed. Final callback qualification/delivery
and exact remaining native Linux/negative/calendar limits are recorded in parent
docs/validation/STARTUP_NATIVE_FOUR_SLICES_2026-11-25.md. No Git/CI publication,
physical board publication, WPF/Firefox control, AI change or key/data inspection.
Older Unconfirmed/deployment narratives below are historical, not current status.

2026-11-25 Core-log follow-up: HA was running at its direct LAN origin; the Codex
homeassistant.local origin failed frontend module loading. Core logs then exposed
invalid_library_store on the first native status poll. The scalar rotation reader
incorrectly rejected valid retained terminal target links. It now reports those
as idle; unknown values still close admission, and original evidence is unchanged.
The failing-before disposable regression, all six terminal states, original and
corruption checks pass: 76 focused and full 2,503 backend tests, zero failures/skips.
One runtime file deployed with backup and all 499 hashes verified, followed by
native System restart. Library Boards/Saved Boards/Saved Rotations load; native
Playground status became Idle at 21:34:22, with fresh reads still admitted after
the refresh interval and no new admission-closed error. Initial unavailable status
recovered; ten-second platform setup timing remains parent roadmap 62. Frontend
bytes/revision unchanged; no frontend rerun is claimed. Parent TODO owns remaining
native/WPF qualification; evidence:
docs/validation/HA_CORE_READINESS_RECOVERY_2026-11-25.md. No stored keys, production
SQL/data repair, permission changes, physical publication, WPF/Firefox control,
AI changes, commits or pushes. The earlier failed-restart interpretation below
is superseded by this Core/direct-origin evidence.

2026-11-25 navigation/Library/readiness follow-up: board
list key interpretation is owned by LibraryListKeyboard; action-button name jumps
and Saved/Deleted rotation name jumps use the current loaded metadata/guards.
A reproduced native projection-refusal failure is isolated from storage admission;
genuine storage failures still close admission, with closed values-free diagnostics.
Read-only Codex IAB reproduces installed Library refusal in HA too. Missing computer
approval and this local defect as the installed cause are NOT established.
No production repair, configuration/permission change or mutation replay occurred.
Final pinned gates: 2,501 backend + 1,763 frontend, no failures/skips; parent WPF
193 continuity/architecture tests and zero-warning/error Release build pass.
Migrated native fixtures compile but are not native acceptance. Parent TODO owns
remaining readiness/delivery status; parent evidence:
docs/validation/NAVIGATION_LIBRARY_READINESS_2026-11-25.md. Subsequently authorized
HA deployment copied the coherent 499-file code candidate (16 changed), verified
every installed hash and retained a verified code backup. Frontend revision:
3fe2f3f4b08b85b731a4655d. Native System restart was submitted via Codex IAB;
main HA web service remained unavailable after approximately seven minutes;
native observer reports healthy. Core startup logs are needed before selecting
recovery. Restart completion/new module loading/Library readiness are unverified.
No commit/push,
WPF/Firefox control, AI changes or Shared package changes.

2026-11-25 local startup/contention/cleanup follow-up (NOT deployed): History
metadata lists return the rows already freshly verified in the same read
transaction, eliminating the duplicate metadata/receipt/digest pass. A later
request always revalidates; altered data still refuses without repair. Disposable
30-row paired median 1.444→1.036ms does not establish installed queue latency.
Full pinned foundation passed 2,499 tests, zero failures/skips; parent WPF combined
startup/continuity/merge/recovery packet passed 438 with a zero-warning/error
Release analyzer build. Frontend runtime unchanged; preceding 1,760-test evidence
was not rerun. Parent TODO owns remaining status and connection/native boundaries;
parent docs/validation/STARTUP_CONTENTION_CLEANUP_2026-11-25.md owns evidence.
No HA deployment/restart, commit, push, package release, WPF control or AI changes.

2026-11-25 local startup/status/Advanced follow-up (NOT deployed): 2,497 backend
and 1,760 frontend tests pass without failures/skips; parent WPF focused packet
288 passes, Release analyzer build zero warnings/errors. Receipt reference work
512 queries becomes 8; 40 overlapping status readers share one schedule read.
No meaningful total-startup latency improvement is established. Advanced matches
the owner-approved 131,072 UTF-16-unit admission, preserves rejected source and
uses authenticated common error text. Parent TODO alone owns remaining status;
evidence: docs/validation/STARTUP_STATUS_ADVANCED_2026-11-25.md in VestaHome.
Installed predecessor remains f3feef7ebd49d5e26472920a. No deployment, restart,
commit, push or package release occurred in this follow-up.

2026-11-25 current installed code: owner-directed working-tree Samba deployment
completed, 49 changes/additions and all 497 runtime hashes verified; code backup
retained. Native UI restart/reconnect, current f3feef7ebd49d5e26472920a panel URL,
workspace and Saved actions observed in Codex IAB. Fresh offline foundation 2,484
and frontend 1,758 tests pass without failures/skips. No Git/package publication,
WPF/Firefox control, AI change, data edit or physical test publication. Remaining
native Linux/installed feature matrices remain open. Fresh Library startup work
6029.9ms is a measured opportunity, not a setup failure or claimed fix. Evidence:
parent docs/validation/HA_CODE_DEPLOYMENT_2026-11-25.md. Parent TODO alone owns the
reconciled full remaining queue, including the new bounded startup slice 62.

Current remaining work is owned only by the parent VestaHome TODO.md's
Production review roadmap (2026-11-25), including native HA qualification,
status projection scaling and further bounded Library/style refactoring. The
selected calendar worker/native-read, common-text, room fallback and presentation
owner changes are locally implemented; additional Linux fixtures are authored,
not executed. Exact local evidence and limits are recorded in the parent
docs/validation/PRODUCTION_OWNER_FIXES_2026-11-25.md. Broader native acceptance
remains open. Review evidence and coverage limits are
in parent docs/validation/PRODUCTION_REVIEW_2026-11-25.md; the complete checklist
disposition is PRODUCTION_BACKLOG_AUDIT_2026-11-25.md. Older paragraphs below are
dated evidence, not competing priorities or proof of the current dirty candidate.
No deployment/restart, commit/push or package changes in this follow-up.

2026-11-25 seven selected non-AI parity findings are locally fixed: Advanced Text
options/defaults, action-button navigation, Enter Saved edits, Saved root display,
manual tab activation and three-action sizing; the owner reverted this pass's
Quiet Hours changes, retaining the pre-pass implementation.
the parent WPF fix also fences Advanced against changed drafts/sessions. Current
evidence and deployment/native limits are in the parent
docs/validation/PARITY_EIGHT_FIXES_2026-11-25.md. Parent TODO owns remaining work.
No deployment/restart, commit/push or WPF/Firefox control in this pass.

2026-11-25 BACK-118/120/130 Saved Boards/Rotations metadata editing is locally
implemented with trash/pencil/primary actions, primary double-click and
Escape/deselection cancellation. The existing guarded writers and original-only
recovery remain. Current evidence and installed/native limits are in the parent
docs/validation/SAVED_EDITING_PARITY_2026-11-25.md. No deployment, commit or push.

2026-11-25 BACK-139/142/143/121 native HA feature follow-up: saved-board publish,
rotation start/stop and refresh actions, optional outcomes/native trace context,
visual device triggers, content-free status and per-board read-only calendars
are implemented and offline qualified: final foundation 2,479, frontend 1,735
and focused adapter/lifecycle 36 cases pass, with zero failures/skips. These
counts are the dated source packet, not a claim about later commits or CI.
Existing permits, target gates, precommit
authority, originals and uncertain delivery remain. The parent TODO/spec own
scope and native/deployed acceptance; the single remaining checklist is BACK-139.
The parent docs/requirements/native-home-assistant.md maps selected requirements
to implementation/acceptance; docs/NATIVE_HA_FEATURES.md is the user guide.
Linux native and installed qualification are not established by the offline gate.
No deployment/restart, commit/push, WPF/Firefox control or AI changes in this pass.

2026-11-25 BACK-150 / BACK-158 / ENG-009 local continuous-list/performance pass:
Saved/Deleted Boards append freshly verified 32-row metadata chunks; Shift/End
continues without replacing earlier rows. Saved/Deleted Rotations and Scheduled
already expose continuous metadata projections. History keeps its last-30 limit.
Row spacing/actions now match WPF. Empty History drops a redundant attribution
transaction; hidden rotation History metadata is scanned in bounded batches.
Frontend 1,735 and full foundation 2,471 tests pass without failures/skips;
the two-shard inventory is complete and source hashes unchanged. Local Codex
product preview verifies Saved 73 and Deleted 40 rows, plus range continuation.
Full evidence is recorded in
the parent docs/validation/CONTINUOUS_LIST_PERFORMANCE_2026-11-25.md.
Not deployed, committed or pushed. No WPF control or AI changes. Owner native
acceptance and next-build Saved name/category editing remain separate.

2026-11-25 BACK-118/119/121 delete-key parity: local Enter confirmation helper
installed for Saved/Deleted bulk, History and Schedule review dialogs; one-shot,
disabled/editor/IME/nested-dialog guards retained. HA History already had only
one confirmation; regressions now prove single/bulk confirmation invokes its
existing delete owner exactly once. Schedule key tests cover single/range,
action focus, permission/claimed/pending/editor guards. Full pinned frontend:
1,730 passed, zero failures/skips. Not committed, pushed or deployed; owner Git
hold remains. Next-build Saved name/category pencil and primary double-click
scope for both products/item kinds is recorded in the parent canonical TODO.

2026-11-25 dashboard header addition: show native location icon/name at the upper
right, on the board-name row, together with the footer-only centering and cache
versioning fixes. Reuse the shared board identity room renderer, including public
metadata/No room behavior; keep current dimensions, grid and fonts unchanged.

2026-11-25 owner clarification supersedes card-resizing work below: ONLY center
the message/actions vertically in the existing below-board space. Preserve the
current card dimensions, user grid/card instances and all font sizes. Remove
the previously deployed aspect-ratio preference and redistribute the existing
footer spacing symmetrically, retaining visible exceptional notices. Include
the current versioned-resource fix so the appearance survives browser reload.

2026-11-25 HA-003 / BACK-150 / BACK-157 reversion investigation: installed
4dcdfa8 hashes remain correct, but both current Home cards load old stylesheet
rules through the unversioned resource graph. Index query versioning and ordinary
reload do not retire relative module URLs. The guide now derives its resource
from the current content-version directory already served by frontend setup.
Fresh source tests cover independent relative style URLs and same-origin/path
admission. Preserve both user card instances and current grid configuration;
no layout reset/removal, WPF, Firefox, AI or stored-key access. Qualification,
verified follow-up deployment/restart, native resource update and repeated live
reload acceptance remain required before closing this observed cache defect.

2026-11-25 dashboard follow-up: owner resumed deployment with the paused startup
and empty-rotation candidate, then requested a 25% increase in BOTH card width
and height, vertically centered footer message/actions and NO font increase.
The card preserves its measured desktop aspect as the native dashboard grid
widens; the flex footer consumes the remaining below-board space without an
empty notice spacer. Status/compose remain 12.6/14.7 px and actions 36 px.
Full pinned frontend passes 1,724 tests, zero failures/skips. Native section/card
layout changes, exact-source CI/artifact, Samba deployment/restart and measured
installed acceptance remain required. No WPF, Firefox or AI changes.

2026-11-25 deployment qualification: owner authorized qualifying/deploying all
pending HA changes over Samba, native restart and Codex-browser acceptance.
The candidate contains only connected-row ownership admission and centered
retained-empty carousel text, plus their tests/owning documentation. Existing
local gates pass 2,445 backend and 1,724 frontend tests. Exact-source hosted
qualification, verified artifact/deployment and installed readback remain
required; the dated local-only records below describe pre-deployment evidence.
WPF, Firefox and both AI tabs remain untouched.

2026-11-25 HA-003 / BACK-130 addendum: retained empty-rotation captions now
span the carousel's entire grid rather than its narrow first arrow column.
Existing minimum carousel height and centered text keep "no boards included"
in the preview area; Saved/Deleted share the same rule. Full pinned frontend
gate passes 1,724 tests, zero failures/skips; source text and diff checks pass.
Local source only, not deployed. Permissions, selection, loading and recovery
are unchanged.

2026-11-25 BACK-150 / BACK-158 follow-up: connected-row startup admission
delegates lineage/owner/creator validation once to the existing fresh Ownership
constructor, retaining row identity/raw privacy, coherent snapshot, deadlines,
lineage consistency and all integrity/receipt checks. No authority or cross-row
cache. Two new corruption/freshness methods pass; full pinned offline foundation
passes 2,445 tests, zero failures/skips. Source is local only, NOT committed,
pushed or deployed. Installed 2c36562 remains unchanged. The profiling restart
returns successful authenticated WPF Library reads and HTTP 200 for the public
frontend module; Codex IAB still cannot fetch the dynamic app module, so fresh
native timing/UI acceptance is not claimed. Preserve browser/session data and
do not switch to Firefox. Parent STARTUP_CONTENTION_FOLLOWUP_2026-11-25.md owns
paired measurement details and native platform-import limits; parent TODO owns
the execution queue and owner acceptance.

2026-11-25 installed follow-up (HA-003 / BACK-130 / BACK-150): ee98fcd passes all
24 jobs (45651079403), verified bundle 45652089677; twelve runtime files deployed
with backup and all 486 installed hashes verified. Codex restart/readiness pass.
Live Saved/Deleted board Shift paging clears the old selection, Saved rotation
category/timing/occurrence clicks establish focus, and a 244-row range loads the
final nonempty previews. History and Scheduled Shift selection pass; table/list
frames are not extra Tab stops. Deleted has no live rotations, so its positive
cases remain fixture-qualified. No content/settings/delete action was performed.
Fresh native Library work is 4,812 ms versus 16,106 ms on the earlier restart;
base 2,811 ms and item rows 1,856 ms. These are uncontrolled host observations,
not a claimed matched speedup. Follow-up in progress: deferred preview expansion
could push the visible caret off screen, and the old 20-row backward overscan
left too few of the 24 retained payload slots for visible compact rows. Added
visible-window and focus-growth/manual-scroll regressions before final delivery.
All 1,724 pinned offline frontend tests pass with no failures/skips; backend
source is unchanged from the 2,443-test qualification. The follow-up still
requires exact-main CI/bundle and installed retest; no protection is bypassed.

2026-11-25 HA-003 / BACK-130 / BACK-150 follow-up: non-action rotation row
clicks and carousel occurrence clicks establish the roving row caret, preserving
Ctrl/Shift intent exactly once. Shift navigation continues through Saved/Deleted
board page boundaries through the existing verified read owner and clears the
previous page's selection/anchor. Rotation metadata ranges keep loading their
bounded preview window; loaded zero-occurrence retained definitions now say
"no boards included" instead of looking like an unfinished read. Removed extra
Activity table/scroll-frame Tab stops and browser-default list focus outlines,
retaining actual control/row focus. Playground/guide outlines are subtler on both
finishes; rendered boards remain unlined. Full pinned frontend passes 1,718
tests, zero failures/skips. Added actual Linux-browser forward/backward Shift
page-boundary acceptance; execution and combined delivery are pending. Main
6c8767f's Firefox Playground picker-open timeout is preserved as a separate
intermittent result, not claimed fixed by these selection changes. Parent
PERFORMANCE_HARDENING_2026-11-25.md records final source/delivery qualification.

2026-11-25 BACK-150 / ENG-005 / ENG-009 / BACK-158 / BACK-145 / BACK-159:
deployed the exact green-main 9e23bf7 bundle's six pending frontend modules over
Samba, backed up originals and verified all 486 runtime hashes. Codex in-app
restart, virtual readiness and Library/Advanced manual keyboard tab checks pass;
idle recovery region is outside the footer. Active uncertainty/zoom remain open.
Fresh setup totals 17,712 ms; Library 16,106 ms and loop lag 45 ms. A candidate
64-row-batch joined-category reuse reduces 2,500 decodes to 40; paired large starts
improve 5-8%, small timings vary. Corruption/deadline/fresh-admission regressions
pass. This backend candidate is NOT in the initial frontend deployment. Added
disposable worker path/original tests and four real-HA external HTTP/WS fault
cases. Qualification 45644840191 passes all 24 jobs at source e5edafd, including
319 native HA and 11 HTTP tests. No production worker or authority
cache is introduced. Parent evidence: VestaHome
docs/validation/PERFORMANCE_HARDENING_2026-11-25.md.
Full pinned offline foundation now passes 2,443 tests and frontend passes 1,714,
zero failures/skips. WPF's independent audited Release packet passes 413; the
uncontrolled normal startup is responsive, reaches Library ready in 4,115 ms and
retains four distinct catalog holds. Apparent legacy paths have current callers
or retained-original/backup duties; none was proven safe to remove speculatively.
Source e5edafd is preserved on main; current main gates and the verified bundle
remain required for delivery. Subsequent backend deployment and native startup
comparison are recorded in the parent report, separately from the initial
six-file frontend deployment. Do not infer installed state from Git publication.

Current execution order and owner-involvement tags are owned by the parent
VestaHome TODO.md, section "Prioritized product roadmap — reconciled 2026-11-25"
(BACK-130 / BACK-150 / HA-003 and the existing feature IDs). This file records
Assistant delivery evidence and detailed local work; it does not create another
priority queue. Later roadmap decisions supersede older dated future-tense
wording. Template/data-editor parity remains owner-deferred; dashboard duplicate
detection/hiding is removed, not deferred. Page changes clear selection.

2026-11-25 main reconciliation (ENG-009 / BACK-040 / BACK-150 / HA-003): main
359eff4 contains the accumulated source and both preserved native-lifecycle and
rotation-qualification histories. Their clean temporary worktrees/merged branches
were retired after verified preservation. Offline foundation 2,438 and frontend
1,714 pass with zero failures/skips. Hosted Validation 45618308005 passes all 24
jobs, including native HA/Linux and isolated browsers; one Firefox selection
partition needed an unchanged-source retry, not a demonstrated product fix.
Verified development bundle 45621001606 passes for that same main. The Library
tab/recovery-overlay updates still require installed deployment and acceptance;
Git publication and a development artifact do not update the running integration.
Installed revision remains dde10980923f453bdf642ae2. No Shared package version,
OnAir source, WPF control or AI-tab change is part of this step.

2026-11-25 consolidated delivery (BACK-150 / BACK-158 / HA-003): queued parity
features are now deployed: precise rotation chronology, 25 ms carousel repeat,
guarded Browse context menu and Consolas source mirror. Private-preview module
allowlist fixed; live static serving did not require an asset registry change.
Canonical Library UUID validation parses once per fresh call, preserving exact
canonical/nonempty checks without caching. Paired synthetic startup improves
about 3%. Full current foundation 2,438 and frontend 1,705 pass. Seven runtime
files deployed/backed up; all 486 hashes verified, frontend revision
dde10980923f453bdf642ae2. Codex restart/readback, held-arrow release/endpoint,
menu pointer/keyboard and source colors/caret/desktop wrapping pass. Original
scratch source, default viewport and blank virtual Office restored. WPF reconnects
without control. Native setup still varies (16.812 s), so no native speedup claim.
No commit/push or AI change. Canonical numbered inventory remains in VestaHome
TODO.md. Owner decision (2026-11-25): page changes clear selection and range
anchors in both HA and WPF; do not add cross-page retention. HA already follows
this behavior. Library parity item 5 now implements shared manual tab activation
for Library and Advanced modes: roving focus, wrapping arrows, Home/End and native
Enter/Space, with stable tab/panel labels. Full pinned offline frontend gate passes
1,710 tests with zero failures/skips, including five tab-navigation regressions;
source text and whitespace checks pass. Evidence: VestaHome
artifacts/ha-tab-navigation-gate.log. Deployment and native acceptance remain
open. Library parity item 3 now rehosts general status/errors, read Refresh/Retry,
original-receipt controls and active rotation uncertainty in one bounded content
overlay outside list scrolling, leaving the action footer stable. Existing live
nodes/handlers and authorization, revision and receipt owners are unchanged.
Full pinned offline frontend qualification passes 1,714 tests, zero failures or
skips, including four new relocation/focus/uncertainty regressions. Source text
and whitespace checks pass. Evidence: VestaHome artifacts/ha-recovery-surface-gate.log.
Deployment and installed clipping/zoom/focus acceptance remain open. Matched
WPF/zoom/recovery acceptance remains open. Parent:
docs/validation/HA_CONSOLIDATION_2026-11-24.md.

2026-11-24 BACK-150 / BACK-158: adaptive batch-local rotation-definition reuse
retains fresh strict envelopes, metadata, ownership/revision/index admission and
receipt recovery. Pool limits are 64 entries/256 KiB of serialized keys; eight
misses without reuse release it and restore the original decoder. Repeated
definitions improve codec 37-40% and complete synthetic startup 11-16%; unique
timings are mixed. Six new regressions plus existing strict/index/deadline cases
pass. Full isolated foundation passes 2,436 with the installed frontend snapshot;
parallel frontend work caused one asset-registration failure in the active tree
and is preserved/excluded from this deployment. Three qualified backend files
deployed with backup rotation-decode-20261124-233638; all 485 runtime hashes
verified. Restart, virtual Office/blank Current/draft and 250-rotation metadata/
occurrence readback pass. Native rotation validation 1.163 s (previous 4.348),
Library start 4.022 s (previous 8.856); differing host/cache conditions prevent
claiming the whole gain. WPF reconnects without control and retains four hold
proofs. No commit/push, AI change or physical publication. Parent report:
docs/validation/STARTUP_SETTLEMENT_CONTENTION_2026-11-24.md.

2026-11-24 Library parity side pass (BACK-150 / HA-003): canonical numbered
inventory is in VestaHome TODO.md, Numbered Library parity inventory. HA hold
cadence, guarded rotation Browse context menu and precise chronological date
ordering are implemented; full frontend passes 1,697 with no failures/skips.
WPF chronological lists and preferred Library dimensions pass a zero-warning/
error Release build and 263 audited metadata/continuity/geometry cases. These
HA changes are not deployed by this pass; deployment/live acceptance remain
separate from source checks.
Remaining page-selection, footer, keyboard, editor and matched-visual work stays
in that single inventory; AI/starter-template scope remains deferred.

2026-11-24 BACK-150 / BACK-158: item-tag startup validation now uses bounded
64-record index/catalog queries in the existing coherent read transaction.
At 2,500 tagged boards full startup SELECTs fall 7,698 to 279; elapsed results
vary with host load and small-scale speedup is not established. Unchanged native
board assignments skip combined-save inspection on registry signals; actual
assignment changes keep the original proof/recovery flow. New batch/deadline/
corruption and observer regressions pass; full offline foundation 2,430 passes.
Two backend files deployed with backup startup-settlement-20261124-2304; all
485 installed hashes match. Codex-browser restart/readiness, virtual Office/blank
Current/draft and Boards/Saved/Rotations readback pass. Fresh native setup remains
11.555 s (rotation validation 4.348 s), so no native cold-start speedup claimed.
No commit/push, physical publication, WPF/Firefox control or AI changes. Parent
report: docs/validation/STARTUP_SETTLEMENT_CONTENTION_2026-11-24.md.

2026-11-24 HA-003 / BACK-123 / BACK-142 / BACK-143 / BACK-147 / BACK-148 /
BACK-125 completion pass: full foundation 2,424 and frontend 1,693 pass; WPF
unshown room/import/recovery packet 29 passes. Native Linux 319 passes after a
test helper waits for the retained metadata observer before its next action.
Fresh virtual publish/native filtered rows/actual trace, virtual room clear and
Office restore, custom profile primary, fixed dark surfaces under host Light,
and original profile restoration verified. A central named/HSL/fallback color
consistency repair passes both engines' 12 theme cases each; all 24 final-source
CI jobs pass at c62d322. One module deployed with code backup; all 485 runtime
hashes match. Restart/readiness and final recording-off/on publication/script/
native trace acceptance pass. Office, original preferences/profile and blank
virtual content are restored. No fresh Activity/sensor/schema/script error;
startup timing warnings remain separate BACK-150 follow-up. Authorized branch:
codex/ha-lifecycle-qualification; main was not advanced and active work is preserved.
Parent report: docs/validation/HA_LIFECYCLE_QUALIFICATION_2026-11-24.md.

2026-11-24 retained paint (BACK-150 / HA-003): renderBoard avoids unchanged
preview-marker/accessible-label writes, while current cells/glyph map/source and
external changes remain observable. Production synthetic DOM probe: 200 unchanged
paints 400 to zero writes; caret-only 200 to zero; changed contents 400 to 199.
Full frontend 1,692 pass. Renderer deployed, all 485 runtime hashes verified;
backup retained-paint-20261124-211032. Restart/live acceptance passed: 132 editor
cells and one active caret retained during Right/Left navigation, original
position restored without a board edit/publication. Mutation counts are offline
probe evidence, not a browser/screen-reader latency measurement. Root
report: docs/validation/RETAINED_PAINT_2026-11-24.md.

2026-11-24 contrast/time follow-up (BACK-150 / HA-003): selected secondary actions
show contrast immediately across record kinds; Automatic Reads displays the
verified interval on a second line. Shared main/rotation hour menu is 96 px minimum
and does not wrap. Fresh Quiet Hours uses the themed popup; scoped native-input
hiding added. Full frontend 1,691 pass. Five runtime modules deployed, all 485
hashes verified, backup contrast-time-20261124-204453. Restart/live acceptance
passed: restore contrast before hover, two-line interval, themed Quiet Hours and
nonwrapping hour options. No deleted rotations exist to test that branch live;
shared/offline qualification retained without manufacturing production data.
No restore/delete/publish/schedule/settings save. Root report:
docs/validation/CONTRAST_TIME_PERFORMANCE_2026-11-24.md.

2026-11-24 room/footer follow-up (BACK-150 / BACK-157): existing common area
dropdown retained. Dashboard footer text/actions vertically centered; read text
12.6 px and compose 14.7 px (+5%), buttons remain 36 px. Full frontend 1,688 tests
pass. Stylesheet deployed; all 485 runtime hashes agree, backup
room-footer-20261124-194517. Fresh in-app card verified exact center/font sizes
without restart or content/settings changes. Root report:
docs/validation/ROOM_DROPDOWN_2026-11-24.md. No commit/push.

Owner follow-up: common dropdown everywhere. Missing/ambiguous imported rooms
resolve in the existing setup form; first-use Playground room choice is inline
in Settings' Boards content. No nested room dialog, automatic room-only prompt
or Use room confirmation. Explicit No room, current snapshot admission, native
Save/recovery and lost-reply no-replay retained. Full frontend 1,691 tests pass;
three runtime modules copied over Samba, all 485 hashes verified; backup
unified-rooms-20261124-201203. Live normal-editor acceptance is recorded in the
root report/evidence folder.

Final follow-through: explicit No room configuration export retains No Area,
not an unmapped imported location. Full frontend still passes 1,691 tests; all
485 hashes reverified, backup unified-rooms-final-20261124-202332. Final source
revision 4503c93afe60ca282d825c33. A second restart publishes that graph after
successful normal-editor acceptance on the preceding unified build. Final
reconnect and normal Settings readiness passed; grouped dropdown and Escape
were verified again, then both editors cancelled without saving. Final evidence:
VestaHome artifacts/room-dropdown-20261124/ha-final-room-dropdown.jpg.

2026-11-24 performance-seven (BACK-150 / BACK-158 / ENG-005 / BACK-157): bounded
rotation startup scans, platform attribution, quiet startup readiness and
Delete/dashboard/native-room-icon parity pass 2,424 backend and 1,688 frontend
tests. Thirteen reviewed runtime files deployed; all 485 installed hashes agree.
Backup performance-seven-20261124-192701. One HA restart completed; live native
Kitchen icon, dashboard guide/card, cancellable History Delete review and quiet
Settings loading verified. Frontend 365741bb606c368fc9561547. Library startup
6.34 s vs prior 18.48 s, but cold platform imports about 20 s remain; do not
claim an overall startup win. Early-start race/error branch remain offline-only.
Root report:
docs/validation/PERFORMANCE_SEVEN_2026-11-24.md. Existing receipt/authority recovery
and both AI tabs unchanged. No commit/push.

2026-11-24 combined deployment (HA-003 / BACK-150): side-chat completion received.
All current qualified Activity filtering, earlier tooltips/per-board drafts,
checkbox captions, themed Quiet Hours and editor focus fixes deployed together.
All 483 runtime hashes verified; backup quiet-checkbox-20261124-173519. One HA
restarts completed through Codex in-app browser; combined live acceptance passed.
Offline: 2,421 backend and final 1,681 frontend tests pass; WPF Release 19 audited tests
pass without app control. New policies alone default unchecked 23:00–06:00;
existing policies are retained. Evidence: VestaHome artifacts/quiet-checkbox-20261124/.
Final frontend 780dd0483d54aeac94639c72. Bit click/arrow focus, caption toggle/focus,
themed picker and Escape passed. Existing saved Quiet Hours remained unchanged.
Native new Activity rows survive device and integration filters; script subject,
real What happened and matching retained trace verified. Recording off still
publishes virtual Current and executes its script without custom rows. Scoped Save
retains other-board pending drafts; Close discards those drafts. Original preferences
and blank virtual content restored. No fresh Activity/sensor/schema errors. Fresh
setup timings: Library 8.81 s, base 4.17 s, item rows 1.32 s, tags 1.26 s; startup
validation remains a profiling target. Full report: VestaHome
 docs/validation/QUIET_CHECKBOX_2026-11-24.md.
No WPF/Firefox/AI control, stored keys, production SQL, commit or push.

2026-11-24 Activity filtering handoff (side chat):
Physical boards and Playgrounds now expose a content-free, nonpolling Activity
sensor. New custom events use its actual enabled registry identity for full-page
device/integration filtering while script subjects, actual contexts and native
cause/trace navigation remain intact. Success copy is Board published and
Script started after Publish: "<script name>". Older events are not backfilled;
HA owns native cause-row wrapping. Offline foundation passes 2,421 tests and
frontend passes 1,679, with no failures/skips; current source hashes, lint,
formatting and text checks pass. A native source/rename/target regression and
updated virtual room test require the supported Linux HA harness and were not
executed on Windows. Brad assigned deployment, restart if needed and virtual
Playground acceptance to the main chat using Codex in-app browser only. These
changes are not deployed by this side chat. Include the earlier pending Activities
tooltips and scope-draft fixes. No WPF/Firefox/AI control, production SQL,
stored credentials, commit or push. Evidence: side-chat activity-settings/filter-fix.

2026-11-24 History/finish parity (HA-003 / BACK-150): complete. Blank/letter faces
are black/white with the board finish; only editors and keyboard samples use a
subtle inset outline. Logical Blank, colors and Space/Delete behavior unchanged.
Frontend gate: 1,675 passed. Six mixed-History regressions passed, including
Admin deletion, bulk hide and lost replies. Three frontend modules deployed;
481 runtime hashes match, revision ec6db8e6ce9ad5b4d212fa14; HA restarted. Live
black preview/editor/guide and row/bulk History availability passed; deletion
review was cancelled, no production History or board settings changed. White
finish covered offline. Parent report: VestaHome
docs/validation/HISTORY_FINISH_2026-11-24.md; evidence:
artifacts/history-finish-20261124/. No WPF/Firefox/AI control or commit/push.

2026-11-24 Settings/category target parity (HA-003 / BACK-150): completed.
Scripts, Automation and Activities use Quiet Hours' 25 px inset and secondary
explanatory text, with introductory dividers. Application has local-preview
help and controls between dividers. Existing category targets use WPF's solid
2 px rounded accent outline; Rotations no longer marks every category dotted.
Source-category rejection and target-exit cleanup have regression coverage.
All 1,673 frontend tests pass, final syntax/whitespace checks pass. Seven runtime
modules deployed over Samba; all 480 installed runtime hashes verified. HA
restarted; in-app desktop checks confirm help text, matching insets/colors,
dividers and independently scrolling Activities table. Boards/Rotations browse
loaded; live category moves were not executed. Gesture regression tests use
isolated data and production handlers. No settings saved, publication, WPF /
Firefox control, AI changes, commit or push. Authorization and receipt recovery
are unchanged. Evidence: VestaHome artifacts/ha-settings-parity-20261124/;
frontend revision 1cfa980eaa1082290f97022e.

2026-11-24 Bounded base validation/platform attribution (BACK-150 / BACK-158):
Streamed 64-row item/category/tag admission reuses full decoders and preserves
all integrity, authority, deadline, index and receipt checks. Six alternating
cold pairs at 2,500 boards reduce SELECTs 16,408 -> 8,908, startup median
537.263 -> 509.578 ms. All 2,416 backend tests and required synthetic storage/
scale checks pass. Ten backend files deployed; all 480 runtime hashes match,
frontend unchanged. In-app restart: base 2.03 s vs prior 6.94 s; total 22.90 s
with rotation validation 13.13 s, so no whole-startup speedup claim. Native
entries/two physical entities, workspace, Library and Saved board preview passed.
Platform imports/forwarding/callback/entity-added spans stayed below the 1 s
warning threshold; previous 17.21 s delay did not recur. Awaited native setup/
cleanup preserved; no speculative concurrency or early-ready changes. Next:
rotation validation and recurrence attribution. No publication/data mutation,
stored keys, production SQL, WPF/AI/Firefox control, commit or push.
Parent report: docs/validation/BASE_PLATFORM_HISTORY_2026-11-24.md; evidence:
artifacts/base-platform-history-20261124/.

2026-11-24 Strict nested codec optimization (BACK-150 / BACK-158 / ENG-005):
Removed repeated nested JSON round trips while retaining duplicate/non-finite,
shape/dimension/logical-value and exact nested size checks; canonical output and
detached rows are preserved. Five cold samples at 2,500 boards/1,250 rotations
improve startup median 455.031 -> 353.662 ms (22.3%) and codec 248.033 -> 142.902 ms
(42.4%). All 2,409 backend tests and required synthetic storage/scale checks pass.
Six backend files deployed, all 478 runtime hashes matched, frontend unchanged.
In-app restart: Library work 13.19 s (base 6.94, rotations 2.40, inclusive tags
2.62, catalog 1.50 s), integration total 15.16 s vs prior 24.53 s; live restarts
are not controlled benchmarks. Separate entry platforms wait is 17.21 s and is
the next target alongside base validation integrity/items/receipt attribution.
Workspace/Saved rotations and visible previews recovered; no new VestaHome failure.
Authorization, receipt verification, recovery, validation deadlines and readiness
ordering unchanged. No publication/mutation, WPF/AI/Firefox operation, secrets,
production SQL, commit or push. See docs/STARTUP_CONTENTION_2026-11-24.md and parent
artifacts/startup-codec-20261124/.

2026-11-24 Library startup attribution (BACK-150 / BACK-158 / ENG-005):
Bounded startup jobs now separate FIFO/executor waits, actual work and loop
return, retaining the submitting stage and original entry retry classification.
All 2,402 final foundation tests pass across exhaustive disjoint Windows
partitions. Five backend files plus the two handed-back Activities modules
are deployed; all 478 runtime files match, frontend ee71d027141c6e06a46b3ed5.
One in-app restart measured 20.53 s Library initialization work, only 0.9/0.7 ms
queue/executor wait, 1.62 s gateway work and 24.53 s total integration setup.
Workspace recovered; no new VestaHome failure in filtered logs. This is diagnosis,
not a startup speedup. Disposable cold 2,500-board/1,250-rotation admission took
886 ms locally, dominated by semantic/rotation decoding; it does not reproduce
installed data/hardware. Next: section-level semantic validation attribution,
then measured streamed decoding/JSON-round-trip optimization with all integrity,
authorization and recovery checks retained. Activities draft/scope/mixed tooltip
and virtual-only Save were verified; physical preferences unchanged, virtual
originals restored and freshly read. Frontend gate evidence: 1,670 passing tests.
No WPF/AI control, publication, secrets, production SQL, commit or push.
See docs/STARTUP_CONTENTION_2026-11-24.md and parent
artifacts/library-startup-breakdown-20261124/.

2026-11-24 Startup/contention (BACK-150 / BACK-158 / ENG-005):
Unchanged native-attribution replay now proves complete keys/actors in a fresh
read transaction before using the original write path for missing keys. Five
warm replays take zero writer reservations instead of five; a reserved-writer
200-record replay changes from a 358 ms failure to 1.73 ms success. This is a
contention improvement, not an uncontended CPU or matched startup speedup.
All 2,397 foundation tests and required synthetic Library/storage scale checks
pass. Three backend files are installed over Samba, all 477 runtime hashes match,
and an in-app-browser restart/recovery is verified. New timing identifies 11.35 s
in Library initialization out of 12.11 s integration setup; watchdog lag is 60 ms.
Workspace and read-only Library browsing recovered. Next: split Library startup,
History validation, connected attachment and removal recovery into measured work
and executor waits before further optimization. Existing authority, receipt and
recovery fences remain. No WPF/AI control, secrets, production SQL or commit/push.
Evidence: docs/STARTUP_CONTENTION_2026-11-24.md and parent
artifacts/ha-startup-contention-20261124/.

2026-11-24 Native Activity descriptions and links (HA-003 / BACK-142):
Invocation-time script entity/name snapshots, per-category icons, native script
more-info references and actual event context IDs are implemented. Manual
publication keeps HA's authenticated user context; the selected script gets a
dedicated child root so publication/sibling automation contexts cannot gain the
trusted publish bridge. Only real matching script_started events supply run
context for native cause/trace navigation. Existing payload schemas, options,
authorization, revisions and recovery are unchanged. All 2,389 foundation and
1,668 frontend checks pass, including eight new metadata/lifetime regressions.
The six backend files are copied to HA with a verified code backup. Main-chat
Codex in-app acceptance completed after one authorized restart: new 14:42:49 and
14:47:16 Eastern device Activity rows show captured script names, distinct icons,
native more-info and a real matching retained trace/cause chain. With both
publication/request recording off, the 14:45:49 virtual X publication still ran
the attached script (native executed trace) but added neither VestaHome row.
Both options were restored and freshly read back; the original blank Current
and draft were restored. The physical board and its preferred-target setting
were unchanged. Fresh filtered HA logs show only the setup-over-ten-seconds
warning, without the prior unscoped registry deprecation or Activity errors.
One native frontend unknown-subscription warning occurred during navigation.
No alternate browser, WPF/AI operation, stored key or production SQL access.
See docs/ACTIVITY_VALIDATION_2026-11-24.md and parent artifacts/ha-activity-live-20261124/.

2026-11-24 HA Activity qualification (HA-003 / BACK-142):
Categories, Automation expanders and Activities share the 15px section inset;
the Future Activity note is centered secondary text. Live virtual Playground
publishes verified publication/script recording independently on/off, with native
device-page Activity, own-readback deduplication and restored original content/
preferences. No physical publish, WPF or AI operation. Positive external-change
detection and muted-baseline/no-replay behavior use the actual virtual coordinator
with disposable SQLite, not a fabricated live event. The new Activity lookup uses
the config-entry-scoped registry API after live logs exposed its deprecated
predecessor. Full foundation 2,381 and frontend 1,668 checks pass. See
docs/ACTIVITY_VALIDATION_2026-11-24.md for evidence and live acceptance boundaries.
Both code changes are installed with all 476 runtime hashes verified. Restart
was requested in the Codex in-app browser; HA subsequently returned HTTP 200 and
served the frontend. Final post-restart publish/log acceptance remains pending:
browser reconnection failed, then automatic review rejected further observation
as outside the requested Codex-only path. No alternative browser was used.

Remaining Activity compatibility: the native full Activity panel resolves device/
integration source filters to entity IDs, hiding an entity-free Playground's
custom events despite correct native device-page history. Investigate a supported
HA solution without inventing publication outcomes or adding duplicate entries.
The earlier setup-over-ten-seconds warning remains a separate startup opportunity.

2026-11-24 Settings feedback — DEPLOYED after explicit authorization (HA-003/BACK-130):
The owner lifted the earlier deployment hold. Code-only Samba backups and one
authenticated restart installed revision 892615217f634c6aaff1332f. All 470 runtime
files match current source and all six changed public modules match exact bytes.
Routine Boards/category loading and board-save progress no longer flash text in
the Settings action footer. Busy/admission behavior remains; errors, unsaved-draft
warnings and original recovery feedback/actions remain. Explicit connection-test
results prefix the captured HA board display name; success is now e.g. "Kitchen
board: Connection read succeeded." without "Nothing was published." Failure
results are named too, and replaced connections cannot publish stale feedback.
All 1,655 frontend tests and pinned source checks pass, including pending read/
save and both category sections. Live Codex DOM samples observed empty footer
feedback while both Boards and Rotations category reads had aria-busy=true, and
after settlement. Explicit physical Test connection succeeded with "Vestaboard:
Connection read succeeded." No disclaimer remained. Settings was cancelled
without saving configuration or publishing. Previous Settings glyph/script-state
visual edits were reviewed and included in the same validated bundle. No WPF
control or AI-tab changes. Source remains uncommitted. Evidence: parent
artifacts/ha-settings-feedback-deploy-20261124/; offline cases remain under
artifacts/ha-settings-feedback-20261124/.

2026-11-24 Note product illustration fix (HA-003/BACK-082):
Decorative Note previews now own exactly 45 cells in a 3x15 grid; the Array owns
four such Notes (180 cells). They no longer inherit Flagship absolute positioning
or hide a 132-cell tail. Flagship remains 6x22; unsupported Note/Array admission
is unchanged. All 1,647 frontend tests and source checks pass. The combined
candidate includes the latest validated dashboard resource-status guide update.
Code-only Samba backup/install and restart verified all 470 runtime files at
d0a238424f09a9232c196a6e with exact served module bytes. Live Codex DOM rectangle
measurements confirm 3 rows/15 columns/45 visible cells for all five Note tiles,
and 6 rows/22 columns/132 cells for Flagship. Setup/Settings were cancelled without
creating a board, changing config or publishing. HA initially reported setup_retry
and an over-10-second setup warning, then recovered; no backend code changed.
The previous 2,368 foundation pass remains backend evidence, not a new run for
this frontend-only fix. Evidence: parent artifacts/ha-note-preview-20261124/.
No WPF or AI-tab changes.
Newer concurrent changes to board-details-editor.js and styles.js appeared after
the validated candidate was installed. They remain preserved and excluded from
this deployment; the Note grid fix remains present in both source and live code.

2026-11-24 remaining dashboard editor deployment (BACK-157/BACK-150/ENG-009):
All remaining side-chat runtime changes are validated and installed, including
the shared board identity/popover editor and removal of the fallback-finish
override. Combined frontend gate passes 1,644; foundation passes 2,368. Samba
code backups preserve the prior three files; all 470 installed runtime files
match revision 7a42ebf1be50232fed26ae56 and the three changed public modules match
their exact source bytes after one authenticated HA restart. Live Codex browser
verified the native handoff, selected physical board stub, both rich picker
options, Playground preview and board-only YAML without a finish field. Cancel
discarded the unsaved test card; no dashboard/resource config was saved and no
publication occurred. Normal workspace is ready. One generic HA startup console
Object entry had no VestaHome source attribution; no editor failure was observed.
The earlier three-file exclusion is superseded by this deployment. Runtime
evidence: parent artifacts/ha-remaining-20261124/. Source changes remain uncommitted;
no WPF control or AI-tab changes.

2026-11-24 occurrence reconciliation (BACK-150/BACK-158):
Short eager and deferred rotation carousels retain occurrence records, board
cells and unchanged native badges while repainting current content. The production
component probe measures zero new cells on refresh, previously 264–528 in sampled
carousels; it is not a native browser/GPU speed comparison. All 1,641 frontend and
2,368 foundation tests pass. Code-only Samba backup/update and authenticated
restart verified revision 17b62ef57a468aa2f9724d84 and exact served renderer bytes.
Live three-move out/return admitted at depth three, restored current fixture
counts 120/0, measured 1510.7/926.5 ms queues and retained receipt verification
without named full-reset/fallback timing. Normal URL restored; no final console
errors. Offline 64/128/200 continuation/recovery probes retain 1/2/4 bounded writes.
Full evidence/boundaries are owned by the parent eleven-slices validation note.
Three unrelated local runtime files changed after candidate staging; those edits
are preserved and excluded from this deployment and the earlier full gate counts.
Slices 12–15 remain parent backlog.

2026-11-24 pending category moves (BACK-150/BACK-158):
Board and rotation source rows hide while queued/executing and reappear on failed
or cancelled moves; retained identity, permissions and receipt recovery remain.
All 1,640 frontend tests and source/contracts checks pass. The bundle was backed
up, deployed over Samba and restarted at 1e9ae84f002d6769b791eded, with all 470
runtime files verified. Live three-move out/return checks restore rotation 125/0
and board 72/0 counts, retaining hidden DOM nodes and recording receipt checks
without named full-reset/fallback timing. Queue samples are 728.7/603.6 ms for
rotations and 686.3/658.6 ms for boards; these are acceptance, not controlled
speedup measurements. Final workspace URL has no diagnostic flags.
No AI-tab changes or WPF control.

2026-11-24 larger performance/dashboard pass (BACK-150/BACK-158/BACK-157):
Unchanged settled Current and Playground updates avoid repeated paints while
observing mutable glyph/variant/finish/selection changes. Main cells retain their
DOM; initial setup_retry discovery is bounded, read-only and target/owner fenced,
preserving draft, foreground work and unresolved originals. All 1,638 frontend
and 2,368 foundation cases pass. The final bundle is deployed/restarted with all
470 runtime files matching revision 66f27d5c8bdfd2c8539e19a9 and exact served source.
Three reviewed rotation moves and return enter at depth three, verify receipts
and restore 125/0 counts without named reset/fallback; timings do not establish an
overall queue gain. Saved/Deleted range/single-action checks and a 443-second
flags-free idle check pass. The dashboard house-plus icon is above Favorite in
the live action rail, with matching 36px geometry, original name/tooltip/guide and
authority gates. The action stays visible regardless of dashboard placement;
no dashboard placement scan is required. No WPF control or AI-tab changes.
See docs/BIG_PERFORMANCE_PASS_2026-11-24.md for measurements and test boundaries.

2026-11-24 sustained performance pass (BACK-150/BACK-158): Library changed paints
retain cells, reducing 200-paint synthetic DOM creation from 26,400 cells to zero
and local median time from 111.37 to 3.94 ms. Current glyph/color/accessible text,
badge replacement and external clears are covered; main/other editor rendering
is unchanged. Read subscription, disconnected metadata owner and disposed picker
races are fixed. Rotation target metadata repair is coalesced and bounded, fenced
against changed sessions, selection, foreground work and unresolved originals.
This reproduces a missing-metadata route to unavailable previews; the earlier
quiet-period live incident is not yet conclusively attributed. All 1,626 frontend
and 2,368 foundation tests pass. Six modules are deployed/restarted under revision
2146133bb9cafedd4c3e61d4, with all 469 runtime files matching. Live reviewed moves
and return accept three at depth three and restore 125/0 counts with exact receipts
and no named reset/fallback. Normal Saved/Deleted range and single-row action
checks pass. Opening before native startup completed required Reconnect once;
the flags-free target preview stays connected with 132 cells for 306 seconds and
no console errors. Library was closed at the normal workspace URL. Separately,
automatic initial-discovery recovery remains a BACK-158 follow-up. Evidence:
docs/LONG_PERFORMANCE_PASS_2026-11-24.md.
Authorization, revision/receipt verification, original recovery and fallback are
unchanged. WPF is not controlled and neither AI tab is changed.

2026-11-23 replacement-row layout (BACK-150/BACK-158): live profiling attributed
81 ms of a 93 ms outgoing preview DOM span to reconciliation, versus 1.4 ms to
row construction. Gathering all retained final bounds before starting animations
removes the alternating read/write pattern without changing motion distances,
duration, focus, selection, scroll, authority or recovery. All 1,615 frontend
tests and source gates pass; the installed/restarted HA runtime matches 469/469
tracked files. Two optimized outgoing bursts measured 16–18 ms reconciliation,
29–33 ms preview DOM and 620–659 ms queues, versus 81/93/752 ms in the matched
profile. Cache-only return queue timings remain network/write dependent. All
three moves entered at depth three, all receipts verified, and both pairs restored
125/0 counts with no observed error or named fallback/reset. WPF and both AI tabs
remain unchanged. A separate quiet-period live-target preview became unavailable;
reopening Library restored 132 cells without a write or console error. Its cause
remains a BACK-158 session/target-refresh follow-up. Evidence:
docs/ROTATION_ROW_LAYOUT_PROFILE_2026-11-23.md.

2026-11-23 control/paint attribution (BACK-150/BACK-158): diagnostic overhead was
only 2–3 ms per three-move burst; repeated footer and native target presentation
work justified optimization. Footer passes drop from 33 to 21 and unchanged
target repaints from twelve to zero. Exact target/session resolution, fresh
authority, per-receipt checks, original recovery, focus/selection/scroll and
fallback remain. Unchanged/nonanimated row reconciliation skips unused geometry;
explicit animation origins still work. All 1,614 frontend tests and source
gates pass. Optimized HA runtime is deployed/restarted and all 469 tracked files
match. Live notification/control times improve; replacement-row DOM time has no
measured improvement yet and remains a profiling target. WPF, AI tabs and the
shared board renderer are unchanged. Evidence and live limits:
docs/ROTATION_CONTROL_PAINT_PROFILE_2026-11-23.md.

2026-11-23 rotation backfill/control follow-up (BACK-150/BACK-158): queued category
moves now fill replacement previews once, retaining per-receipt closing policy,
selection/focus/scroll and original-only recovery. The active browser owns its
final controls; unchanged DOM property writes are skipped without caching
authority. All 1,608 frontend tests and source gates pass. Deployed/restarted HA
matches all 469 runtime files. Two matched outbound/return pairs accepted all
three moves at depth three and restored 125/0 counts. Outbound queue averages
improved about 9% and preview DOM about 36%; return queue/notification timings
did not show a consistent improvement. Thirteen policy reads remain per burst,
with no named fallback/reset observed. Evidence and limits:
docs/ROTATION_BACKFILL_PROFILE_2026-11-23.md.

2026-11-23 client settlement follow-up (BACK-150/BACK-158): reuse verified rotation
navigation choices instead of rebuilding them per move; attribute queue handoff,
preview wire/DOM and navigation costs. Fully fenced no-dialog rotation moves can
use existing transactional execution authority without a redundant client policy
exchange: live bursts use thirteen rather than sixteen policy requests per three moves.
Backend policy/approval-change tests explicitly bypass intermediate client reads;
receipt verification, uncertain-original recovery and full refresh fallback stay.
Occurrence proofs also advance only under an exact closed metadata-only move,
avoiding redundant preview downloads while retaining the fresh closing policy.
Active native rotation reads skip the deletion-attribution scan that cannot
decorate active rows; Deleted output and attribution remain unchanged. Two live
outbound/return pairs restored counts 125/0 with no named fallback/reset. Remaining
measured source-view cost is new-row preview DOM work (about 153–163 ms/burst).
Validation/deployment measurements: docs/CLIENT_SETTLEMENT_PROFILE_2026-11-23.md.

2026-11-23 follow-up (BACK-150/BACK-158): reproduced an obsolete deferred-refresh
failure revoking a replacement verified Library context. Ticket-scoped failure
ownership prevents this without suppressing current failures or authority loss.
The matched disposable three-move profiler retains all 16 policy fences and
original reconciliation. Local Execute is dominated by durable commits; no
permission cache, wider transaction or concurrent mutation was justified.
Rotation-move diagnostics now separate queue/worker/return and Execute substages.
Live verification and final gate results are recorded with this pass's evidence.

2026-11-23 foreground rotation profile (BACK-150 / BACK-158):
The opt-in administrator diagnostic now reviews three Browse rotations and enters
the existing production queue, preserving authorization, revision checks and
receipt recovery. The full 1,593-case frontend gate passes without skips. Live
move/return admitted all three before settlement and restored counts 125/0. The
first trial later invalidated unexpectedly; failure-only closed-label diagnostics
were added without changing fail-closed behavior. The retry and category navigation
retained the view through a three-minute quiet window, with no invalidation.
The original delayed reset remains unexplained; no permission cache or widened
concurrency is introduced. All 469 installed runtime files match this source.
See the parent validation/FOREGROUND_ROTATION_ADMISSION_2026-11-23.md evidence.

2026-11-23 delivery automation (ENG-009 / BACK-040):
The previous publication is accepted: all 19 hosted validation jobs passed at
dfb01fa; the installed 469-file runtime and served frontend match current runtime
source. No runtime file changes or HA restart belong to this automation pass.
Foundation now has two exhaustive module partitions per OS and a fail-closed
inventory aggregate; the unchanged storage scale gate runs independently on both
platforms. Weekly Maintenance calls the complete Validation workflow. Successful
full main-push validation produces exact-commit code-only development bundles,
without publishing HACS releases or deploying to the LAN. Grouped pinned Actions
upgrade PRs are configured. The four new delivery regressions and full 2,362-case
offline foundation gate pass with zero skips. Current workflow behavior is in
docs/DELIVERY_AUTOMATION.md; VestaHome/TODO.md owns cross-repository follow-through.

## Historical checkpoint notes

The dated snapshots below record intermediate investigation, not current pending
acceptance. Their later passing publication supersedes former deployment/CI holds.

2026-11-23 hosted CI follow-through (ENG-009 / BACK-040):
The Windows Foundation failure occurred during synthetic session setup, at the
test bridge's five-second worker completion bound. The test-only bound is now
30 seconds; production CommitFence deadlines, authority/revision checks and
receipt recovery remain unchanged. The failing setup passed 40 repetitions;
46 session/guarded-ledger tests and the full 2,358-test pinned offline gate pass.
Fresh hosted validation remains acceptance work. Parent evidence:
`../Vestaboard/docs/validation/GITHUB_CLEANUP_2026-11-23.md`.

The hosted installed-HA lane also exposed stale test fixtures: discovery readiness
became asynchronous and pending requests now persist across readiness changes;
entity registration takes the config-entry object. The isolated tests now await
readiness using HA's disposable storage/notification owners and preserve the
same pending original. Board-management drafts include polling cadence, and
board-settings failures retain their sanitized response in assertion diagnostics.
These changes affect tests only; fresh installed-HA acceptance remains required.

The installed HA runtime now passes all 318 cases. Browser acceptance is being
aligned with the retained-thumbnail cache, restored Saved tab, inline schedule
controls, durable outcome recovery and removed ordinary-warning dialogs. An
actual category double-click race was also found: an owned navigation retired
its initiating row ticket before its pending edit could complete. Navigation now
retains that ticket; other refreshes still retire it, and the existing completion
checks retain authority, session and generation fencing. The focused paint suite
passes 27 cases. The guarded Refresh focus return also passes the complete
1,577-case frontend gate, with no skips; it cannot steal focus from a newer
editor or external control. Browser helpers now wait for actual page completion,
not the initiating row intentionally kept enabled for a native double-click.
The updated installed-browser matrix remains required.

Further installed-browser follow-through reproduces a live carousel edge stall:
clientWidth 277, scrollWidth 938, actual scroll clamp 641.143 leaves a rendered
card overhang. Navigation now falls through to the normal verified next-window
path when a measured scroll assignment makes no progress. A fresh native Save
also encountered uninitialized shared profiles after its native receipt had
completed; that verified uninitialized state now sends no shared writes and
does not mislabel the completed native Save. Pending-original recovery and
invalid/unavailable proof rejection remain intact. These measured fixes pass
24 focused cases and the complete 1,579-case frontend gate with zero skips.

VestaHome validation at 8f7edd8 is now green, including Strict/Debug, the admitted
checkpoint and all three actual Mac lanes:
https://github.com/bradleymauk/VestaHome/actions/runs/45236933830.
Remaining Assistant browser follow-through identified stale drag availability
after cancelling a child modal and an unchanged registry update replacing an
open board picker. Close now recomputes controls after retirement without
focusing a reentrant opening. Equivalent rendered picker projections retain
their option nodes under the same connection/admin identity. The final-edge
geometry fact is invalidated by changed rows or viewport metrics. All authority,
revision and receipt checks remain owned by their existing paths.
The complete frontend gate passes 1,581 cases with zero skips. Fresh installed
browser acceptance and promotion of the matching bundle remain required.
Native chained-drag qualification also waits for finite row-paint animations and
checks the exact dragstart identity. Pointer-down/dragstart diagnostics distinguish
a moving native hit target from a controller/persistence error without bypassing
the normal gesture, authorization or receipt paths.

2026-11-23 publication checkpoint (BACK-150 / BACK-158):
The complete pending integration passes the pinned offline foundation gate
(2,358 tests) and frontend gate (1,575 tests). The frontend gate requires the
repository-pinned Node runtime; the system runtime was rejected before tests.
The remaining computer-policy failure diagnostics and Library foreground
handoff module were installed over Samba with code-only backups and verified
hashes. The parent publication checkpoint records restart and full installed
inventory acceptance. No production configuration, credentials or content were
changed by deployment tooling.

The November 10 stabilization findings and follow-through are maintained in the
[parent review](../Vestaboard/docs/architecture/STABILIZATION_REVIEW_2026-11-10.md)
and [parent backlog](../Vestaboard/TODO.md). BACK-150 owns browser observation
and BACK-156 owns the shared profile receipt decision.

2026-11-22, BACK-142 / BACK-157 feature code qualification:
Metadata-only publication outcome events and the guided selected-board dashboard
handoff are implemented. Full pinned foundation: 2,349 tests pass. Final frontend:
1,573 tests pass; the final JS-only readiness correction also passes 18 affected
packaging/target tests. No installed deployment or native event-bus/dashboard
acceptance is claimed. The parent TODO owns remaining qualification and the
contracts in spec/publication-outcome-events.md and
spec/home-assistant-dashboard-handoff.md.

2026-11-22, physical-import readiness handoff correction (BACK-150 / BACK-153):
Unattended WPF startup reproduces delivery/native_board_edit_unavailable after
receipt retention. Final original/readiness verification now runs after the
retained import task returns, and native health rechecks a snapshot overtaken
by another management operation. Two deterministic cases fail before the fix
and pass after it; 45 focused import/native-edit/recovery cases pass. Revocation
and actual native changes after commit still deny delivery; receipts survive
without replay. Full pinned foundation gate passes all 2,328 cases in 260.169s,
with lint/format, warning, network-prohibition and no-skip gates intact.
Corrective deployment verifies 466 installed files and 140 served modules after
one restart. Untouched WPF reconnects automatically: Library verification 34 ms,
refresh 1,331.5 ms, no new rejection observed. Owner-authorized Debug restart also
stays connected unattended: startup ready 2,401 ms, initial refresh 699.4 ms,
no new rejection over a minute. The parent TODO owns current live evidence;
drag-burst qualification remains open.

2026-11-22, physical-import offline contention/recovery evidence (BACK-150 / BACK-153):
Five event-gated tests cover native-read admission, revocation, occupied native
configuration admission, post-ready delivery contention and lost association
reply recovery through a fresh owner. Focused packet: 24 cases; full pinned foundation:
2,325 cases pass. A post-proof metadata read can reject delivery while the single
ready receipt remains recoverable without new writes; this characterizes a
possible mechanism, not the confirmed live cause or desired permanent behavior.
Runtime and deployed diagnostics are unchanged. The parent TODO owns active
diagnosis; see ../Vestaboard/docs/validation/HA_PHYSICAL_IMPORT_REJECTION_2026-11-22.md.

2026-11-22, HA main command density (HA-003):
Clear, Copy Live, Library and the main Now/Schedule mode buttons use compact
32px targets. The bordered mode housing is 34px and the shared command label
row can shrink to 34px while still growing for wrapped labels. Publication,
date/recurrence, steppers, action rails and Library/Rotation controls keep their
existing sizes and behavior. The pinned frontend gate passes 1,561 tests;
15 package/import checks pass. Frontend `f3e84b308e2fb9a25437ae2e` is deployed
over Samba after one authenticated restart; all 465 installed-file and 140
served-module hashes match. At native 925x1003, all five buttons are 32px
(previously 44px), mode housing is 34px (46px), and command bar is 386px (398px).
Publication group shrinks 189px to 177px; steppers remain 44px and Now Publish
remains 96px. The three secondary buttons occupy a 112px stack instead of
148px inside their unchanged shared container. Evidence: parent
artifacts/ha-command-density-20261122/.

2026-11-22, HA Playground bit hit testing corrected (HA-003 / BACK-150):
Pointer selection now uses the same fitted measured bit-face centers/pitches as
rendering, rather than dividing the full housing into a uniform grid. At the
717.953125px desktop housing, the previous mapper missed 60/132 bit centers and
324/660 sampled face points; the corrected mapper misses zero. The full pinned
frontend gate passes 1,559 tests, including every face corner/center over four
desktop widths and five fractional scales plus actual workspace routing and
the installed desktop's measured final-face center under pixel rounding.
Frontend `70281770f778cfc620c548bd` is deployed over Samba after one
authenticated restart; 465 installed files and all 140 served modules match the
immutable candidate. The 15 imported-geometry/package checks also pass. Native
browser clicks select the intended indices 131, 110, 21, 22, 65 and 0 after a
full document reload; caret 0 and the blank draft were restored. Evidence: parent
artifacts/ha-bit-hit-testing-20261122/.
The fix is included unchanged in the later compact-controls frontend above.

2026-11-22, HA integer-stepper and schedule-spacing qualification complete:
Frontend `9aa52711809790f63fa8f4ac` is deployed after one restart; all 140 served
module hashes match. The 1,555-case frontend gate and 15 import/package tests
pass. Native 1394×1060 inspection confirms 44-pixel fields/wrappers, complete
20×32-pixel buttons separated by four pixels, aligned bottom edges and an
8-pixel datetime/action gap. Wave draft Up/Down, visible keyboard focus and
Classic disabled states pass; draft/mode and viewport were restored. Runtime
changes are CSS only in `styles.js` and `board-details-editor.js`. No publish or
configuration API write occurred. Evidence is in the parent
`artifacts/ha-stepper-density-20261122/`; owning behavior is in `docs/FRONTEND.md`.

2026-11-22, HA standalone workspace board sizing qualified:
Frontend `e81c88926ae5e77a7664c04b` is deployed with all 140 served module hashes
verified and 1,552 passing frontend tests. Only `styles.js` changes at runtime.
At the owner's 1394×1060 desktop viewport, native main client/scroll height is
1000/1000 pixels, compared with 1000/1125 before. Both boards are proportional
717.953125×265.984375 pixels; all bottom controls are visible without a vertical
scrollbar. Library preview geometry is unchanged. Evidence is in the parent
`artifacts/ha-workspace-heightcap-20261122/`; owning behavior is documented in
`docs/FRONTEND.md`. Native short/narrow fallbacks retain vertical auto-scrolling
and no horizontal overflow: 1394×800 keeps the 400-pixel housing floor; 1000×768
fits boards to their natural column. The temporary viewport override was reset.
No WPF control was used.

2026-11-22, BACK-150 History keyboard/preview qualification complete:
Frontend `1df60318940b9888a5ea51df` is deployed and all 140 served modules
verified. The 1,549-case frontend gate and 15 import/package tests pass. Live
click plus ten immediate Shift+Down gestures now selects eleven rows and focuses
index ten, compared with one selected/focus zero before. Mixed board/rotation
preview switching, Ctrl focus/toggles, ranges and close/reopen passed with no stale
preview, History warning/error, pending original or History mutation. Owning
behavior and qualification details are in `docs/FRONTEND.md`; closed live
evidence is in the parent `artifacts/ha-history-navigation-20261122/`. Parent
TODO remains the active backlog owner. No WPF control, rebuild or redeployment
was needed for this documentation reconciliation.

2026-11-06, BACK-150/BACK-153 and physical-board import active pass:
Owner requested WebSocket refreshes in HA and paired WPF, automatic saved physical
board import for every approved paired role, ordinary linked WPF board editing
and scheduling to HA Playground Assistant. Windows' local Playground is excluded
from HA board/device/entity and live-content transfer. Manual refresh UX remains
backlog-only. Native import/editor workflows and scoped observation have focused
offline evidence; full consolidated validation is in progress. Shared native
editing retains Admin authority and keys; room intent distinguishes unresolved,
explicit No room and selected room. Ready means verified native plus shared
completion; held/unknown originals never replay. WPF producer/consumer integration
and installed owner acceptance remain open. No push or browser control.

2026-11-06, owner-requested History UI deployment:
Commit030ed26 is installed at frontend revision0e8f892421361f0f6550658a.
All427 integration files verified with prior code backed up; one HA restart.
HA reports one loaded entry and ready workspace/Library; all118 served modules
match the candidate. Frontend995, preview-package12 and pinned source/contracts
checks passed. Owner browser acceptance remains pending. No push/browser control.
Evidence: parent artifacts/ha-caption-pass and artifacts/ha-board-fixes/history-ux-*.

2026-11-06, HA-003 History controls/tooltips/loading follow-through:
Owner reported an inherited unstyled tooltip, uppercase loading messages and
periodic History action-button pulses. Managed panel help now uses accessible
description linkage; HA loading labels are lowercase. Quiet History observation
keeps controls stable, with one retained drain and strict foreground action/
connection/selection fences. All995 frontend tests and12 preview-package tests
pass; pinned lint/format/source/contracts checks pass. No backend Python behavior
changed, so the full backend suite was not repeated. Owner browser acceptance
remains pending; commit only, no deployment or browser control.

2026-11-06, HA-003/BACK-125 installed background acceptance:
Owner confirmed the deployed HA background fix. The lower background-strip
defect is accepted at revision63bdcb86b38278e4b0db0402. Other browser/room/Deleted
and WPF startup acceptance remain separate; no additional deployment or push.

2026-11-06, owner-requested HA deployment for WPF startup retest:
Local commit6362dba deployed with the earlier dark-background/accent fixes;
no Git push. All427 integration files verified, prior code backed up and one
HA restart requested. HA2026.11.0 reports one loaded entry, ready workspace and
Library; all118 served frontend modules match revision63bdcb86b38278e4b0db0402.
Frontend989 and synthetic storage gates pass. Full backend run1954 had only two
preview module-list subcase failures; the corrected list passes all12 preview
tests, followed by repository-wide lint/format/source/contracts checks. No full
backend rerun after that tool-only correction. Native Linux and owner browser/
WPF startup acceptance remain open. Physical WPF board import and the underlying
installed Deleted read failure are not claimed resolved by this deployment.
Evidence: parent artifacts/ha-caption-pass and artifacts/ha-board-fixes.

2026-11-06, BACK-148 focused room path before BACK-147:
Owner requested device/entity assignment verification first, including changes
made through HA's native interface. Read-only registry verification reports one
VestaHome entry/device assigned to a valid room, zero installed entities and no
broken links; zero mutations. Native mutation adapter and existing journal controls
pass21 isolated checks: physical/virtual assign, move, No room, rename, deleted
room revalidation, stale external edit and device replacement. Two native Linux
harness cases are authored for actual HA entity inheritance, later-created
entities and explicit overrides; they are not executed on Windows or claimed
passing. External device/entity/area/floor changes now invalidate connected
metadata through a retained coalesced observer. Names, icons and floor mapping
are included; startup captures without writing and backup/shutdown drain work.
Completed native Save evidence is retired only after a proven healthy baseline
and same-identity room-only edit; genuine recovery remains blocked.
BACK-147 implements persistent setup completion and a first-workspace-open popup;
No room completes setup. Existing choices survive upgrades. Native Linux and
owner browser acceptance remain pending; browser control is prohibited.

2026-11-06, BACK-054/BACK-055 and HA-003 board/Deleted follow-through:
Owner reports WPF omits Playground Assistant from Settings and its native HA room
from the selector, HA does not import the saved physical WPF connection, Deleted
fails on opening, and Rotations focus overlaps the scrollbar. Negotiated target
format2 adds trusted kind/native room display metadata; legacy requests remain
format1. Fake-only target/native-room tests12 pass. Read-only navigation no longer
uses mutation-uncertainty fallback text. The Rotations gutter/focus check passes
with32 actual-component synthetic categories, real desktop scrollbar, 8px gap and
inset outline. Underlying installed Deleted failure remains under diagnosis.
Physical WPF-only native creation/credential transfer remains unimplemented.
Owner decided it must work for every approved paired role, without promotion;
the narrow own-source import workflow remains separate from broad device editing.
A private-import workflow proposal exists; no handler/producer is implemented.
Owner now authorizes deployment after HA/WPF board fixes are complete; no Git
pushes. Owner approved stored-token reuse for this pass. Protected Library reads
still reject that token as unauthorized because they require a normal browser
session. Owner prohibits browser control and will perform browser verification.

2026-11-06, HA-003/BACK-125 fixed-dark workspace coverage:
Read-only inspection of the installed Firefox workspace reproduced the exposed
lower background strip. Workspace sizing now uses desktop viewport height rather
than an unresolved parent percentage; main content retains internal scrolling.
Dashboard card sizing and the fixed dark palette are unchanged. Actual-component
checks at 1100x800, 1440x900 and 2000x1200 confirm full viewport coverage, internal
scrolling and contained Library popups, with no JavaScript errors. Frontend981 and
source/toolchain checks pass. Installed acceptance remains pending; commit only,
no deployment. Evidence: parent artifacts/text-consistency/ha-workspace-height.json.

2026-11-06, BACK-125 fixed-dark accent contrast follow-through:
Corrected shared accent text/title contrast to cover Window/Card/Inset/Action,
including selected controls. Refresh tracks all four tiers; primary accent fills
retain their configured color and separate foreground. No light theme or host
surface inheritance. Frontend 981 and focused four-case regressions pass with
zero failures/skips; actual-component profile changes retain drafts/dark surfaces
and meet at least 4.5:1 accent-text contrast on all four tiers, with no JavaScript
errors. Source/toolchain checks pass. Fixed-dark background seam and
installed profile-switching acceptance remain open. Commit only; no deployment.

2026-11-06, HA-003 room reconciliation button casing:
Owner requested lowercase action text. The room-choice buttons now read
"cancel import" and "use room". Local commit only; no push or deployment.

2026-11-06, BACK-125 primary accent review checkpoint:
Owner clarified: recognize HA primary accent only; no light theme or host surface/
text inheritance. Keep fixed dark surfaces and existing brand/board/publisher/
status meaning. Existing primary-color refresh works in isolated actual-component
profile probes without changing drafts. Review and remaining contrast, installed
acceptance and fixed-dark background seam checks are recorded in
docs/THEME_INTEGRATION_REVIEW_2026-11-06.md. Broader acceptance remains open.
Owner requires commit only: no further pushes or deployment during this pass.

2026-11-06, HA-003/BACK-130 additional display-text selection:
Extended nonselectable display text to the workspace, including Settings
navigation. Editable fields, copy-text dialogs and Diagnostics/About values
remain selectable. Frontend 979 checks pass, with no failures or skips. Actual
desktop Settings drag-selection and Diagnostics/editor selection checks pass
without JavaScript errors. Commit locally only; not deployed.

2026-11-06, HA-003/BACK-130 Playground caption:
Owner requested removing "not sent" and lowercasing the remaining label. The
Playground heading now reads "editable". Frontend 979, package 12 and source
checks pass. Deployed/restarted frontend 1de79d5437ec03f9b2b50efc; served index
matches the candidate, entry/workspace/Library are ready and ten History records
remain readable/admitted. Fresh code backup retained. Evidence: parent
artifacts/ha-caption-pass. Hosted CI remains billing-blocked until December.

2026-11-06, HA-003/BACK-130 resumed desktop focus/resizing review:
Owner authorized this slice after the scrollbar deployment. Review actual product
Boards, Deleted, Rotations and Advanced components for stable popup geometry,
visible footer/actions and focus restoration at desktop window sizes; repair only
reproduced issues. Use isolated synthetic data, not publication or owner data.
First bounded checkpoint passes 15 tab projections across 1100x800, 1280x1000
and 1440x900 desktop windows: identical outer geometry, one active tab, contained
footer actions and no JavaScript errors. Add category Escape and Library dismissal
restore their invokers at all three sizes. Actual populated/multi-selected Deleted
and injected read-failure states keep footer client/scroll height 44; failed read
shows exactly one Refresh Library action. No new runtime fix was required by
these checks. Advanced's light source canvas matches the explicit WPF palette.
Evidence: parent artifacts/text-consistency/ha-back130-review.json and
ha-back130-deleted-state-review.json. Broader native/installed, zoom and publication/
History acceptance remain open; this checkpoint does not close BACK-130.
BACK-147/148/149 remain backlog-only. Installed-HA acceptance remains separate.

2026-11-06, HA-003/BACK-130 carousel scrollbar follow-through:
Board and shared Rotation carousel scrollbars now explicitly use the dark control
scheme with thin action-surface thumbs and inset tracks, matching the existing
WPF control palette instead of the native bright scrollbar. Desktop review,
pinned frontend 979, package 12 and source checks pass. Actual desktop Board and
Rotation controls verify the native dark thumb/track colors and functioning
horizontal scroll. Frontend 88ed1e4ae17e0c984ee266ae is deployed/restarted and the
served stylesheet matches the candidate; entry/workspace/Library are ready and
ten History records remain readable/admitted. Initial preflight safely stopped
on SMB error64; owner restored the share and the verified deployment then completed.
Evidence: parent artifacts/ha-scrollbar-pass.

2026-11-06, HA-003/BACK-130 Library text and occurrence tooltip follow-through:
Disabled browser selection of Library display text and shared rotation carousel
captions while preserving selection in editable fields. Occurrence tooltips now
start with the ordinal/transition/step/delay caption and append the optional name;
accessible names follow the same order, including paged ordinal offsets.
Frontend 979 and package 12 pass without failures/skips; source checks pass.
Actual desktop controls verify dragging category text selects nothing and the
category textbox retains Select All. Deployed frontend 47467799fc9d8b86992c69fd;
both changed modules match over HTTP, entry/workspace/Library are ready and ten
History records remain readable/admitted. Fresh native/code backups and one
verified restart completed. Evidence: parent artifacts/ha-library-text-pass.

2026-11-06, HA-003/BACK-130 Color Field tab-return and disclosure follow-through:
Reproduced the same-view tab return skipping the carousel rebuild after Rotations
filtered Color Field. Boards now rebuilds that projection, keeps its category and
selects/previews its first admitted item. A Color Field-only Rotation source list
shows the secondary empty-state message. Library, Deleted and Settings disclosure
headers use the existing shared icon with the WPF circle/chevron geometry, spacing
and weight. Actual desktop components verify Color Field disappears for Rotations
and returns selected in Boards; disclosure measures 18px with an 8px label gap.
Pinned frontend 979 and package 12 pass without failures/skips; source policy
passes. Deployed frontend f19a11df00c9f9bcbad86ffb, all five changed modules match
over HTTP, entry/workspace/Library are ready and ten History records remain
readable/admitted. Fresh native/code backups and one verified restart completed.
Evidence: parent artifacts/ha-carousel-pass. Hosted CI remains billing-blocked.

2026-11-06, HA-003/BACK-054/BACK-130 room/import/editor follow-through:
Home Assistant Room label is centralized. Imports automatically select one
matching room, require a modal choice for missing/ambiguous rooms and revalidate
that choice in native setup before credential verification/final save. Empty and
obsolete popups cannot submit; cancelling clears transient credentials. The
existing floor/icon picker is reused. Added bounded read-only board_settings_rooms
for approved Admin clients, preserving native registry order with fresh context,
authority and revision checks and no settings/provisioning initialization. Escape
returns editor focus to the selection anchor in either direction. Focused native
setup/import tests 20 and room/profile tests 15 pass; actual synthetic desktop
modal/floor picker and keyboard focus are verified. Frontend 978, relevant backend
68 and package 12 pass without failures/skips; pinned source checks pass (632
formatted files). Deployed 419 integration files, frontend revision
8286afbe95ff84517eed062b. All five changed JS modules match served hashes;
entry/workspace/Library are ready and ten retained History records remain admitted.
Fresh native/code backups completed and one restart was requested and verified.
Evidence: parent artifacts/ha-room-pass. Hosted CI remains billing-blocked until
December; native browser/controller and full registry lifecycle acceptance remain
separate from these local checks and read-only deployment verification.
Parent BACK-147 virtual first-run room choice and BACK-148 registry lifecycle
verification remain backlog, not implemented/claimed by this pass. Automatic WPF
physical registration and WPF reconnect/client-room integration remain separate.

2026-11-06, HA-003/BACK-130/BACK-137 interruption and category follow-through:
Reproduced/fixed transient dual Boards/Rotations highlight, retained seven-digit
Saved/Deleted timestamp rejection and the read-failure footer's second/clipped
Retry row. Category activation previews its first verified Board; empty category
text uses the secondary brush. Exact HA host tests cancel before/after SQLite
commit and reopen the same disposable store: rollback has no original; lost reply
recovers one actor-bound canonical record by lookup without invoking Apply.
Frontend 975, relevant HA recovery 55 and package 12 pass with no failed/skipped
cases; source policy passes. Desktop actual components verify first selection
and healthy/failed Deleted footer height/scroll height both 44 pixels. Deployed
frontend de509e37cb5a1f445bcc81bb (four JS changes, no Python runtime changes);
all changed modules match over HTTP, entry/Library are ready, ten History records
remain readable/admitted. Code backup/one restart, no pairing reset or publication.
Evidence: parent artifacts/ha-deleted-pass. WPF reconnect implementation continues
separately; HA retains its existing actor-bound original protocol. CI stays blocked
until December by the owner-confirmed billing hold.

2026-11-06, HA-003/BACK-130 naming, badges and category refresh:
Settings retains Playground Assistant across open/cancel/Save and preserves native
before-images for journal/recovery. The virtual name is read-only; explicit Save
uses the fixed name. Bundled V marks have the WPF "bundled" tooltip and receive
pointer hover. Board/Rotation category rows no longer set hover titles. Admitted
empty categories retain composer/footer geometry and counts during busy reads;
failed reads still retire authority/content. Frontend 971 and package 12 pass.
Actual desktop components confirm Settings/selector names, category titles and
bundled hover. Deployed revision dbfa4a6b74873a077ddd8701; all seven changed
frontend modules match over HTTP, entry/Library are ready and all ten History
records remain admitted. Native local and code backups completed; one restart.
Evidence: parent artifacts/ha-navigation-pass. Hosted CI remains blocked until
December; no owner data, pairing, private visibility or publication was changed.

2026-11-06, HA-003/BACK-066/BACK-146 local CI follow-through deployed:
The full socket-denied foundation passes 1,900 cases; frontend 968, package 12 and
the gateway/storage regression packet 32 also pass. Corrected catalog-only gateway
metadata dispatch and unsupported managed-adoption poisoning of valid legacy
Libraries, plus confirmation focus handoff across an owner-opened dialog. The
regressions preserve original bytes/schema, authority, retirement and no-replay.
Saved/user carousel thumbnails now show author badges and date-only tooltips;
HA has no client sync badge and still excludes private records entirely.
Deployed source snapshot 310627901bc450ebbe04dcf911c92a5d4a245c00 /
frontend 98def74a41c62242e23e133d (418 integration files). Native local backup and
code backup completed, one restart succeeded, the entry/workspace/Library are
ready, all sixteen changed frontend modules match over HTTP and all ten existing
History records remain readable/admitted. No pairing reset, initialization or
publication. Evidence: parent artifacts/ha-ci-pass/handoff.json.
Hosted CI is NOT green: GitHub refused new jobs for account billing/spending;
the owner states it is blocked until December. Preserve remaining installed-HA
Library/catalog/board-settings browser acceptance and WPF Strict isolation holds;
local checks and actual synthetic desktop components do not replace those gates.

2026-11-05, HA-003/BACK-146 text, managed-panel and architecture review:
Rotation/Quiet Hours/refresh/author text now uses reviewed WPF presentation hashes,
with the protocol baseline unchanged. Removed eight confirmed unused local labels
and stale imported keys; dynamic Advanced help/error mappings remain. Managed
tabs retain focus/full opacity and show stable loading instead of blank frames.
Desktop frame recording passes with zero blank/missing-panel frames. Frontend965,
foundation1898 and twelve synthetic storage workloads pass. Final pin refresh,
source checks, commits/pushes and hosted CI are being reconciled. Existing390px
CI cases now use desktop800 with the same assertions/case counts. The completed
deep review is docs/ARCHITECTURE_REVIEW_2026-11-05.md; its refactors are recommendations.

2026-11-05, BACK-130/HA-003 current HA UX extension:
Delete after a native drop now returns focus to the selected occurrence and
removes only that occurrence; text fields retain editing. Target preview grows
within its footer column above the compact centered selector. All Rotations is
first, user categories remain between it and the protected Rotations root last.
Saved viewer insets/footer align with WPF; deleting the last saved Rotation keeps
the empty viewer/target available and retains the editable draft. Eight new and
fourteen prior desktop component groups pass. History read-only native evidence
found ten retained records; seven .NET fractional digits were rejected only by
the frontend. The History-specific validator now admits all ten without changing
storage; Initialize stays hidden on failed reads. Final validation and redeploy
completed: frontend a0eff12291758038b3aab987 is installed on HA 2026.11.0.
All seven changed modules match the candidate over HTTP; entry/workspace/Library
are ready and a new local configuration backup completed with Library ready after.
Frontend 964 and packaging 12 pass with zero failures/skips; source hygiene passes.
No Python backend bytes changed. The former c7f45235154122188798432c evidence is
retained in the parent artifacts/ha-ux-next prior-revision folder. The existing
pairing and ten History records remain intact; no initialization or publication
was requested. Owner browser reload remains the normal final visual acceptance.

2026-11-05, HA-003/BACK-130/BACK-066 desktop UX follow-through:
Owner's rail, Rotation opening/empty/first-drop/target/badge/transition/inset,
Settings expander/empty/Quiet Hours title and app-wide focus/error-only feedback
corrections are implemented locally. Frontend 961, packaging 12 and fourteen
actual-component desktop rendered groups pass; source/toolchain hygiene passes.
Backend runtime is unchanged. No phone/mobile review was performed. Owner first
held reload, then explicitly authorized publishing this completed HA UX pass;
parent TODO and artifacts/ha-ux-next own deployment/readiness/backup proof.
WPF divider/expander work and post-pairing Library investigation are separate;
no pairing or content reset is part of this HA pass.

2026-11-06, HA-003/BACK-066 owner reaffirms desktop-only HA use:
Stop phone/mobile reviews and mobile-specific UX across all screens, including
Settings and Quiet Hours. Desktop resize/zoom checks remain in scope. AGENTS.md
and FRONTEND.md make this standing boundary explicit; earlier mobile evidence
is historical and is not permission for further mobile work.

2026-11-06, HA-003/BACK-066 Settings / Quiet Hours parity pass:
WPF shared editor copy, card, pinned weekly Start/End headings and footer,
changed-valid review admission, primary-theme treatment and error-only feedback
are aligned. Phone Settings navigation becomes a compact scrolling tab strip;
weekday controls wrap without clipping. Disconnect retires Quiet Hours and
obsolete native close events cannot clear a reopened Settings panel. Existing
policy CAS, roles and original-result recovery remain unchanged. Parent TODO
and artifacts/ha-quiet-hours own final validation and deployment evidence.
Rendered rapid reopening also reproduces a read-admission collision; Quiet Hours
now waits for the admitted board-settings read and rechecks active-page admission.
Closing withdraws waiting work without retrying requests or changing authority.

2026-11-05, BACK-130/HA-003/ENG-005 next three HA slices implemented locally:
Complete acknowledged Rotation History-to-Library transfer, inert Saved/Deleted
read retention with keyboard/reopen behavior, and timer/drag/delayed-read lifecycle
checks share the existing authority and mutation owners. Owner adds a visible
blank destination carousel, cleaner atomic Rotation opening,35px wider target,
contained location icons, WPF Manage glyph/rail sizing, transition layout fixes,
import Copy/Save busy-state and tooltip correction, script subtext removal,
15px badge clearance and wider icon-only trash actions. Final gates, rendered
proof, deployment and workbook status belong to the parent TODO and evidence
artifacts/ha-next-three. Native Rotation acceptance remains owner-deferred;
BACK-145 stronger isolation remains excluded. WPF work is separately owned.

2026-11-05, HA-003/BACK-066 Schedule/History interaction parity:
Owner starts the next unassisted HA slice. Shared manager tabs, Schedule selection,
keyboard paging/cancellation, captured double-click editing, WPF cancel copy/glyph,
grouped actions and missed-reason/rotation-caption placement are implemented.
History adds page/Command navigation and visible recovery focus. Exact original
receipts, private timing-only rows and retirement admission remain with existing
owners. Parent TODO owns final validation/deployment/Excel evidence under
artifacts/ha-manage-parity. BACK-130 complete rotation History-to-Library transfer
and normal-browser live Rotation acceptance remain separate; BACK-145 is excluded.

2026-11-05, BACK-130/HA-003 active Rotation and UX correction pass:
Owner resumes Rotations parity with all prior feedback plus import/auth action
alignment, floor banding/icon/spacing/tooltip corrections, pinned empty text/action
icons, name-initial identity bits, conditional far-left Refresh without menus,
and fluid carousel reorder/category reads. Existing execution/authority owners
remain; last-verified pixels are inert during a same-session read, and denial or
changed authority clears them. Parent TODO owns final checks/deployment/Excel.
BACK-145 stronger isolation remains explicitly excluded.

2026-11-05, HA-003/BACK-066 active UX parity pass:
Schedule/History presentation, compact selector, dynamically themed brand/identity
frames, error-only feedback, primary-color focus/hover/tooltips and script-picker
category/icon/Area/status/action treatment are implemented locally. Settings adds
read-only Assistant identity and Simple/Realistic preview choices, with no color
customization. Browser-local explicit-save persistence preserves physical finish.
Parent TODO owns final gates, deployment and handoff. BACK-130 Rotation UX and
BACK-145 stronger isolation remain deferred; this pass changes no execution owner.

2026-11-05, HA-003/BACK-066 owner publication/Settings follow-through:
First virtual publication prepares missing History storage on the admitted writer;
reads/startup do not create storage and partial/corrupt registration is refused.
Capture diagnostics use closed redacted reason/stage codes. Main failures receive
red alert treatment and 10px top margin. HA target names consistently use Playground
Assistant, independent of approval. Add/Edit/import share floor-ordered, icon-bearing
Area choices with indented rooms. Settings refresh is conditional and far-left in
the black footer, outside scrolling feedback. Board delete confirmation, target
selection and import styling are aligned to the WPF visual language. Confirmed
deletion refreshes and moves the active target to the next physical board/Assistant;
completed Save receipts accept membership changes while preserving surviving-value
and incomplete-save recovery. Parent TODO owns final validation/deployment proof.
Stronger isolation (BACK-145) and the Rotation visual follow-up (BACK-130) remain
deferred by the owner; neither is implemented in this pass.

2026-11-05, HA-003/BACK-066 whole-HA starvation correction:
Owner acceptance reproduced a frozen page, then loss of HA across devices after
tab changes. Independent read-only core API timed out. The scheduler set its wake
event without consuming it; once activation/running/composition fenced a tick,
wait_for of an already-set event did not yield, monopolizing the HA loop. All
three real-loop cases hang under an external watchdog before the fix. The loop
now consumes its previous wake before ticking, preserving wakes arriving during
the tick. Guarded liveness and repeated actual activation with a running timer
pass, alongside the existing scheduler packet. The prior synthetic browser runtime
does not run an unattended timer, explaining that acceptance gap. HA Rotation
opening now reads capabilities/Library only; explicit Publish/Schedule activates
and rechecks the selected native-to-portable identity. Focused frontend passes
27 cases. Complete backend passes 1,891 cases and frontend passes 900, with zero
failures/skips/warnings. Eight timer-running product-browser groups pass, including
eight complete tab cycles, heartbeat and zero activation/publication requests.
The synthetic driver retains the real timer task during requests; the separate
watchdog child runs repeated actual activation with its timer continuously active.
Parent TODO owns corrective deployment and normal-browser acceptance.
Owner restarted HA and was advised to leave VestaHome closed during correction.
No content reset, credential change, device publication or pairing is required.

2026-11-05, HA-003/BACK-066 shared scheduler follow-through:
Owner reproduced tab failure after the prior deployed frontend correction. A new
real retained-worker regression reproduces immediate busy rejection when another
HA participant owns the service worker outside the connected host's gate. The
owner requested one performance-focused refactor supporting HA, WPF and two macOS
clients, with no separate instrumentation project. LibraryService now owns bounded
FIFO scheduling for all callers: four audited readers or one exclusive writer,
32 total jobs, 30-second queued expiry and writer fairness. Removed the separate
connected gate and startup wait loop. Queued cancellation cannot cancel admitted
SQL; backup/shutdown drain every active job. Four actual SQLite readers, writer
fairness, backup/shutdown and four-client private-content isolation pass. Retained
receipt/history/adoption/backup regression packets pass. The frontend coalesces
same-view in-flight reads without caching authority, cancels queued/delivered reads
on retirement, and clears failed Rotation activation UI while preserving drafts.
Native sockets now multiplex four independently retired request leases rather than
rejecting all overlap. Backup owns a reserved writer slot, retains actual preparation
through cancellation and unwinds its live holds after a later participant fails.
Native tests cover a saturated queue with real Computers, failure, cancellation and
preservation of pre-existing restored-copy holds. Owner confirmed no legacy installs:
obsolete ComputerPanel permission/migration UI and its dead strings/tests are removed;
only current role-based data is accepted. Full Python foundation passes 1,889 cases;
frontend passes 898 and packaging passes twelve. Two old TemplateService cases
now assert queued cancellation instead of immediate busy rejection. An unrelated
Windows journal replacement returned numeric access-denied once; the same focused
sixteen-case packet and complete rerun pass, without storage retries or relaxed
assertions. Its intermittent cause remains unconfirmed. The current Computers
confirmation uses retained role text; actual-browser Cancel verification is part
of final review. Parent TODO owns deployment
and installed acceptance; no live pairing/publication or data reset is performed.

2026-11-05, HA-003/BACK-066 Library overlap correction validated:
Raw rotation metadata reads now use the same coordinated read admission as other
Library reads. Queued requests capture immutable operation/payload snapshots;
caller mutation cannot turn a retried read into a write. One exhausted busy policy
probe retains verified rows and schedules another bounded check; repeated failure
still closes admission. Actual authority changes continue to invalidate immediately.
The synthetic transport now exposes native overlap instead of serializing it away.
All 895 frontend cases and five compound role-bound product-browser checks pass,
including repeated tab browsing, overlapping metadata reads and busy-policy recovery.
No mutation retry, publication or real pairing is added. Parent TODO owns this
corrective deployment and installed acceptance. The owner-authorized update scope
and explicit token-reuse authorization continue to cover this correction.

2026-11-05, HA-003/BACK-066 owner startup/control follow-through validated:
Selected idempotent Library reads now wait through bounded busy admission, while
mutations/setup retry remain one-attempt. Tests cover recovery, exhaustion,
non-busy rejection and connection replacement. Current refresh stays an SVG rail
button with shared green-check feedback only after an accepted current-generation
read. Healthy virtual Playground hides reconnect and redundant publication text.
Native checkbox/radio accents follow HA primary. Clear/Copy Live successes are
quiet; necessary main feedback is centered below Playground. Both actions are
blocked during preview. Shared spec/transitions-v1.json supplies WPF embedded
metadata and HA hash-pinned/generated picker/backend vocabulary, with the selected
description in the collapsed tooltip. HA gates pass 1,877 backend / 892 frontend;
five compound product-browser checks pass with no publication or external access.
Parent TODO owns deployment evidence and remaining installed/pairing acceptance.
Owner explicitly authorized token reuse for this update/reload only.

2026-11-05, HA-003/WPF-014 setup/pairing and theme follow-through deployed:
HA's configured primary color feeds the shared accent owner. Open logs and
Integration settings are Secondary buttons opening new tabs to retain drafts;
Check again is Primary. Logs deep-link to /config/logs?filter=vestahome, with
short visible guidance and detailed tooltip. The title remains outside the
content scroller; compact spacing fits 1920x1120 and 1920x1080 synthetic desktop
viewports without a vertical scrollbar. Smaller heights scroll only content.
Safe bounded setup diagnostics and HA-owned attribution busy retry are active.
Startup computer-policy reads wait boundedly on retained Library work; a
reproduced completed-worker retirement starvation race has regression coverage.
Final offline gates: 1,875 backend, 889 frontend, twelve package tests and six
compound product-browser checks pass. Owner-authorized Samba/API deployment
verified snapshot 24daf416d6ac53171de0c88230c087663b782c3f, frontend
029c8b9fe06be5e378d78e5b and 407 runtime files. The existing Playground entry
is loaded and workspace metadata is ready. Computer review intentionally
requires a normal browser session, so the deployment API token cannot prove
that acceptance. WPF Debug/Release exact pairing packets pass 118 executions;
owner saved-pairing and installed visual acceptance remain open in parent TODO.
No pairing/content reset, publication, script assignment, commit or push occurred.

2026-11-05, HA-003/WPF-014 / BACK-130 Advanced and shared carousel follow-through:
Advanced now uses the existing Text/VBML/logical compilers behind an admin-only
read-only responder, with executor/single-flight/current-principal fences.
Its native accessible source editor, bounded history, line/caret adornments,
WPF official examples and shared icons/footer retain the tab-discard contract.
Eighteen actual-browser cases pass at five desktop sizes, including lazy creation and full Preview
bounds/aspect and one undoable Playground apply without publication/Library writes.
Sixteen focused backend cases, fifteen async source-state cases, the lazy-owner test and the packaged
catalog identity projection pass. Canonical bundled marks are shared across
rotation carousels; decorations add no read/authority or portable wire fields.
Final frontend gate: 884 pass. Final socket-denied foundation gate: 1,859 pass,
including executor cancellation retaining its slot until actual drainage and
late worker faults producing no raw loop diagnostics. The initial regression
failed before the fix. Cross-tab browser evidence belongs to the parent TODO.
The parent offline Backend checkpoint passes all twenty packets / 237 executions;
Standard passes five packets / 1,566 after copy-feedback hardening and synthetic
Resume fixture alignment. Installed acceptance remains separate.
One earlier foundation run failed Windows policy replacement (replace, errno13,
native5); isolated/25 repeated checks and both later full runs pass. Numeric-only
replacement attributes improve recurrence evidence; the cause remains unresolved.
No live HA, production credential, device, pairing change, deployment or push.

2026-11-04, HA-003/WPF-014 / BACK-130 Boards-first parity:
Parent TODO owns the full non-AI Library sequence and installed acceptance.
Boards now uses the WPF footer action set, left-aligned Refresh, centered Add,
tight count/divider spacing, constrained long names, 210x70 previews and a larger
viewport-bounded dialog. Existing Settings confirmed-order motion is shared with
the category/carousel projection; native authority invalidation is preserved.
At the Boards checkpoint, all 858 isolated frontend cases, ten browser checks and
six real-browser drag scenarios passed, including
opaque board-only drag visuals, drop styling, cancellation, retained selection,
reduced motion and persisted category moves without sends. The completed image
was sent before advancing to Deleted. The owner excludes mobile use; retain
desktop resizing without phone-specific Library branches. Geometry/images are
in the parent's artifacts/ha-library-parity. The larger foundation run
was stopped before applying subsequent footer steering and is not passing evidence.
No live HA, device publication, deployment, pairing reset, commit or push occurred.

Deleted follow-through separates native recovery flags from denied edit rights,
uses only exact scope/revision deletion attribution, aligns navigation/metadata
and carousel geometry, and disables native bundled Purge per existing policy.
Current focused checks pass 860 frontend and 27 Python cases. All twelve Deleted
browser checks pass, including recovery and reference-free purge receipts.
Rotation layout follow-through is in progress. The owner pins the Library tab
label to "Rotations" in both products. Parent TODO owns completion and sequencing.

Subsequent owner steering replaces routine visible Refresh buttons everywhere
in HA/WPF with automatic entry/change reads, a menu fallback and inline read
Retry. HA Library, live board and Settings now share recovery-refresh.js helpers;
original command/receipt/client owners are retained. Three Library failure/menu,
seven Settings-menu and ten updated Boards browser checks pass. The pinned syntax
and frontend gate passes 865 cases. Four Manage checks pass for History entry,
visible metadata observation, active-owner menus and stopping reads on close.
The eleven Rotations checks pass again with the menu change. Dirty Settings
editors retain drafts; unknown-save recovery still uses the existing owner.
Expanded WPF checks pass 86 connected and 38 presentation/resource cases with
zero analyzer/build warnings/errors; all twelve Deleted browser checks pass
again with the menu change. The full pinned Assistant foundation gate passes
all 1,840 tests with no failures or required skips. Parent TODO owns remaining
Library visual review. This is
source/offline evidence, not installed HA acceptance.

2026-11-04, BACK-123 offline candidate and native-fixture review complete:
All 1,837 pinned offline foundation cases pass, including the 54 focused package/
script/ACK/Playground cases. The explicit working-tree preview candidate contains
496 manifest-hashed files, snapshot d6b619b6dc4233496e6a44daf5e75e8098e54979;
it records no source commit or installed acceptance. CRC, all hashes, exact runtime
source bytes, deterministic rebuild and extracted-component desktop/mobile checks
pass. See the parent artifacts/offline-three/HA-CANDIDATE-REVIEW.md for the ZIP
hash and evidence. The Playground native fixture now uses script.turn_on, checks
ACK-before-start and the nested variables namespace, retaining no-repeat-on-refresh.
It was source/lint checked, not executed on Windows. Supported Linux native tests
and deliberate deployment/live acceptance remain pending under BACK-123/066.
No installation, restart, real script, pairing reset, commit or push occurred.

2026-11-04, source proposal/backlog reconciliation only:
Parent TODO and DYNAMIC_WEATHER_SCENES_REVIEW map VHA-SCRIPT-001 to existing
BACK-123 and future WEATHER/CMD stories to BACK-138–143. No weather, command,
Apple/HomeKit, publish-event or device feature was implemented in this pass.
Script-only source remains prepared but not deployed; the parent's owner has not
checked real WPF pairing. Existing native devices and physical latest-read
connectivity are source-present, so BACK-143 is a parity/lifetime review, not a
second device implementation. BACK-138/139 retain initial platform/provider and
Quiet Hours consent decisions. The desktop proposal's pending P0/migration wording
is superseded by current source evidence and the no-assignments clarification.

2026-11-04, BACK-123 P0 script-only assignment:
Script-only discovery, search and one-per-target selection reuse native entry
options, guarded baselines and the indented Board cards/picker. Physical boards
and Playground reuse the existing ACK/virtual-commit dispatcher. script.turn_on
starts the registry-resolved entity with the existing identity variables without
awaiting its sequence. Start outcomes no longer claim execution completed. Failed,
Quiet Hours/policy-blocked publication never invokes a script; failures stay
separate. The owner confirmed no automation assignments: no migration workflow,
live scan or rewrite is included. Retained old IDs cannot save/execute/convert.
All 855 isolated frontend and 50 focused socket-denied backend tests pass with
pinned lint/format; actual-component desktop/mobile Chrome checks cover script
search, attach, replace/cancel, removal and native entity-info event. The full
offline foundation gate passes all 1,835 tests and source/contract/toolchain checks.
Its initial snapshot rehearsal failure was an existing frontend/icon.png allowlist
omission. Only that exact public path was added, copied presence is asserted and
the full rerun passes; existing icon-byte/source checks remain enforced.
Native Script/origin acceptance is authored for
the separate supported Linux harness, not counted as passing on Windows.
Source is not yet deployed; no live script/board action or content change occurred.
No WPF, new pipeline, publishing-event, device-entity or external-command work was
included. Evidence: artifacts/scripts-only-*.log and parent
artifacts/scripts-only-product-review.log. BACK-066 retains installed acceptance.

2026-11-04, BACK-055/066/130 coordinated navigation/read-admission deployment:
The exact Settings fragment opens VestaHome after workspace hydration. Computer
status precedes gateway status and uses the connected worker gate; failed reads
cannot claim no pending request. Library opening waits for successor reads and
retries only bounded local pre-dispatch busy admission, never server failures or
mutations. All 854 frontend and 67 focused socket-denied backend checks pass.
The earlier 45 Board-card action/state tests remain applicable. Thirteen files
including selected indented Board cards, picker, real state and spacing were
backed up, deployed and verified after restart. Registered frontend revision is
c8e36b921a6f5c91a2608892 and public discovery is ready. No pairing/content reset,
real action selection or publication occurred. Installed native acceptance and
the owner's WPF pairing-check failure remain open. Root deployment evidence:
artifacts/ha-pairing-check-navigation. Earlier next-deployment notes are historical.

2026-11-04, HA-003/BACK-123/130 selected Board cards with indented content:
The owner chose Board cards. Actual card/picker modules now replace the per-board
dropdown form. Content starts beyond the board title text, including unattached
content; linked action name and state align and buttons remain right-aligned.
The popup searches/browses scripts and automations and explicitly attaches,
replaces or clears through the existing frozen baseline/registry save. Closed,
stale or filtered-out selections cannot commit; failures do not replay. Native
HA entity information uses the registry-resolved ID without invoking a service.
The optional closed state metadata distinguishes Enabled/Disabled, Ready/Running
and Unavailable; legacy catalogs do not fabricate enabled state from availability.
All 850 frontend and 45 focused socket-denied backend tests pass. Headless Chrome
checks use the actual components with synthetic transport at desktop/mobile
widths, including attach/remove/cancel, alignment and the native entity event.
Evidence: artifacts/board-cards-*. Source is ready for the next coordinated HA
deployment; no live action, content change, HA restart or installation occurred.


2026-11-04, HA-003/BACK-123/130 next-build Settings spacing and design review:
The shared heading/subtitle gap is halved from 12 to 6 pixels. Home Assistant's
primary-text subtitle is retained in the fixed page header, followed by a divider
and normally indented content. Refresh no longer recreates that subtitle in the
scrolling action form. All 846 pinned offline frontend tests pass. Parent
spec/home-assistant-publish-actions.md owns the requested per-board card/popup
requirements and separate Enabled/Disabled versus availability semantics.
The owner selected Board cards with indented content; the actual implementation
and native state/navigation integration are recorded above. The old picker
remains installed until the coordinated source update is deployed.
Source is ready for the next deployment; HA was not restarted during WPF testing.


2026-11-04, HA-003/BACK-123/130 final Library/header/Playground action update:
The Library admission read drains an existing client request and rechecks the
dialog/session before loading; no write is replayed. The header uses the same
reviewed rendered HA-blue V PNG as the integration card instead of the duplicate
hamburger. Exact image bytes are source-admitted and frontend-versioned.
Home Assistant action settings have standard subtitle margins/indent and a
divider. Playground and paired Playground Assistant accept the same guarded
script/automation selection as physical boards. Actual virtual commits use the
existing post-ACK dispatcher, publisher/rotation metadata and causal-loop guard;
reads never invoke actions, and action failure cannot fail or repeat publication.
All 846 frontend and 84 focused socket-denied backend tests pass with pinned
lint/format/source checks. A real HA Playground-action test is authored in
tests/ha/test_playground.py; its Linux-only gate has not run on Windows.
Ten component files are backed up/deployed/checksummed, and restart/discovery is
verified in parent artifacts/ha-library-header-playground. The earlier five-file
computer-details/version update is in artifacts/ha-computer-details. Parent WPF
Debug/Release pass 18 isolated presentation tests each; portable recovery passes
626 tests. No production publication/action selection or data reset was performed.
Owner native acceptance remains BACK-066, including the saved pending pairing.

2026-11-04, HA-003/BACK-055/081 queued for the next owner-requested deployment:
Computer details use destructive Revoke access, no duplicate Role label and
aligned technical table row headers. Individual role options and overview badges
carry descriptions without a selected-role tooltip overriding hovered options.
Optional bounded app_version metadata is retained at initial approval, independent
of Resume completion and without compatibility or role authority. Legacy intake
remains valid; existing computers report on successful Resume. Deploy this
Assistant extension before the corresponding new Windows intake client. These
source changes are now included in the deployed update above. Evidence:
artifacts/computer-details-frontend.log, computer-version-foundation.log and parent
artifacts/computer-version-*. All 843 frontend, 40 focused socket-denied HA and
654 parent Gateway tests pass; 17 parent WPF Release setup checks pass. The latest
parent presentation packet is finishing before coordinated deployment.
HA Ctrl/Command+A selects all 132 cells only through the focused editor's input
event, without changing draft content; Alt/Shift combinations are not intercepted.
The parent editing contract now makes Ctrl+A common to both editors. Its pinned
HA baseline already permits the HA extension; no imported baseline is hand-edited.

2026-11-04, BACK-055/081 and HA-003 pairing display handoff:
Pending approval now uses a contrasting card with user badge/name above the
computer label and primary approval aligned right. The approved cards end with
a divider before About roles. Optional bounded profile metadata initializes a
new User group atomically with guarded approval; existing profiles and all role
authority remain unchanged. Bound clients may report only their own computer
label, used by normal headings instead of opaque enrollment IDs. Missing names
remain unavailable. Validation/deployment evidence: parent artifacts/pairing-profile-*
and artifacts/ha-pairing-display, sibling artifacts/pairing-card-frontend.log and
pairing-profile-final-focused.log. All 842 frontend, 1823 full foundation and 39
final focused socket-denied tests pass. Eleven component files are backed up,
checksum verified and deployed; restart/discovery HTTP 200 is verified. Parent
WPF passes 12 focused tests per Debug/Release configuration; both binaries are
updated with zero build warnings/errors after owner closure released the DLL
locks. Installed owner acceptance remains BACK-066.

2026-11-04, HA-003/BACK-130 standalone Rotation first use and board setup:
Rotation now explicitly activates the existing targets/executor before metadata
refresh, without a paired desktop or an unconditional schedules read. Its target
catalog/native metadata refresh retains the editor draft. The standalone controller
test removes every enrolled computer and retains the native job/store/executor
with Playground revision zero. The redundant Shared board settings panel and its
enable/refresh actions and unused labels are removed. NativeBoardMetadataSync
derives credential-free metadata from confirmed normal wizard/reconfigure/edit
results, uses fresh server registration candidates and actor-bound profile
receipts, and matches exact physical Board IDs. Unknown results use original
lookup without native-save replay. Existing data, Quiet Hours, preferences and
schedules remain; legacy unshared content stays native. Only changed physical board
metadata is synchronized; default/polling/subscription edits do not overwrite
another shared profile. All 841 frontend and 34
focused socket-denied settings/registration/activation/browser tests pass, with
pinned lint/format/source gates. Evidence: artifacts/board-settings-consolidation-*
logs. Installed normal-browser visual and standalone execution acceptance remain
under the parent BACK-066; these checks publish nothing to live HA or a board.
Seven component files were backed up, deployed and checksum verified; the obsolete
UI module was retired with a backup. HA restarted and discovery returned ready.

2026-11-04, HA-003/BACK-130 Library navigation correction: Boards shows categories
directly, Rotation follows Boards with shared tab treatment, exactly one rotation
section remains open and an empty saved-rotation collection shows direct categories.
Background refresh retains its section. Explicit hidden rules prevent inactive
Rotation/Deleted navigation resurfacing; Deleted rows share category spacing and
the Rotation footer responds to its actual container width. All 835 frontend tests
and 50 focused socket-denied Library/validation tests pass with pinned source,
lint and format checks. Normal browser admission failures now return unauthorized;
dedicated/long-lived API tokens remain excluded from the administrator-reviewer
boundary. A denied API-token probe does not establish the cause of the owner's
browser error. Native standalone and visual acceptance remain under BACK-130/066;
standalone use requires no paired Windows computer. Parent WPF's graceful outage
change passes 653 Gateway and 106 connected cases in both WPF configurations.
All five component files were backed up, deployed and checksum verified. HA
restarted and discovery returned ready. The excluded API-token probe now returns
unauthorized rather than library_unavailable. The additional actual HA dispatcher
regression is authored in tests/ha but was not run on this Windows host.

2026-11-04, HA-003/BACK-130 branding: the integration card's rendered V bit now
has the Home Assistant Blue (#18bcf2) border; WPF keeps orange. The sidebar uses
mdi:alpha-v-box-outline for a stronger silhouette in HA's standard themed slot.
Pinned lint/format/source checks and all 10 validation tests pass. The native
registration expectation is updated, but the Linux-only HA test was not run.
The two component files were backed up, deployed and checksum verified on live
HA. HA restarted and discovery returned ready; browser visual acceptance remains.

2026-11-04, shared Playground follow-through implemented. The common target_current
read refreshes the existing coordinator and retires changed participant/access
proof. Explicit targets_activate performs post-pairing first use without user
fields, retains native Quiet Hours and converts the existing schedule ledger's
target/ownership metadata after fencing/draining the one executor. Job identity,
timing, content, claims and receipt fingerprints/outcomes survive; native jobs
stay Assistant-owned. Repeat activation does not publish or change the executor.
Revocation at commit rolls back; a fresh admitted peer can retry. The complete
pinned foundation gate passes all 1,818 tests with no failures/skips, plus lint
and formatting. Evidence: artifacts/assistant-playground-completion-foundation-gate.log.
Parent's portable Application gate passes 625 tests; the audited WPF connected
selector passes 113 with zero analyzer warnings/errors. Parent TODO owns installed
BACK-066 and future macOS implementation/acceptance; neither is established by
these offline results.
The owner-authorized live Samba deployment is complete: 392 installed component
files match the validated candidate. Windows Copy-Item's disk-full error was
misleading (22,088,843,264 bytes were available); all 366 prior files were restored
and verified before retrying with ordinary byte writes. HA restarted through its
API, returned with VestaHome loaded and reports discovery readiness. Parent
artifacts/ha-playground-candidate owns deployment/backup/checksum evidence. No HA
storage cleanup or production content deletion was required. Real WPF pairing
and installed publish/schedule/recovery acceptance remain under parent BACK-066.

2026-11-04, BACK-054/055 Assistant Playground HA execution slice implemented
offline. Common target capture uses the existing publication receipts and typed
rotation/schedule operations without fake physical profiles or credentials.
The real virtual coordinator retains actual client authority through Current,
configured History and publisher-attribution SQL commit fencing. The native
service identity cannot substitute for caller authorization. Loop-side proof
checks and worker-safe immutable capture/epoch checks preserve role, backup,
retirement and uncertainty safeguards. Existing arbitration and the single HA
executor handle ordinary boards, rotations and scheduled rotations with shared
Quiet Hours. Confirmed slots enter the existing delivery feed; they do not create
duplicate ordinary History rows. New virtual History carries portable target
identity, including while the native target is unavailable. Retained native
records are projected without rewriting them; native target previews use the
same trusted shared identity. Focused actual-coordinator/SQL tests and existing
scheduling/rotation/History families pass. Parent SDK's typed target request and
exact-Resume read application pass the Release analyzer build (zero warnings/errors)
and all 623 admitted portable tests. Final pinned HA gates pass all 1,813 foundation
and 834 frontend tests, with zero failures/skips and lint/format, contracts,
packaging and source checks passing. The action fixture supplies target preflight
and the owned review uses explicit fake physical I/O for its physical profile;
all 5 action and 22 review cases pass without weaker product admission. Evidence:
artifacts/assistant-playground-execution-final-foundation-gate.log,
artifacts/assistant-playground-execution-frontend-gate.log and parent's
artifacts/assistant-playground-execution-application-gate.log. Final text checks pass.
That execution-only slice did not include desktop activation or live deployment.
The later follow-through above owns WPF target/Current projection, pairing
activation and retained HA schedules. Parent TODO owns per-platform installed
acceptance and future macOS application work; offline results do not prove them.

2026-11-04, owner clarified that Playground Assistant is shared across WPF and
macOS clients. Parent spec/assistant-playground.md owns one HA virtual target,
portable identity, Current/History and schedule executor across both platforms.
No platform-specific target clone or virtual publication/scheduling workflow is
required. WPF retains its independent local Playground. Parent BACK-054/055 owns
remaining integration/execution and BACK-066 owns native proof on each platform;
current catalog/.NET decoder tests do not claim macOS delivery or acceptance.
This clarification changes documentation/backlog only.

2026-11-04, BACK-054/055 common connected-target catalog is implemented.
The owned `targets` read projects available physical profiles and the trusted
Assistant descriptor as the same portable ID/name/special-bit shape, preserving
the owner's ordinary-Windows-workflow requirement. HA retains execution adapter
selection, native IDs, endpoints and credentials. Catalog reads create no
configuration/bindings, schedules, Current or History. Seven new regressions
cover read-only behavior, common projection, stable identity, retired targets,
authority loss, injected fields and identity/native collisions; twelve existing
owned-host tests also pass. Parent Application's matching generic decoder passes
the Release analyzer build and all 620 audited portable tests. Pinned HA gates
pass all 1,797 foundation and 834 frontend tests with zero failures/skips, including
lint/format, contracts, packaging and final source checks. Evidence:
artifacts/assistant-playground-target-catalog-foundation-gate.log and
artifacts/assistant-playground-target-catalog-frontend-gate.log; parent's artifacts/
assistant-playground-target-catalog-application.log. Connected execution binding
and Windows shell activation
remain pending; catalog presence does not authorize virtual dispatch or complete
the package. No live deployment, installed acceptance or DPAPI work is claimed.

2026-11-04, BACK-054/055 Assistant Playground identity/naming foundation started.
The reserved virtual UUID is derived from the durable coordinator, not History,
collection, client or native-entry identity. A trusted local descriptor requires
one loaded virtual entry and current installation proof, refusing ambiguous,
closed or restore-held state. It is not advertised as connected target support.
Capabilities/Settings and new native History captures share paired Playground
Assistant naming from persisted approved membership; pending requests alone stay
Playground. Native configuration, published Current and historical names are not
rewritten. Parent TODO owns remaining versioned virtual binding/capability,
Windows projection, publication/scheduling and BACK-066 acceptance. Broader pairing
discovery/approval work remains paused. Pinned gates pass: 1,790 foundation and
834 frontend tests, zero failures/skips, with lint/format, source, contracts and
packaging checks. Eleven new synthetic tests cover stable identity, pairing/holds,
ambiguous/retired native targets and actual Settings/capabilities response bodies.
Evidence: artifacts/assistant-playground-identity-foundation-gate.log and
artifacts/assistant-playground-identity-frontend-gate.log. No live HA, deployment,
device, credential or DPAPI work was performed; Windows runtime is unchanged.

2026-11-04, owner added a shared virtual-target requirement, not yet implemented.
Parent spec/assistant-playground.md is authoritative. HA uses Playground when
standalone; pairing exposes that same target to Windows as Playground Assistant
and uses that paired name in both clients. Windows always retains its independent
Playground. Preserve existing HA Current and schedule identity; no copying over
Windows' workspace, duplicate targets, retargeted local jobs or publication during
pairing. Parent BACK-054/055 owns stable portable identity/capability, pairing and
virtual publication/schedule execution; BACK-130 owns presentation and BACK-066
board-free installed acceptance. Pairing remains paused; this records the new
requirement without claiming it is available in current builds.

2026-11-04, BACK-130 Deleted rotation parity slice implemented offline.
Deleted has separate Boards/Rotations category sections with exactly one open,
shared rail width, Secondary counts, real occurrence carousels and explicit
deleting-actor/date slots. First refresh stages eight definitions; scrolling
fetches missing previews in batches of eight within a 24-record window. Metadata
selection persists beyond that window with pointer modifiers and keyboard
navigation. Multiple selection uses footer trash/restore; purge is cancel-first.
Every captured member is preflighted before writing, and each existing operation
fences collection/policy/generation/revision. Unknown results or authority changes
stop remaining operations without replay. Late reads/errors cannot retire a
reopened view; recovery refresh preserves unrelated drafts and original receipts.
The obsolete Rotation Deleted checkbox/controller is removed. Preview packaging
lists the replacement modules. Source validation recognizes tracked Git deletions
and continues checking recreated paths, covered by a regression test.

Pinned gates pass: 1,779 foundation and 834 frontend tests, zero failures/skips,
with lint/format, source, contracts and preview packaging checks. Evidence:
artifacts/back130-deleted-updated-foundation-gate.log and
artifacts/back130-deleted-final-frontend-gate.log. Frontend/architecture docs and
the parent's native-review cases are updated. No live deployment/restart or
native acceptance is claimed. Parent TODO owns remaining rotation deletion-actor
capture/persistence (absent actors currently remain Unknown author), Board Deleted
scroll-layout parity, source/category presentation edges and native acceptance.
Pairing stays paused; HA AI stays deferred.

2026-11-04, BACK-130 four follow-up slices implemented offline:
1. Save-picker Add shares blank/top-level category creation with the rail.
   Nested cancellation retains parent input; retirement closes every review.
   A committed category remains if Save is cancelled.
2. Drag-to-create uses Board-style eligible/hover feedback, checks scoped drag
   data and revalidates source revision/destination after creation. A failed move
   leaves the empty category; unknown or role-cancelled creation never dispatches
   the dependent write. Expected collection/policy revision options fence prepare
   locally, retaining existing execute fencing and wire schemas.
3. The Library composer rehosts timing/publication/Save into a responsive footer,
   hides inline save fields and shares minimum-two explanations, Add/Remove
   context actions, occurrence shortcuts and empty/preview captions. Color Field
   is refused before reading. An exact native/shared binding projection in local
   HA capabilities links the footer's target with the main picker/BoardSession.
   Cached live pixels/initial/name and a status dot need no new subscription,
   polling, endpoints or credentials; retired/wrong-session captures clear.
4. Rotation/History/Schedule/Deleted-board name/date stacks share one component.
   Schedule metadata chips wrap outside identity columns; History kind text stays
   outside date text. Rotation timing captions are shared by Schedule/History.
   Existing actor, lifecycle, permission and receipt owners are unchanged.

Both pinned gates pass: 1,778 foundation and 816 frontend tests, zero failures or
skips, with lint/format, contracts and product packaging passing. Final text and
scoped whitespace checks pass. Evidence:
artifacts/back130-four-slices-final-foundation-gate.log and
artifacts/back130-four-slices-final-frontend-gate.log. Owning docs/specification
and the parent's native-review checklist are updated. No live deployment/restart
or native acceptance is claimed. Parent TODO owns remaining Deleted rotation
category/carousel/multi-selection/lifecycle work, source/category presentation
edges and native composition acceptance. Pairing stays paused; HA AI deferred.

2026-11-04, BACK-130 local rotation category ordering is implemented offline.
Settings and the Library rail share an identity-only, collection-scoped browser
preference and insertion semantics, also used by Board Settings. Alt+Up/Down
provides keyboard ordering. All/default stay fixed; parentage, captures, selected
record/category, draft values and pending receipts remain unchanged. The loaded
Library rail and picker update immediately from Settings. Reload restores order;
renames retain positions, removed IDs are ignored and new categories append.
Unavailable storage retains the session's choice with explicit attention; routine
success is quiet. Bounded preference restoration admits UUIDs only.

Fresh collection/authority/generation and local-order revision checks fence every
reorder; Library checks source revision/parent and editor epoch as well. Stale or
foreign drags and close/collapse/denied-policy callbacks cannot persist a new
order. Hover never reads protected payload data. No backend mutation/publication
is issued. Shared insertion helpers and indexed rail binding preserve clarity
and avoid quadratic category scans. Product preview admission and owning docs
are updated. Parent TODO owns the remaining Save-modal add/drag-to-create,
Library composition and Schedule/History/Deleted parity slices.

Both pinned gates pass: 1,776 foundation and 793 frontend tests, zero failures or
skips, with lint/format, contracts and product packaging passing. Evidence is in
artifacts/back130-order-foundation-gate.log and
artifacts/back130-order-final-frontend-gate.log. No deployment/restart or native
visual/focus acceptance is claimed. Pairing remains paused; HA AI stays deferred.

2026-11-04, BACK-130 application Settings category slice is implemented locally.
Boards/Rotations keep exactly one section open and reuse the same inline row
owner. Counts, indentation, divider/spacing, Primary Add and Cancel/Save action
slots follow WPF. Outside clicks, Escape and switching sections cancel idle
edits. Footer controls retain section ownership after rehosting, with Refresh
at the lower left. Successful ordinary actions add no success message.

Rotation metadata is collection/policy/generation-checked and uses the existing
guarded writer for add/rename/removal. Renaming preserves parent/revision; the
default root remains protected. Both category types reread counts before deletion,
skip confirmation for empty categories and use a common Accent-title/Primary-help
modal for populated ones, with 35px button insets. Obsolete inline Board removal
markup/style is removed. Unknown operations retain receipts without replay;
detached rows and retired operation cleanup cannot alter a reopened context.
The private-preview allowlist contains the new product modules.

Both pinned gates pass: 1,776 foundation tests and 778 frontend tests, zero
failures/skips, with lint/format, source, contracts and product packaging passing.
Final source-text/whitespace checks pass. Evidence is in
artifacts/back130-settings-complete-foundation-gate.log and
artifacts/back130-settings-final-verified-frontend-gate.log.
docs/SETTINGS.md owns behavior; the parent visual-review checklist owns native
review cases. No live deployment/restart or native acceptance is claimed. Parent
TODO owns remaining local rotation ordering, Save-modal add/drag-to-create and
Library composition work. Pairing remains paused; HA AI remains deferred.

2026-11-03, BACK-130 refresh/draft-retention slice is implemented offline.
Collection/policy proof brackets metadata reads. Content-generation changes now
trigger read-only revalidation while preserving draft pixels/order, timing, name
and valid category choices. Draft, source and browse previews are hidden/cleared
before proof; source identities retained in dirty baselines are checked too, via
the existing presentation:true reader. Private/unavailable sources, changed
authority and unconfirmed validation still retire cached content. Inactive drafts
and explicit refresh follow the same rules. Changed public originals retain
edits without retaining stale overwrite bindings. The loaded editor stores only
original identity/revision/category metadata, not another definition payload.

Refresh keeps original receipts and sends no write/publication. Operation-owner,
epoch and admission checks reject old read/cleanup callbacks after reset/reopen
and authority retirement while an action drains a policy read. Scope proof is
retired at close/reset; source thumbnails and hover/inline previews cannot remain
visible during validation. Routine refresh uses Secondary loading feedback and
no success message. Known committed category moves only advance their confirmed
record reference, preserving the editable draft.

The pinned gates pass all 1,776 foundation and 765 frontend tests, zero failures
or skips. Lint/format/source/contracts/product packaging pass. Evidence is in
artifacts/back130-refresh-foundation-gate.log and
artifacts/back130-refresh-frontend-gate.log. No deployment, restart, device access
or native visual/focus acceptance is claimed. Parent TODO owns the remaining
Settings/category/composition slices. Pairing stays paused and HA AI deferred.

2026-11-03, BACK-130 second Library parity slice is implemented offline. Saved
rotation rows use reusable record-row.js headers and actual shared carousels,
with bounded eight-record preview pages, date-only subtext, top-right trash/pencil
actions and single selection across pointer modifiers, keyboard and carousels.
Selected-row Publish/Schedule copy the saved definition/name through existing
owners; the editable draft stays separate and the shared target selector returns
to its exact composer position. Original-outcome review remains available.

RotationCategories reuses Boards' inline editor and context menu, adds fresh
top-level naming, current-count deletion review/empty removal and scoped
drag-to-category. Moves retain content/tags/privacy, validate exact revisions and
collection generation, and adopt the destination only after commit. A local
expectedGeneration option fences the existing writer's prepare without a wire or
schema change. Section collapse/outside pointer cancel idle edits, shared action
families and row/field/preview spacing are applied, and permanent category form
fields were removed. Shared occurrence captions now include ordinal, transition,
step and delay, with correct History page offsets.

The pinned gates pass all 1,776 foundation and 745 frontend tests, zero failures
or skips. Lint/format/source/contracts/product packaging pass. Evidence is in
artifacts/back130-rows-foundation-gate.log and back130-rows-frontend-gate.log.
No deployment, restart, device access or native visual/focus acceptance is claimed.
Parent TODO owns sequencing. Next is BACK-130's content-refresh versus authority
retirement distinction: the current policy watcher invalidates the rotation draft
on generation changes. Preserve ordinary drafts only after current policy/source
visibility validation; private authority loss must still retire captures.
Application Settings/category ordering/Save-modal add/drag-to-create and final
composition remain open. Pairing stays paused and HA AI deferred.

2026-11-03, owner resumed HA functionality and visual parity under parent
HA-003/WPF-014 and BACK-130, with current WPF as the baseline. BACK-055 pairing
is owner-paused and incomplete; HA AI remains deferred. Parent TODO owns the
ordered Library, Schedule, History/Deleted and cross-surface work slices.
Button families, text roles, indentation, margins, dividers and alignment are
part of each slice, with HA-native responsive sizing and theme retained.

BACK-130 first slice implements browse-only rotation selection, explicit pencil/
double-click Edit and changed-draft cancel/save/overwrite decisions. Save uses
a fresh blank-name modal, scoped case-insensitive collision review, captured
revision/category and existing guarded writer. Cancelled/failed/uncertain saving
cannot load the destination; stale/deleted/inaccessible point reads retain the
draft. Confirmed saving uses transient button feedback rather than a status toast.
Shared semantic actions, Accent headings, indented Primary help/fields and
right-aligned action rows apply to the new modals. All Rotations includes every
folder; empty folders remain visible with separate right-aligned Secondary counts.
Collision review reuses the actual carousel with a current authorized point read.
The complete pinned gates pass 1,776 foundation and 717 frontend tests with zero
failures/skips; lint/format/source and imported contracts pass. Evidence is in
artifacts/back130-foundation-gate.log and back130-frontend-gate.log. The broader
run exposed linked-group saver/deleter metadata loss on private-board reads:
canonical owner resolution now matches normal admission and archive/link equality
tests pass. Source validation admits only the existing branding PNG's exact
path/hash; snapshot rehearsal admits its exact path. Escape DOM fixtures and
synthetic framing fixtures use the established event/socket-denied loop seams.
No pairing runtime change, deployment, restart or device publication was made.
Installed visual/focus acceptance is not claimed. Remaining Rotation browser
row/carousel/category work and Schedule/History/Deleted parity stay open.

2026-11-03, BACK-054/055 connected-v2 read-only stdio proof is implemented in
our existing gateway_interop_peer, through gateway_interop_connected.setup. It
drains the legacy Library owner, initializes and validates private connected SQL,
seeds synthetic role-bound content and attaches the normal retained host. The
actual .NET OwnedLibraryDownload/request owners read Python gateway dispatch;
checks cover independent board/rotation tags, private visibility, any/all paging,
distinct tags, unchanged generations and terminal wrong-query cursor refusal.
No connected content mutation is sent by the client. The child denies sockets;
setup alone still refuses an unresumed client. One peer-control regression was
added; all four peer tests and the complete pinned, socket-denied 1,755-case
foundation gate pass (310.257 seconds, zero failures/skips). Ruff/source/contracts
pass. The Windows wrapper's fourteen pairing prerequisites and one actual stdio
scenario pass with zero final Release build warnings/errors. Evidence is in the
Windows artifacts eng005-connected-metadata-interop.log and
eng005-connected-peer-foundation.log. Initial fixture setup omitted parent-directory
creation/startup validation; those were corrected rather than relaxing storage
admission. The general legacy interop route stays blocked; only separately
selected provisioning or connected-read scenarios are admitted. This is not HA
runtime, installed transport/authentication, mutation/recovery or device evidence.
All changes remain local; hosted f60691e is still the older nineteen-job green
baseline. UX/Rotation parity remains paused, no commits/pushes or deployment.

2026-11-03, ENG-005/009 offline reliability investigations: the historical
enrollment and native-attribution journal failures remain causally unresolved.
New bounded in-memory probes preserve numeric causes through worker redaction
without retaining private exception content. Deterministic enrollment cases
cover pre-replacement failure, replacement committed before lost acknowledgement,
and precommit authority loss; none automatically grants a token or replays a
write. Journal source review found and fixed a distinct descriptor leak on failed
stream construction in read, prepare and completion. Real temporary-file tests
verify descriptor closure, exact retained bytes and staging cleanup; the original
actor/idempotent explicit recovery checks remain. Forty-six focused cases and
sixty observed repetitions pass with sockets denied. The complete pinned offline
gate passes all 1,754 cases in 334.353 seconds, with zero failures/skips;
lint/format/source/contracts pass. Evidence is retained under artifacts in
eng005-offline-storage-focused.log, eng005-storage-observed-repetitions.log and
eng005-offline-storage-foundation.log. Historical causes remain open; these are
bounded investigation/diagnostic results, not a claimed fix for the old failures.
No user UX, live HA/device, native protector or new CI claim is included.

BACK-066 checkpoint evidence: published f60691e / run 41594418133 completed
all 19 required jobs successfully (1,746 foundation plus scale per OS, 697
frontend per OS, 294 native, seven HTTP and 168 Chromium/Firefox browser cases).
The local reliability changes above are subsequent uncommitted work; that green
run does not validate these newer inputs. UX review and Rotation parity stay paused.

2026-11-03, BACK-066 final Library wording: 923edd0 / run 41593716642
passes Chromium Workspace in full and advances Library through lost-reply
close/reopen/reconciliation and all five Undo operations to its final stale-row
case. Reconcile that alert with the existing board-specific message; keep the
disabled destructive/load actions, blank preview and explicit refresh assertions.
Final complete engine/OS acceptance remains required. UX review and Rotation
parity remain paused.

2026-11-03, BACK-066 later Library/workspace cases: 9dc50c0 / run
41592961573 passes overwrite capture, completion and reload, plus native
keyboard traversal. Library reaches lost-reply recovery: use native Escape to
close its settled modal while the unresolved outcome hides Cancel; reopen,
reconcile and the single-execute assertion remain required. Workspace scopes
the Playground now selector away from Rotation's Publish control. Ten other
browser partitions pass again; the final exhaustive matrix is still required.
UX review and Rotation parity remain paused.

2026-11-03, BACK-066 editor/reload readiness follow-up: ecc23fc / run
41591943911 passes all ten closed browser partitions again. Workspace reaches
native sequential focus: Guide and Copy Live are now included in both forward
and reverse traversal. Library overwrite/load now explicitly homes the retained
caret, verifies the new rendered/captured payload and waits for review closure
and the actual Save owner to become idle before reload. The original new-payload
reload assertion remains; no storage behavior or deadline is changed. Final
Library/workspace and complete Windows acceptance remain required. UX review
and Rotation parity stay paused.

2026-11-03, BACK-066 catalog closure: c8b2138 / run 41591260728 passes the
full catalog Library module on Chromium and Firefox, including prepared reviews,
patterns, mixed-purge refusal, authorized purge/recovery and reload. Playground,
Themes, Templates and Library navigation also pass both engines: ten of fourteen
browser partitions. Remaining Library/workspace cases reached a category locator
whose accessible count changes during drag and the removed Live name carrier
colliding with Rotation's name input. Browser-only follow-up retains category
identity while asserting the changed count and reads the visible selected target
option. Final complete source and Windows acceptance remain required; UX review
and Rotation parity stay paused.

2026-11-03, BACK-066 later asynchronous checks: ed0ffa7 / run 41590576085
reaches current diagnostics, category drag/reload and the mixed-purge refusal.
The browser follow-up waits on the actual reordered options before navigation,
uses the current lowercase refresh action and proves refusal preserves the prior
committed receipt exactly while creating no new token or content generation.
No pending original is cleared and no authority failure is replayed. Earlier
Playground/theme/Templates/navigation closure remains verified; final full-matrix
acceptance is still required. UX review and Rotation parity stay paused.

2026-11-03, BACK-066 protected-category/bulk-recovery follow-up: c8ef273 / run
41589729447 passes runtime/HTTP, both frontend jobs and both Playground/theme/
Templates/navigation modules. Later Library recovery now uses visible categories;
Settings asserts protected Saved editing is omitted. The bulk-purge case obtains
the required role-bound bundled-delete review, then proves a mixed purge involving
an immutable original is refused without a token or generation change. It retains
cancel/confirm/reload proof for two authorized saved boards and preserves the
unselected original/other deleted board. This follows existing connected access
rules; no server right, timeout, skip or native assertion is weakened. Full current
matrix acceptance remains pending; UX review and Rotation parity stay paused.

2026-11-03, BACK-066 Playground closure: 9eb2187 / run 41589127414 passes
the full Playground module in Chromium and Firefox, plus runtime/HTTP, frontend
on both OSes, Templates/Library navigation in both engines and Chromium Themes
at this checkpoint. The three remaining browser families reached later cases:
Library/catalog expect a removed period in the shared category-collision text,
and workspace expects add category instead of the current modal's add action.
Browser-only corrections retain exact text/action checks. Full matrix and final
Windows acceptance remain required; UX review and Rotation parity stay paused.

2026-11-03, BACK-066 later workspace/category follow-up: 9b1b077 / run
41588380801 reaches current settings and category-removal controls. The retained
native row-height assertion exposed 44px input plus 10px vertical padding; the
editor now retains its 44px border box, with no relaxed geometry tolerance.
Later browser cases use the visible board editor/color buttons/startup star,
nested cancel/Escape and reload, target-named category actions, actual diagnostic
ready state, fixed product colors under foreign host tokens, Live board target
semantics and the existing 25ms tuning increment. Save/cancel, focus, contrast,
physical finish and no-publish checks remain. No deferred UX or Rotation parity
is enabled; complete hosted acceptance remains pending.

2026-11-03, BACK-066 current-label follow-up: 8dcf325 / run 41587732975 gets
through Undo window/focus, actual first animation flap and later workspace recovery.
Remaining stopped cases expect retired 320px Save width, title-case menu names,
Boards settings tab, old status text and unscoped strategy inputs. Browser-only
reconciliation uses existing 420px Save width, lowercase edit/delete, Vestaboards,
save-check feedback, current Shared Quiet Hours content and Playground strategy
owners. No production label/layout or feature changes are needed. Frontend at
the published checkpoint passes 697; pinned lint/format/source gates remain
required. Full browser acceptance and the Windows foundation check are pending;
UX review and Rotation parity remain paused.

2026-11-03, BACK-066 carousel/menu follow-up: 7509443 / run 41586906948 passes
legacy History admission, unlinked bundled restore and later Deleted cases.
Further failures exposed Undo leaving a restored card outside the rendered window,
queued pre-opening scroll dismissing category menus, a duplicate Schedule locator
and a virtual-clock test still assuming fixed 18ms flaps. Scoped fixes reveal
the restored card within the admitted four-card page, ignore unchanged queued
scroll while retaining real-scroll dismissal, scope Playground publication controls
and advance the synthetic clock by the actual player delay. Native focus, one
mutation, generation checks and timed animation assertions remain. Full current
matrix acceptance is still pending; UX review and Rotation parity remain paused.

2026-11-03, BACK-066 capability/restore follow-up: bf0676f / run 41585634096
gets through overwrite/reload/recovery and the legacy History upgrade fixture.
Workspace then exposed a v2 policy request against a legacy store; History now
checks advertised capability with late-reply fences and no connected downgrade.
Bundled restore preflight no longer demands Overwrite rights for a hidden original
without an active replacement: admitted detail and any retired link are checked,
while live replacement review and all server mutation authority remain unchanged.
Regressions cover legacy/connected routing, retirement and restore preflight.
Undo assertions use restored rows/focus and current blank status; transition
locators scope the Playground controls. Full current CI acceptance remains pending;
UX review/Rotation parity remain paused and no live HA/device access is involved.
Final local frontend passes 695 with lint/format/source/contracts. The bf0676f
Windows foundation run passed 1,745 of 1,746 tests; its inherited slow-first-provider
startup case timed out before provider entry at the unchanged two-second bound.
The exact case passes three local socket-denied repetitions. No deadline, retry,
skip or assertion change is made; the next complete matrix retains that check.

2026-11-03, BACK-066 retained browser audit: 73320f5 / run 41584120311 gets
past overwrite and History focus checks. Later cases exposed legacy fixture
entries still using v3 DDL while claiming v1, uppercase overwrite text, an
ambiguous purge paragraph and expectations of removed Saved-row editors/menu
commands. Browser-only follow-up uses current Boards context Edit, category
drag/drop, bounded carousel End and actual shared recovery copy; invalidated
previews must contain only the 132 blank logical cells. Counts, selection,
reload/recovery, no-publish, focus and no-replay assertions remain. Exact authored
History fixture passes socket-denied v1 admission and explicit v3 upgrade with
the same store identity. Pinned lint/format/source checks pass; no production
storage or feature exposure changes. Full hosted acceptance remains pending.

2026-11-03, BACK-066 focus/recovery follow-up: 78523ac / run 41582749396
passes runtime/HTTP, foundation/scale and frontend on both OSes and all six
Templates/theme/Library-navigation browser partitions. Remaining four browser
families reached later cases: overwrite
focus was stolen by the parent name error, History focused disabled Refresh,
purge/End paging assertions retained obsolete expectations, and Firefox exposed
preview padding beyond declared width. Scoped fixes retain native focus/bounds,
exact recovery selection/count and four-card read checks. Local frontend passes
692 with lint/format/source/contracts. Windows completed successfully before
publishing this follow-up. Full current matrix acceptance remains required;
UX review and Rotation parity stay paused.

2026-11-03, BACK-066 hosted follow-up: checkpoint 548a7e0 / run 41581883064
passes Linux foundation/scale, frontend on both operating systems, isolated HA
runtime/HTTP, and Templates/Library navigation in both browser engines. Remaining
browser failures exposed obsolete Saved navigation, a bundled-name collision in
an ordinary save fixture, hidden single-selection History bulk controls, stale
instance-based repository spies, and error text contrast of 4.449:1. Follow-up
keeps the 4.5:1 gate, corrects the shared error token, observes re-admitted
repository reads and fault injection, and uses visible category/row controls.
Pinned local frontend still passes 691; lint/format/source/contracts pass.
The full hosted matrix remains required; UX review and Rotation parity stay paused.

2026-11-03, BACK-066 resumed checkpoint: local foundation passes 1,746 and
frontend passes 691, with no failures/skips and pinned lint/format/source checks.
All six retained browser families have causal code/assertion fixes ready for the
fourteen-partition matrix: fail-closed category generations, purge warnings,
History selection, save-button/dialog selectors, deferred starter exposure with
retained admin-carrier data, and fixed semantic/brand theme invariants. No deferred
feature or Rotation parity is enabled. The old Windows foundation/scale retry
passes at 7a58f1c; updated browser/runtime acceptance is still pending. Publish
the reviewed cohesive checkpoint under the owner's earlier CI approval; the
existing draft PR triggers its workflow. Main WPF UX changes stay local/paused.

2026-11-02: Owner resumed BACK-066 CI reconciliation and paused WPF UX review;
Rotation UX parity remains deferred under BACK-130. The cancelled Windows
foundation job in run 41557997944 is retried at its original source. Local
reconciliation fixes fail-closed category/count invalidation after a rejected
refresh and aligns browser save/purge/History assertions with existing controls.
No new Rotation UX or live HA/device access is authorized by this scope change.
The earlier CI commit/push approval applies to the resumed HA checkpoint; paused
WPF UX remains local. Main TODO owns current evidence and remaining browser families.

2026-11-02, latest BACK-117/118 follow-through: Saved navigation is removed;
retained links and saved content use Boards/categories. Rotation content updates
archive the previous definition in the same SQL/receipt transaction, preserving
metadata and replay safety. Local socket-denied foundation passes 1,746 and the
final frontend collection passes 690, without skips/failures. Imported Rotation
contract checks, lint/source/format policy and ten browser-policy tests pass.
Browser coverage now uses fourteen required engine/module partitions including
library_navigation; obsolete Saved-only row cases are retired and retained flows
use visible Boards categories/carousels. No hosted browser run or CI resumption
is claimed. Earlier browser failures remain BACK-066; main TODO owns priority
and WPF evidence. HA Rotation UX parity stays deferred under BACK-130. No live HA,
device, deployment, commit or push.

2026-11-02: Owner paused CI after code 7a58f1c / run 41557997944 and resumed WPF
Rotation review in the main repository. Do not trigger new CI while paused. Local
foundation passes 1,745; hosted native 294, HTTP seven, frontend 688 per OS and
Linux foundation/scale pass. The twelve exhaustive browser partitions retain
failures; later cases in failed partitions remain unverified. Windows foundation
was cancelled on pause. Native v2 definitive rollback now shares the existing
legacy classifier; uncertainty remains retained without replay. Browser fixture
ownership is explicitly drained before upstream teardown. Main TODO BACK-066
owns remaining category-generation, publication/History and deferred Templates/
theme expectation reconciliation. HA Rotation UX parity remains deferred; no
live HA/device, deployment, merge or release. Result notes are local-only while
CI is paused; already-pushed code and completed hosted evidence remain intact.

2026-11-02: BACK-066/HA-003 native/backend reconciliation is complete offline.
Final source 88583f3 / hosted run 41546299446 passes 293 native HA and seven HTTP
frontend tests. Local foundation passes 1,742; hosted foundation/scale and frontend
jobs pass on both Linux and Windows. The measured Windows 20-minute job budget
is sufficient; individual test deadlines are unchanged. Native Current
uses existing Assistant authority and atomic Current/History rollback; endpoint
race checking, explicit failed-worker recovery and single-worker removal cleanup
preserve original attribution and unconditional schedule cancellation. Existing
config-flow creation remains the sole creator-receipt owner. Actual late ACKs
stay acknowledged; uncertain delivery never replays. Full browser acceptance is
still open: its first Library case uses an obsolete category selector; timeout
teardown has also reported incomplete Library shutdown, cause unresolved. Next
three: current browser fixtures/role-bound seeding (1–2 days), timeout/disconnect
ownership diagnosis (0.5–1 day), then dependent multi-engine checks (1–2 days).
Main TODO owns priorities and workbook. No live HA/device/owner credentials;
paused Rotation UX and release/merge/deployment gates remain unchanged.

2026-11-02: Draft PR #1 / review/backend-readiness-2026-11-02 provides disposable
Linux HA CI. Initial run 41540533481 at 8e96dbd has 224 runtime tests passing,
64 failing and six setup errors; downstream HTTP/browser checks did not execute.
Frontend checks pass 686 cases on both operating systems; Linux foundation passes
1,737 and its synthetic scale gate. Windows foundation exceeded the ten-minute
job budget and was cancelled before scale; it is not a pass. Diagnose execution
cost/job sizing separately from test deadlines. Parent BACK-066/HA-003 owns three
ready offline slices: verified fixture drift; Playground storage/native authority;
publication cancellation/ACK/shutdown. Failures include confirmed stale expectations
and unresolved behavior; do not weaken assertions, warning/no-skip or isolation
gates to make CI pass. No live owner HA, device or credentials are needed.

2026-11-02: Owner authorized a checkpoint review branch and CI for the accumulated
backend/rotation/metadata/LAN work. Existing unpublished history is preserved;
candidate/history credential-marker checks report no findings and local ignored
configuration/artifacts are excluded. Pinned offline evidence is 1,737 foundation
tests plus 686 frontend tests; imported contract, lint and format checks pass.
The existing Linux HA/runtime/browser CI uses disposable fixtures, never the
owner's live HA or physical board. Hosted results are pending. Parent ENG-005/
HA-003 owns final acceptance; no merge, release or deployment is authorized.

2026-11-01: The authorized policy/retention/portable-host pass adds fixed-stage
numeric policy I/O diagnostics, closes failed-stream descriptors and preserves
primary failures across temporary cleanup. Permission-fault replacement remains
fail-closed with one attempt. Original intermittent errno-13 cause is unresolved.
Target leases preserve holders/waiters and release idle keys; durable identities
remain stored. Parent VestaHome TODO owns measurements, tests and the refreshed
Excel backlog; hardening-full.log retains the full offline gate evidence.

2026-11-01: The authorized workflow/reuse/portability follow-through fixes late
rotation-to-schedule draft installation and shares integer input presentation
across rotation, transition and Settings callers. Parent VestaHome TODO owns
scope, validation and the refreshed workbook. Preserve followthrough-full.log:
one revoked-computer replacement failed with OS errno 13/library_unavailable.
Three exact diagnostic cases and the instrumented full gate pass; that does not
establish its cause. Keep followthrough-storage-diagnostic.log and
followthrough-instrumented-full.log; no timeout/assertion/admission was relaxed.

2026-11-01: BACK-123 offline publish actions are implemented through the normal
coordinator ACK owner, per-target native options, registry discovery and Settings
UI. The native action-publication bridge preserves admission and suppresses
causal follow-up actions. Parent VestaHome TODO owns final evidence, remaining
acceptance and the Excel inventory; installed HA and physical-board behavior
are not claimed by the offline gate.

2026-11-01: The next offline pass expands fixed safe worker-failure categories
and verifies that an injected retained-worker fault is observed and closes
admission. Further exact restore/reapproval repetitions do not reproduce the old
failure. Its cause remains unresolved and awaits recurrence evidence; do not
recommend unchanged reruns as a fix. The parent TODO owns all final native/HA/
frontend evidence, remaining slices and the refreshed Excel snapshot.

2026-11-01: The subsequent ten-item offline pass adds shared saved-metadata/query
vectors, explicit timestamp/identity/type admission and safe unexpected-worker
diagnostics. The parent VestaHome TODO owns complete validation evidence and
remaining work; the original intermittent restore/approval cause remains open.
Passing reruns do not diagnose it. No installed HA or physical board is claimed.

2026-11-01: The authorized six offline review/follow-through passes add actual
rotation lifecycle/folder consumers, clear stale private management state and
index category navigation. The parent TODO owns the 114 focused native / 675
frontend / 1,666 full-gate evidence, measured scale results and the unresolved
first-run synthetic restore/approval storage error. Thirty isolated diagnostic
repetitions and an instrumented unchanged full gate pass; that does not identify
the original cause. Preserve six-pass-ha-full.log, six-pass-restore-diagnostic.log
and six-pass-ha-diagnostic-full.log. No assertion, deadline or role check was
weakened. Installed HA and physical-device acceptance remain separate.

2026-11-01: The four-pass rotation finish fixes normal execution composition,
standalone native identity first use and later gateway identity retention,
pre-admission duplicate operations, shared frontend controls/navigation and
actual source-drag/reorder behavior. Runtime/private-source races, lifecycle,
schedule capture and fake-provider browser publication use production owners.
The parent repository TODO.md owns final gate evidence and remaining functional
parity/installed acceptance; these changes do not claim live-device completion.

2026-11-01: The authorized BACK-119/120/121 follow-up implements mixed History
ordering/visibility, bounded acknowledged-run pages (also in connected WPF),
generation-fenced pending-source retirement, initial target-wait admission and
metadata-only restart hold discovery. Normal capture stores and run evidence
retain their owners; controller deletion never grants clients mutation rights.
Source retirement shares the existing Missed retention rule at full capacity.
Mixed list SQL projects metadata without decoding complete run definitions.
Parent repository TODO.md owns final evidence, remaining acceptance and the next
three priorities; do not duplicate backlog state here. Offline implementation
does not close installed HA/HACS/device or native desktop acceptance.

2026-11-01: BACK-119/120 typed private rotation scheduling and BACK-120/111
Library editor/acknowledged-run History increments are implemented. Scheduling
borrows the existing ledger, journal, clock and authority; sources are rechecked
before commit. Native HA schedules use the fixed Assistant identity, never a
linked user's identity. The actual browser review verified source capture,
save/reload and the shared Schedule editor with timing and carousel, and fixed
clipping, thumbnail sizing, selector collisions and post-save source retirement.
Parent TODO owns current totals and remaining unified History ordering/retention,
large-run paging, pending schedule membership, category paging and native/installed
acceptance. Evidence is in rotation-scheduling-final-validation.log and
rotation-frontend-validation.log beneath artifacts; the private review was stopped.

Previous execution checkpoint (2026-10-31):

BACK-119/120/121 execution increment: the actual connected host now borrows the
Library worker, existing scheduler clock and current server authority/native
bindings. All publishers share target arbitration; independent targets progress
without waiting for another board's transition, with parent-owned child drains.
Source retirement, bounded execution payload archival, permanent originals and
revision-bound acknowledgement use the same store owner. The previous full
pinned socket-denied gate now passes 1,622 cases with no failures or skips,
including independent-target execution, fixed Assistant identity and the actual
prepare/execute/original/acknowledge carrier. This
does not complete the parent four-slice pass. Executable connected
schedule carriers, actual frontend/History consumers and pending
schedule source pruning remain open in the parent TODO. Existing metadata
capability must not be reported as execution support.

The separately negotiated immediate rotation publication backend now passes
eleven actual carrier cases and three independently imported shared-vector cases.
It reuses existing authority/Quiet Hours review and durable run originals;
legacy permits cannot consume rotation requests. Current native carrier writer/
capability checks pass three shared-vector tests. Native application/service/UI
activation now passes twenty-four publication-owner/view cases, including a
connection-change guard during uncertainty review. Connected
scheduling remains open and is explicitly false; parent TODO owns the remaining
frontend, History and cross-platform acceptance work.

BACK-122/120/103 metadata transport increment is verified offline: separate
format-two owned merge preserves board/rotation tags, remaps source/category
origins, retains privacy and retirement identities, reuses canonical origins
without overwriting newer shared edits, and never publishes. Metadata capabilities
advertise saved definitions; this does not activate rotation playback. The full
pinned socket-denied gate passes 1,584 tests with no failures/skips. Parent TODO.md
owns sequencing, the remaining native/carrier size-bound review and bounded
original retention. Rotation frontend/runtime and installed HA remain separate.

Board rotations are authorized under parent BACK-114–121. The independent domain
and shared timing/deletion vectors are the initial BACK-115 foundation. Reusable
frontend components, editor/navigation, owned persistence/deletion transactions,
execution/connected capabilities and History/Schedule are subsequent slices, not
enabled by this domain addition. Parent TODO.md owns priorities and findings.

BACK-111 bounded ownership extraction and post-extraction review are complete.
The review corrected retained private confirmation captures on close/reset;
client originals remain independent. All 647 frontend cases pass, including
500 repeated actual-panel retirement cycles. FRONTEND.md records the final
owner/callback/retirement matrix. Parent TODO owns final full-gate totals and
remaining priorities; installed-browser/native acceptance remains BACK-066.

BACK-111 drag/recovery increments: LibraryDrag owns the installed gesture,
source, image cleanup and marks; cleanup retires state before external callbacks.
LibraryRecovery owns confirmation captures, bulk/single recovery commands,
undo validation and original-result refresh. Existing panel callback/focus seams
and the client's retained originals remain. Both modules are packaged. All 645
frontend cases pass, including stale gesture and failing-cleanup regressions.
Parent TODO owns the final offline gate evidence and priorities. Native browser
and installed acceptance remain separate; backend/wire contracts are unchanged.

BACK-111 navigation/rail increment: LibraryNavigation owns bounded paging,
carousel commands and deferred page selection. LibraryCategoryRail owns retained
category DOM and fenced callbacks. Old page/view, detached or disabled callbacks
cannot navigate; row identity and current handlers remain stable. Both actual
modules are packaged, and all 643 frontend cases pass. Parent TODO owns final
offline evidence, next priorities and remaining drag/recovery scope. Native
browser focus/rendering and installed HA acceptance remain separate.

BACK-111 nested-modal increment: LibraryDialogLifecycle now owns common modal
opening/retirement, busy dismissal, clearing and focus return. Domain references,
operation epochs, parent relationships and original-outcome commands remain with
the panel. Six regressions cover duplicate/late close, nested draft preservation,
suppressed focus, busy dismissal and failed presentation. Parent TODO owns current
validation counts, remaining paging/rail/controller scope and next priorities.
No backend, protocol pin, runtime dependency or installed acceptance changes.

BACK-111 inline-row increment: LibraryInlineEditors and
LibrarySelectionContinuation now own draft/input/DOM retirement and exact
selection continuations. Retired callbacks cannot act on replacement drafts;
closed drafts clear their fields. Existing fresh-read/original recovery and
nested Add category behavior remain. Parent TODO owns validation totals,
remaining nested-dialog scope and the next three priorities. This changes no
backend, imported contract, dependency or installed-runtime acceptance.

BACK-111 context-menu increment: LibraryContextMenu now owns transient menu
presentation, focus return, keyboard/dismissal and resize cleanup. The panel
retains fresh point/generation admission, selection and durable action owners.
Two focused regressions cover stale detached buttons/resize callbacks after
replacement and presentation-failure cleanup. All frontend cases pass; parent
TODO owns current counts, remaining scope and the next three prioritized slices.
No backend, protocol/imported contract, dependency or installed-HA change is
implied. Native focus/rendering acceptance remains separate.

## Current reconciliation — 2026-10-30

2026-10-31 follow-through: BACK-112's native coordinator owner passes eight
injected lifetime cases; the next BACK-111 hover ownership increment passes all
629 frontend cases. The complete pinned offline gate passes all 1,540 tests in
about 369 seconds with no failures/skips (artifacts/back-112-three-slices-offline.log).
No deadline, fixture or quality gate was weakened. Normal read/send/ACK semantics,
logical rendering and authority are unchanged. Parent desktop validation passes
114 distinct focused cases, with zero analyzer-build warnings/errors.
The parent also moves publication orchestration/receipt/target/authority into its
plain-net10.0 application project for BACK-090. Parent TODO owns current status,
remaining scope and estimates; installed HA/macOS/device proof stays separate.

BACK-110's Library shutdown fix, BACK-068's offline geometry pass and the first
BACK-111 lifecycle extraction are implemented. Twenty-nine focused shutdown/
History tests and all 628 frontend cases pass. The complete pinned offline gate
passes all 1,532 tests without failures/skips in about 376 seconds. Evidence:
artifacts/back-110-three-slices-offline.log, back-110-focused.log and
back-111-frontend.log. No deadline, test, dependency or gate was weakened.
Normal and constrained actual-component checks found/fixed collapsed Saved/
History titles and a clipped Saved author badge. LibraryPolicyWatch now owns
policy timer/reply retirement; broader Library extraction remains open. The
native coordinator superclass-failure ordering found during audit is BACK-112.
No installed HA, dependency, imported contract or real-device change is implied.
Architecture/FRONTEND own behavior; parent TODO owns active status and estimates.

ENG-009 / HA-003: the bounded architecture/lifetime/frontend review is recorded
in docs/REVIEW-2026-10-30.md. An inert socket-free reproduction confirms that an
early board-configuration drain failure can skip publication/schedule drains
before SQL close. That dated finding is superseded by the Library-host fix above;
parent BACK-112 separately owns native coordinator cleanup ordering. BACK-068 and
BACK-111 own focused CSS/Library controller follow-through. No protocol/imported
contract, runtime dependency or HA installation changed. Parent TODO owns active
status, estimates and the remaining installed/long-session acceptance gates.
Final evidence: all 1,525 pinned Python offline tests and 625 frontend tests pass,
with no failures/skips (artifacts/back-108-ha-review-isolated.log and
back-108-ha-review-frontend.log). The first full run overlapped Windows validation
and hit one five-second executor timeout in a crash-child subcase; the complete
isolated rerun passes without changing any deadline, fixture or gate. The first
result remains in artifacts/back-108-ha-review-offline.log. Parent Windows final
evidence is 122 focused checks, zero analyzer-build warnings/errors. BACK-110
must also test final History/receipt admission while stop fences new work.

BACK-103's bounded content and private physical schedule slices are implemented
and verified offline. Current board/Saved/Deleted, categories and permitted pinned
catalog metadata retain server-bound origins and atomic outcomes. Active category
name collisions reuse the canonical category; distinct board-name collisions use
the incoming author suffix. History import preserves known provenance and capture
ordering, reports retention and never publishes. Schedule imports use the existing
single executor, private defaults, frozen shared clocks and typed originals;
origins survive deletion, backup and reopen. Windows persists/drains its local
fence before dispatch and acknowledges before resolving its original.

The complete pinned offline gate passes 1,525 tests with no failures/skips, and
the 1k/2k/2.5k synthetic storage gate passes. Evidence:
artifacts/back-103-three-slices-offline.log and
artifacts/back-103-three-slices-storage.log. New schedule fixtures use the existing
socket-free loop and bounded owned worker under the enforced network prohibition.
Parent TODO owns priorities, provider/portability preparation and remaining
installed acceptance. No installed HA/device, DPAPI, Cloud API or macOS proof is
claimed. Unsupported formats/targets/authority stay held with local copies;
this unreleased product needs no new obsolete-development-format converters.

BACK-085: the approved-computer carrier has read-only History list/point projection
for WPF. Eight new synthetic cases cover actual temporary History/attribution,
all approved roles, current publisher Name/Accent without rewriting captures,
foreign/spoofed/stale requests, access loss, absent mappings and missing-store
refusal. The full pinned offline gate passes all 1,497 tests with no skips or
failures (`artifacts/connected-history-offline.log`). WPF's eight History checks
and fourteen publication/recovery regressions pass separately. Parent TODO owns
the delivery status and remaining reviews; no installed HA/device test was run.

BACK-054 additional-board registration is implemented and locally validated.
Admin/controller reviews from HA/WPF add a configured HA board through one atomic
settings/private-binding/receipt transaction. Backup/shutdown share a retained
operation across both participants. Existing profiles, preferences, credentials,
customizations and schedules are preserved. Thirty-two focused recovery/preview
cases and all 625 frontend checks pass; normal/480-pixel browser review covers
cancel/confirm, the retained original board, zero sends and a clean console.
The full offline gate passes all 1,489 tests. Eight WPF registration checks, six
existing-settings checks, ten publication regressions and 498 Gateway tests pass
with zero .NET build warnings/errors. `artifacts/shared-board-registration-*.log`
holds the evidence. Parent TODO owns next work; installed/device acceptance
remains separate, and no DPAPI tests were used.

BACK-054/056/083 connected physical Publish is implemented and locally validated.
Windows routes through HA without direct fallback; reads may remain direct.
One-use permits, retained actor-bound originals, current policy/binding admission
and original-publisher History projection are covered by fake-provider tests.
The original actor resolves its current linked-group Name/Accent without History
rewrites. The full offline gate passes all 1,478 tests; Windows publication and
scheduling checks pass 10/22 cases and Gateway passes 498. Frontend validation
passes all 619 checks. No Cloud provider or installed/device acceptance
is claimed. Parent TODO owns the final status and next work.

BACK-054/056/083 shared Quiet Hours are locally validated. The weekly settings
editor uses role-bound reads/reviewed CAS updates and original-only recovery.
Schedule approval has a captured-board popup, exact policy recheck and accessible
conflict/approved badges, including generic private placeholders and policy-only
refresh. Native manual Publish reads fresh shared settings independently of the
executor, reopens only existing state after normal startup and retires policy
guards on updates/replacement/backup. Unset standalone policy stays local;
unreadable or partial shared paths never fall back. All 619 frontend checks, 60
focused policy/runtime/service checks and seven path/reopening cases pass. Product
browser checks cover normal/480-pixel save/cancel, approval, private alerts, zero
sends and a clean console. The initial full 1,465-test gate passed; the expanded
final backend run passed all 1,468 tests. `artifacts/shared-quiet-hours-*.log` holds the
evidence. Parent TODO owns completion/next work; no live HA, devices, production
data or DPAPI tests were used.

BACK-054/056/083 existing-profile shared board settings are implemented and locally validated. Normal controller
initialization and existing-profile editing use the role-bound v2 carrier,
revision CAS, frozen review and actor-bound original lookup. Native metadata-only
application preserves local keys/preferences through the existing retained
config-entry owner. Thirty-four focused backend/native/review checks and all 611
frontend tests pass; product browser review covers normal/480-pixel save/cancel,
normalized addresses and a clean console. The initial 1,464-test offline run had
two errors: a cancellation test double now accepts/asserts the new metadata-only
argument; an unconfirmed computer-policy write has not reproduced in 100 isolated
socket-denied repetitions. Twelve focused regressions pass. The full recheck passes
all 1,464 tests without failures/skips, including pinned lint/format, contracts and
text policy. The earlier policy-write cause remains unreproduced; no speculative
retry was added. Evidence is in `artifacts/shared-board-settings-*.log`. Parent TODO
owns completion/next work. No installed HA, physical device, production data or
DPAPI tests were used. Adding physical boards after initial shared setup remains
outside the existing-profile editor.

BACK-054/055/083 / HA-003 standing computer auto-approval now uses the role-bound
Users overview with separate enable/disable confirmation and exact policy CAS.
Private normal-browser administrator consent feeds the retained gateway's guarded
pairing and a second live check before fresh User enrollment. Existing/revoked
computer IDs, reused tokens, lost authority and restore holds cannot qualify.
Ledger/enrollment uncertainty never replays. Actor-bound metadata originals allow
lookup after lost browser replies without re-enabling a disabled grant; receipt
capacity reserves a disabling slot. Presentation writers cannot replace consent.
All 15 isolated consent cases, 21 connected-management cases and 602 frontend
tests pass. Actual product UI review covers enable/disable/cancel, stored state,
normal/480-pixel layout, clean final console and zero simulated sends. The first
full offline run's sole failure was its old exact status-field assertion; it now
requires the new Boolean while retaining all security/content exclusions.
The final socket-denied offline gate passes all 1,458 tests without failures/skips;
pinned lint/format, imported contracts and text-policy checks pass. Evidence:
`artifacts/standing-auto-approval-offline.log`,
`artifacts/standing-auto-approval-offline-final.log` and
`artifacts/standing-auto-approval-frontend-final.log`. Installed HA, physical
devices, production data and DPAPI are outside this pass. Parent TODO owns next
work: shared settings and Quiet Hours activation, then consolidated acceptance.

Parent VestaHome TODO.md owns joint priorities and the next HA-003 / WPF-014
parity bundle. This repository retains platform evidence and installed holds.
Slice 4 presentation parity is implemented: upper-right edit Board ID, footer
Success/Error feedback with stale-result rejection, address/Location/plug alignment,
address/plug/Name keyboard order, Primary/Secondary captions, lowercase actions
and seven button families with HA-blue actions. Existing shared form/helpers are
reused. Focused synthetic Add/Edit browser review covered normal and 480-pixel
widths, input defaults, uppercase ID, tab order, icon overlap and error clearing.
The full owner visual checklist and connected use cases remain open.

Owner screenshot follow-up now aligns board action layout/accent Add, neutral
selected rows, selected edit/default/Restore treatment, white trash glyphs,
stable category edit/error geometry, solid category drag previews, filled Add
drop targets, Saved/Deleted spacing and physical-color swatch focus. The parent
HA-003/WPF-014 slice also owns the requested integration UX redesign around
the owner-selected Grouped overview, now implemented for admitted role-bound
content with computer summaries, on-demand details, common-role information and
collapsed technical identities. Existing reviewed controls remain in the details
page; private/settings/schedule activation and live
acceptance remain separate from this visual follow-up.
The owner follow-up adds contrasting groups, shared user badge/name headings,
indented summaries/guidance, a fixed identity/icon-Back header, aligned role/link
controls and right-aligned revoke. Group presentation now comes from the retained
customization participant. BACK-081 Name/Accent field updates, primary-user merge,
actor-bound originals and historical Library presentation are implemented; the
WPF client publishes explicit edits and monitors accepted state on its exact Resume.
The primary user seeds linked presentation; the latest HA-accepted per-setting
update from any member must reach every linked computer and HA without restart.
The 8773 disposable preview includes fictional shared identities. Empty technical
pairing-request wording is hidden; role-bound automatic approval remains separate.
Follow-up validation: 569 pinned frontend tests pass with no failures/skips.
Synthetic browser checks verify stable 70-pixel inline edit rows, unchanged
duplicate-category modal dimensions, red physical-color focus and Saved selected
edit/author presentation. This is not installed HA or hardware acceptance.

The next screenshot follow-up makes Test connection explicitly Secondary,
replaces browser-translucent drag images with retained opaque pointer previews,
and hides Color Field swatches when other boards are selected. Drag cleanup and
Color Field transitions have focused regressions; all 569 frontend tests pass; the parent WPF carousel now
reserves its scrollbar slot and uses one focus/selection border. HA carousel
arrows now use centered vector chevrons instead of baseline-positioned text.

Grouped overview validation: 571 pinned frontend tests and 24 socket-denied
review/computer-command tests pass. The optional `--connected-computers` preview
uses production management with synthetic roles/groups. Browser checks cover
overview/details, role confirmation, lower-role/private-access link review and
480-pixel details without horizontal overflow. Full installed/authentication,
role enrollment and owner visual acceptance remain open.

The role/privacy, identity/linking/replacement/recovery and connected-scheduling
backends exist through retained composition. Existing role-bound content now
reopens on normal startup, and the HA Computers screen offers reviewed role,
link, replacement, approval/revocation and restore controls with original lookup.
Missing/corrupt policy never initializes authority or selects legacy controls.
Fresh reviewed enrollment now creates User groups and preserves an exact existing
identity's group/role. Dispatch observes role/revocation changes immediately.
WPF Resume reads the collection binding and opens live role presentation; its
Debug fixture covers fictional roles/groups and private visibility decisions.
Private views, role-bound standing auto-approval and schedule/settings activation
remain in the consolidated UX slice. Do not repeat completed preparatory backends or
reopen fixed BACK-064/065 as new safety defects. Private UX, roles-only controls
and confirmed blocked-Quiet-Hours actions follow the newer parent contracts.

The Library privacy read pass adds optional `presentation: true` to version-two
item/category queries. Visibility is applied before pagination and counts,
including linked aliases, private content and role-restricted Deleted entries.
Full-snapshot reads remain unchanged. WPF and HA's production Library readers
now consume these pages. HA selects owned reads from explicit host status,
retains existing Saved/Deleted/variant presentation and invalidates visible
content on its scoped policy read. Both surfaces now activate prepared v2 writes;
WPF adds normal connected create/copy/payload overwrite with explicit privacy and
exact overwrite review. HA reuses its actual Library editors with a separate
in-memory writer, explicit warnings and lookup-only uncertain-outcome recovery.
The optional `--owned-library` review uses real schema-seven/controller services
over disposable peer public/private data, with no current-board provider or sends.
Browser review verifies create/copy, hidden private rows and confirmed bundled
replacement. Validation passes all 1,437 pinned socket-denied tests and 584 frontend
tests, without failures/skips. The journal investigation also passes 200 isolated
repetitions and a full diagnostic gate; the original OS cause is unreproduced.
A deterministic completion-write failure regression proves retained original
actor/intent and explicit idempotent recovery. No speculative retry was added.
Installed runtime and complete privacy-slice acceptance remain separate.

Previous evidence and package versions below are dated checkpoints. The original
TODO is preserved in docs/archive/checkpoints/2026-10-28-before-documentation-reconciliation.md.
It retains earlier authorizations, failures, totals and superseded ordering.
No installed HA/Green deployment, hardware proof, CI resumption or packaging is
implied. DPAPI-backed suites and locally stored HA keys remain prohibited.

## Dated implementation evidence

BACK-054/056/083 schedule activation and local transfer, 2026-10-29: missing or
unconnected Schedule ledgers report strict metadata-only status. HA exposes a
separate confirmed enable action bound to the reviewed store/generation; Windows
cannot initialize. Missing first use atomically seals collection/executor/zone
with the shared policy. Existing entries or receipts cannot be reset, and an
interrupted first commit retains partial files for recovery. Windows now reviews
local jobs and persists an exact-ledger execution fence before drain/one submit;
its existing Debug simulator includes a memory-only local transfer scenario.
The full socket-denied gate passes 1,443 tests and frontend passes 598, with no
failures/skips. Browser review verifies missing-status/confirmation/empty-ready
states, no publication and clean console. The disposable product review supports
`--owned-library --uninitialized-schedules` without alternate UI logic. Evidence:
`artifacts/schedule-activation-full-offline.log` and
`artifacts/schedule-activation-frontend.log`. Installed HA, hardware and owner
visual acceptance remain separate; legacy HA jobs/receipts remain held, not migrated.

BACK-054/056/083 connected Schedule editing, 2026-10-29: the production editor
creates captured public Assistant schedules, edits own schedules and confirms
creating-group/controller cancellations, including private timing-only peers.
Available portable targets and the shared zone come from the retained host;
payload/options remain frozen during timing edits. A separate writer retains
receipt-only uncertainty, verifies exact actor-bound originals, blocks another
write and supports explicit unchanged-snapshot acknowledgment without replay.
The controller storage-worker/browser-reviewer boundary is corrected, with a
post-fence settings recheck and rollback regression. The full socket-denied gate
passes 1,439 tests and the final frontend gate passes 596, without failures/skips.
Browser review verifies create, weekly recurrence edit, confirmed cancellation,
the compact 480-pixel approval checkbox, zero sends and clean console. Evidence:
`artifacts/connected-schedule-write-full-offline.log` and
`artifacts/connected-schedule-write-frontend.log`. Installed HA, fresh-ledger
activation, reviewed local-job transfer and Quiet Hours settings/alerts remain open.

BACK-054/056/083 connected Schedule list, 2026-10-29: the normal Schedule screen
selects strict v2 metadata/point reads from connected host status, with current
linked Name/Accent, role guidance and private timing-only placeholders. Creator,
author/accent and reason are scrubbed from private projections; clients reject
payload/identity injection and never request private previews. Read activation
does not initialize, transfer or mutate schedules. Public controller previews keep
HA reviewer checks on the owning event loop and worker role checks off-loop.
The owned disposable preview composes real schedule services over synthetic
participants, with no unattended execution or board access. Focused backend
checks pass 28 tests; the complete socket-denied gate passes 1,437 tests, and the
frontend suite passes 590. Browser review covers public preview, private rows and
clean console; narrow Schedule layout is included in this pass. Installed HA,
shared schedule writes/handoff and Quiet Hours UI remain separate.

BACK-054/055/078/083 controller UX, 2026-10-29: focused retained-worker/browser-
principal tests cover metadata-only status, restored holds, token denial,
connection-close suppression and unchanged missing/corrupt startup participants.
Frontend regressions cover review-before-commit, unsafe/stale revisions, exact
connection replacement, actor-bound original lookup, absent originals/no resend,
restore review and refusal to downgrade to legacy switches. This is offline
evidence; no browser visual or installed HA acceptance is implied for these new
role controls. Fresh reviewed enrollment has isolated worker/store coverage.

Current reconciliation verification: 568 frontend and 1,425 network-blocked
offline tests pass with no failures/skips. The reviewed authentication fixture
now records working-tree text and matches effective contract hashes. The import
tests model both Git and reviewed-text inputs, retaining invalid-catalog/no-write
assertions and fail-closed hash/path checks. Parent native/source selection passes
32 tests with a zero-warning Release build; no product App startup, protected
stores, DPAPI, live HA or hardware were used. This does not establish installed
runtime, owner visual or full Windows release acceptance.

## WPF-014 / HA-003 dead-resource cleanup, 2026-10-28

HA's AppText snapshots follow the parent's reviewed cleanup through explicit
textResourceOverrides hash pins. The original Git revision and protocol/resource
baseline remain unchanged; imports never auto-refresh hashes. All nine WPF-unused
HA label exports remain, including three active consumers and six retained
contract exports after automatic review rejected retirement. Regeneration and
offline contract drift checks pass, as do importer lint/format checks. Parent
Release analyzer build passes with zero warnings/errors. This pass remains
build/source-only with no app launch, automated test suites or DPAPI access.

## SPEC-006 / BACK-084 release version mapping, 2026-10-28

Manifest and generated package display metadata now declare 1.0.0 for the initial
release, paired with VestaHome 1.0.0. Parent spec/release-compatibility-v1.json is
the canonical app/config/Library/settings/backup registry. The parent joint
source gate passes both checkouts; acceptance remains pending. Internal formats
were not renumbered or migrated. The authenticated metadata generator retains
the existing contract pin. Future guided recovery is parent BACK-084.
Validation: authenticated generated metadata check, frontend 549 and offline
1,406 tests pass. Parent joint map/rejection gate and zero-warning Release build
with 25 audited native checks pass. No live HA, devices, DPAPI, commit or push.

## WPF-014 / HA-003 semantic theme cleanup, 2026-10-28

Canonical --vh-text-* names have one owner; legacy text-variable aliases and
literal application action foregrounds are removed. Existing Library/category
captions share the field error helper; domain settings messages are centralized.
Physical board/Heart colors and the orange VestaHome exception remain distinct.
Frontend gate: 549 passed, including caption clearing and default action contrast.
Offline gate: 1,406 passed. Browser Add/Edit, orange brand exception and rendered
Library caption error/clear checks pass with no browser errors. Native verification
and manual acceptance are tracked by the parent TODO. New synthetic
review server: http://127.0.0.1:8770/. No real HA/hardware, credentials or DPAPI tests.

## BACK-079 / HA-003 reusable forms and text theme, 2026-10-28

Add/Edit share board-details-editor.js, field errors share field-validation.js,
and text-theme.js implements the parent semantic text contract. VestaHome stays
orange in HA; WPF's VestaHome Assistant stays blue. Frontend gate: 547 passed;
offline backend: 1,406 passed. Synthetic preview: http://127.0.0.1:8769/.
Fresh-browser Add/physical Edit review verifies bold error captions, unclipped
plug geometry and no browser errors. Screenshot review corrected location icon
padding. Minimum-size/manual/installed acceptance remains pending. No real HA,
hardware, credentials or DPAPI tests. Parent TODO owns remaining slices.

## BACK-054 / BACK-056 / HA-003 connected scheduling, 2026-10-28

Explicit non-UI composition reuses normal ScheduleStore/ScheduleRuntime and the
retained Library worker. Roles, linked ownership/private placeholders, actor-bound
originals, blocked-window approval, claim/dispatch policy fences and blind
reauthorization are implemented. Backups require coherent authority/settings;
restore and uncertainty do not replay. Parent spec/connected-scheduling-v2.md owns
the contract; parent TODO.md owns prioritized completion/activation. Offline
backend gate: 1,406 tests passed. Frontend gate: 543 passed, including uppercase
Board ID; no live HA/hardware or credentials. Consolidated connected UX and
installed/end-to-end acceptance remain separate slices.

## BACK-054 / BACK-055 / BACK-078 / BACK-083 identity integration, 2026-10-28

Parent TODO.md owns delivery/evidence. Reviewed HA-only role/approval/link/replace
operations now commit direct group aliases and actor-bound audit/originals in
one role CAS image. Replacement recovers an already-revoked lost source while
keeping it revoked. Ownership, creator/attribution and content IDs stay intact;
common role and naming resolve aliases. Version-five content bundles include
canonical role authority; restored copies require review and fresh approvals,
with auto-approval off and no replay. Native browser and resumed client routing
reuse retained workers/fences; credential receive additionally rechecks Admin.
Metadata-only change waiting complements Windows' exact-Resume bounded idle
refresh/invalidation adapter. Explicit composition remains separate from setup,
UX, global preference application and connected schedule execution. No installed
stores, real keys, DPAPI, devices, live HA, commit or push. The final pinned
offline gate passes all 1,391 tests without failures/skips, including 50 connected
cases and 12 identity/recovery cases. The 1k/2k/2.5k storage scale gate passes.
An earlier full run failed while seeding a temporary role file; the common
Library fixture now seeds one complete authority image, preserving separate
enrollment/approval/transition assertions without adding a production retry.
Parent spec/connected-identity-integration-v2.md owns this contract and the
polling/activation limits; the parent records the 486 Gateway and 16 audited
DPAPI-free application tests and zero-warning/error WPF build.

## BACK-054 / BACK-055 / BACK-083 guarded Library backend, 2026-10-28

Parent TODO.md owns delivery/evidence. Fresh schema-seven ownership/privacy,
group naming, guarded native/browser-client v2 operations, exact warnings,
actor-bound originals, attached attribution and standard-backup role holds are
implemented on the existing retained Library/SQL owners. No legacy migrations,
installed-store reset, DPAPI or UI work. Core/Python share 624 role decisions and
18 ownership metadata cases. Everyone views Quiet Hours; Admin/Assistant alone
edit. Blocked-window override confirmation is Admin/Assistant-only; schedule
creation records approval without approval elsewhere, with execution/badges
remaining in the schedule and consolidated UX slices. The pinned offline gate
passes all 1,379 tests without failures/skips. Independent parent-byte conformance
passes 624 role decisions, 624 unavailable-policy denials and 18 ownership cases.
The synthetic 1k/2k/2.5k Library storage scale gate also passes.
Parent `spec/connected-library-v2.md` owns the new API/storage behavior; normal
setup activation and installed proof are not implied by explicit composition.

## BACK-054 / BACK-055 / BACK-083 role/privacy backend, 2026-10-28

Parent VestaHome/TODO.md owns priority/status. Independent role/action and UX
projection rules now cover User/Owner/Admin and the userless HA controller.
The explicit version-two ConnectedRoleStore reuses existing atomic computer CAS
persistence for stable groups and exact enrollment bindings; new computers are
pending User, roles are group-wide, and restore/revoke/unknown access denies.
No v1 files are upgraded or reset, and normal runtime composition is unchanged.
The parent connected-access-policy-v1 specification and 616 decision vectors
own this initial portion. The subsequent entry above supplies guarded Library
persistence and host operations; linking/live events and UX remain subsequent.
The owner accepts VestaHome receiving/caching private data and filtering ordinary
UX locally. HA still enforces write permissions. No DPAPI, live HA or device use.
Final pinned offline validation passes all 1,352 tests and the 1k/2k/2.5k storage
scale gate. The explicit parent-byte checker passes 616 role decisions plus 616
unavailable-policy denials. An initial full run had one existing profile-file
write failure; isolation and the final full rerun pass without a profile-code
change. No whole-product runtime activation or installed HA proof is implied.

## BACK-054 / BACK-055 explicit native application, 2026-10-28

Parent VestaHome/TODO.md owns delivery/evidence. Explicit Library application now
reads frozen durable profile/private images and reuses native board management,
its journal and config-entry persistence/reload. Caller cancellation stays retained;
backup refuses overlap; shutdown retires admission and drains actual work. Partial
application blocks provider setup on restart; key removal leaves an unloaded board.
Area/polling remain local, and transport receipt never auto-applies anything.
Consolidated activation UX and installed/device acceptance remain distinct.

## BACK-054 / BACK-055 private provisioning, 2026-10-28

VestaHome/TODO.md remains the delivery and validation authority. Explicit bindings,
current credential/removal and original receipts now share one private transaction.
Library composition loads the existing participant and shares its stable registry
with profile and credential transport; stop/standard backup retain and drain it.
Pure configuration projection does not apply preferences, register execution or
contact a board. Standard HA storage is not encrypted; content bundles exclude it.
Normal product activation remains separate. The standing owner prohibition means
DPAPI-backed suites must never run, including with synthetic data. Windows tests
use a disposable synthetic protector and the explicit provisioning-only harness.
Unmigrated suites remain blocked; this is not a temporary permission hold and must
not be bypassed through direct executables or CI. No production key, installed HA,
device, commit or push.

## BACK-054 / BACK-055 shared profile/settings recovery, 2026-10-27

The owning delivery state/order remains in VestaHome/TODO.md. Version-two profiles
now use exact gateway context, explicit Heart/Degree and portable IDs. The existing
approved client carrier routes complete read/update/original lookup through the
retained settings owner, both content/profile scopes and explicit per-board native
bindings. Empty profile sets cannot upgrade content-only permission. Content bundle
four includes settings and originals in the coherent snapshot; standard HA backup
pauses/drains a composed settings worker. Fresh restore still requires activation.
The twelfth isolated Windows/Python case exercises profiles, lost replies and
combined restore. Native board assignments are supplied explicitly; default setup,
durable binding persistence, protected credential provisioning and automatic native
application remain separate. No new UX, installed HA, key access, device, commit
or push. Parent spec/shared-board-profiles.md and docs/ARCHITECTURE.md own behavior.

## ENG-005 / ENG-009 consolidated isolated acceptance, 2026-10-27

The owning delivery order and acceptance status remain in VestaHome/TODO.md.
The pinned offline gate passes 1,305 tests; the frontend gate passes 543 tests.
The Windows/Python peer now uses a controlled Library clock with an equal-time
edit regression. All 11 scenarios pass in three final Release and three final
Debug runs. Actual browser review covers fixed VestaHome tabs/one save, Bit/finish/
guide/hover and four protocol failure surfaces including bare/wrapped Note reads.
The review-only REST seam uses the production decoder, preserves nonsecret Back
details and never registers a physical board, retains keys or contacts a device.
Normal/narrow-size screenshots were inspected. Local product review is
http://127.0.0.1:8779/ over disposable synthetic stores; latest owner visual
confirmation remains separate. Pinned Linux/installed HA stays deferred until
November, with no push, deployment or real credentials/device use in this pass.

## WPF-014 Flagship Heart/Degree

Per-board special-bit configuration, default Heart, is implemented in the native
save journal, setup/import and product editor. Both aliases share a physical slot
without rewriting layouts. Rendering uses red Heart on either finish, including
detached previews/guide; shortcuts and the context menu follow the active variant.
Version-2 private backups preserve the selection; legacy v1 defaults to Heart.
Pinned source is 3b63597; 1,303 Python and 543 frontend tests pass without failures
or skips, as do synthetic 1k/2k/2.5k storage-scale checks. Actual-browser checks
confirm variant save/reopen, single guide entry, context-menu choices, red Heart
on either finish, equal 62px board/bit previews, and immediate draft-finish changes.
Black/White samples retain their own finish. The HA popup omits its visible
heading/Cancel button; Escape/outside dismissal remains. Owner review is pending.

The BACK-054/055 settings follow-up uses an orange VestaHome title/tab, fixed
page title/subtitle rows and one bottom-right atomic computer-settings save.
Batch tests reject invalid/stale rows without partial writes. Browser review
confirms a single Save outside the scroller and no Shared Library required label.
VestaHome's sub-tabs stay with the fixed title/subtitle. Color/Bit groups use
group semantics instead of implicit labels; hovering White/Degree no longer
highlights Black/Heart. Actual-browser checks confirm both behaviors.

## BACK-054 / BACK-055 / BACK-078 consolidated Sharing and author presentation

Implemented implicit Shared Library and normal HA-managed setup/checkpoint,
per-computer default-on publishing/scheduling, mandatory Library membership and
default-off standing administrator auto-approval. Known/revoked computer tokens
cannot regain access through auto-approval. Standard backup hooks arm a restored
copy, drain/pause real workers and disarm only the live copy. Restore review
turns auto-approval off and requires fresh computer approval; no uncertain replay.
Fixed uneditable VestaHome Assistant author, retained author projection, filled/
tinted badges and WPF-matching dates/previews are implemented. Import failures
use a lowercase-close modal, duplicate names/addresses are distinguished, both
credential fields are masked and Playground tooltips name the selected board.
Authenticated labels and current behavior are pinned to WPF 4e8cc9e.

Validation: 1,298 socket-blocked foundation tests, 538 pinned-Node frontend tests,
Ruff source/format/provenance checks and the 1k/2k/2.5k storage gate pass. Real-browser
synthetic checks cover Sharing permissions, confirmation cancel, Recovery status,
fixed Application identity, import/cancel alignment, invalid-file modal dismissal,
file-cancel containment and Save-to-Library author/preview tooltip. The disposable
preview uses product commands/stores with synthetic authentication and board
transport. Owner visual acceptance, actual HA backup/restore, WPF-to-HA execution
and the November-deferred pinned Linux/HACS runtime remain separate acceptance.
This does not implement schedule handoff or combined shared-settings activation.
Keep commits local. Prior sections below retain their backend-slice evidence.


## BACK-054 / HA-003 shared settings backend

Implemented independent portable version-one appearance/preferred-board/explicit-
zone quiet-hours snapshot and session cache; local config-entry preferences are
not reinterpreted. The opt-in private SQLite participant performs whole-setting
revision CAS and actor-bound original receipts in one host-fenced commit. Exact
replay, original lookup, unavailable-reference retention, retained worker cancel/
stop and fresh-directory standalone backup/restore are implemented. Two actual
child exits cover pre/post-COMMIT; the real worker uses the existing CommitFence.
Original-byte cross-platform evidence has 39 admission and 13 update/reference
cases. Content-only bundles refuse a present settings participant to avoid omission.
All 114 socket-blocked settings/backup/scheduling tests pass, including actual
SQLite child exits and real-thread CommitFence integration. Both consumers pass
all 52 shared cases; pinned source/toolchain and existing contract checks are
clean. Windows' 33 focused tests pass with zero Release analyzer warnings/errors.
No runtime endpoint/capability, portable board-registry composition, local migration,
combined bundle activation or schedule handoff is enabled. Those are remaining
delivery work; UX and installed Linux acceptance remain owner-deferred. Existing
ordinary/adoption/resource contract pins remain unchanged. Keep commits local.

## BACK-054/055 first-use provisioning backend

Implemented admin-only status/review/confirm/reconcile over trusted runtime
configuration and the retained Library worker. Fresh normal-browser authority,
explicit first-use/independent-checkpoint assertions, short-lived browser-bound
confirmation and whole-namespace freshness precede creation. Original intent is
durable before creating empty identity/ledger, independent checkpoint and
create-only receipts; completion is last. Existing/partial/foreign/restored state
is never reset. Original lookup handles lost replies; explicit recovery can only
seal a fully matching empty original set and cannot recreate missing stores.
Cancellation/stop/reconfiguration retain actual work and prevent late grants or
path reuse. Provisioning does not activate, approve, Resume or enable adoption.
All 230 focused plus 93 neighboring socket-blocked Python tests pass, including
six actual process-exit boundaries. Pinned source/toolchain checks, all 11
Windows/Python stdio scenarios and 31 Windows prerequisite tests pass; Release
analyzer build has zero warnings/errors.
UX remains owner-deferred; keep all commits local. No installed HA/device/key
access, deployment, push or November-deferred Linux execution is authorized.

## BACK-054/055 trusted gateway application configuration

Completed optional trusted `vestahome.gateway` configuration over existing
identity/ledger stores and an independent external guarded checkpoint. Origin
and checkpoint path are explicit local configuration, never client input or
discovery authority. Missing/disabled configuration opens no gateway files;
invalid/missing/foreign/future/inconsistent sets remain unavailable without
creation, migration, repair or reseeding. Pending checkpoints remain pending.
The existing coordinator/guarded-ledger/sessions/management owners are composed
and published suspended, with actual runtime grant retirement installed first.
Explicit browser checkpoint activation, client Resume and separate adoption
enablement/negotiation remain necessary. Reload/invalid replacement/disable/stop
retire old authority and drain actual work before path reuse. Cancelled/late
workers cannot publish; stop retains its one drain past caller cancellation or
timeout. All 214 focused plus 93 neighboring socket-blocked tests and source/toolchain gates
pass. All 11 Windows/Python stdio scenarios and 31 prerequisite Windows tests
pass with zero Release warnings/errors. No UI, live HA/device/key access,
deployment, push or deferred Linux run.
Non-UI provider wiring for prepared stores is complete. First-use preparation/
review UX and installed acceptance remain delivery work.

## BACK-054/055 explicit adoption host enablement

Completed the admin-only `vestahome/library/adoption` status/enable/disable
adapter with exact fields, explicit confirmation and fresh normal-browser
administrator authority. Existing canonical receipts are read-only cross-admitted
through the process Library worker, never initialized or repaired. Enablement
is process-local; domain reload, retry and shutdown retire it. Board entries do
not own this participant. Disable retires only adoption commit permits and
preserves receipts plus coherent backup expectations. Actual validation/SQL work
remains retained across cancellation; late/revoked/foreign-owner results cannot
revive enablement. Before-claim disable rolls back; after-commit disable suppresses
delivery and preserves original lookup after fresh enablement/negotiation.
All 197 focused plus 62 neighboring socket-blocked Python regressions and source/toolchain
gates pass. All 11 isolated Windows/Python stdio scenarios and 31 prerequisite
Windows tests pass with zero Release warnings/errors. No UI, real HA/device/key
access, deployment, push or deferred Linux
attempt. This control does not configure the independently gated trusted gateway
management/identity provider. Confirmation/recovery UX, explicit trusted provider
configuration and installed acceptance remain delivery requirements.

## BACK-054/055 Windows application composition contract follow-through

The parent Windows connection service now owns explicit adoption history/review
lifetimes and drains them before credential, Resume or pairing replacement.
Offline reopening never confirms or replays an original. The additive adoption
snapshot follows the committed application-lifecycle specification; descriptor,
wire version, both vector corpora, generated metadata and ordinary/WPF pins stay
unchanged. No independent Python runtime change or normal host activation is
needed for this Windows ownership slice. Next adoption work is explicit
confirmation/recovery UX and host activation review, then installed acceptance.
Both authenticated pin checks, all 151 focused socket-blocked Python tests and
pinned source/toolchain gates pass after refresh. Parent Release/Debug each pass
527 focused tests with zero warnings/errors; all 11 stdio scenarios pass.
November's Linux runtime deferral is unchanged.

## BACK-054/055 negotiated adoption contract and additive pin

Completed bounded version/digest negotiation on the exact resumed content
connection and retained service/receipt owner. Unsupported or incompatible peers
cannot Prepare, Execute or look up adoption originals; Library reads and ordinary
edits remain available. Replacing an owner requires explicit renegotiation.
The separate authenticated adoption pin imports the committed descriptor, owning
specification, 133 operation vectors and 18 negotiation vectors. Existing
`contracts/locks/contracts.lock.json` and WPF resource pins are unchanged. Offline pin checks and
independent codecs run in foundation validation. All 151 socket-blocked focused
Python tests and source/toolchain gates pass; Windows' 495 focused tests and
zero-warning Release build pass. All 11 isolated Windows/Python stdio scenarios
pass, including unsupported/mismatched peers and restored original recovery.
Production remains unconfigured. Windows application-owned adoption composition
and recovery lifecycle are completed above.
Installed acceptance and November's deferred Linux runtime harness remain gated.

## BACK-054/055 coherent adoption backup/restore

Completed version-three content bundles for the canonical adoption receipt
database/registration alongside Library and existing optional content/attribution
participants. Legacy versions one/two remain readable without receipt creation.
Configured/used owners and offline `backup --require-adoption` refuse missing
participants, including loss of both files. Read-only catalog/receipt admission
checks bounded originals/results, generations, references and high-water metadata;
all database read locks remain held through copying and sealing. Pending originals
and original result bytes survive explicit new-directory restore/activation
without execution. Attribution retention now fences and locks adoption too.

All 134 socket-blocked Python regressions and pinned source/toolchain gates pass,
including legacy bundles, missing/mixed/corrupt sets, generation mismatch, names/
attribution, pending-only and committed outcomes, writer races, cancelled retained
backup and five actual child-exit boundaries. Windows' pinned Release build has
zero warnings/errors and 31 prerequisite tests pass. All nine actual candidate
stdio scenarios pass; the final two now stop the synthetic content host, back up,
restore/activate its complete version-three bundle and independently recover the
Windows original with one Execute/copy, including a lost response.

No UI, imported contract/pin change, default provider activation, live HA/device/
key access, deployment, push or deferred Linux attempt. Receipt schema stays at
one and Library schema at six; no migration or filename repair is automatic.
Negotiated adoption capability/version and pin rollout is completed above.
Application composition and installed
acceptance remain gated. Coherent whole-set rollback and administrator resealing
still require independent continuity evidence; unknown original outcomes stay
unconfirmed. November's Linux deferral is unchanged.

## CORE-003 / HA-001 / SPEC-006 physical read envelope compatibility (2026-10-26)

The owner's separately authorized read-only physical diagnostic identified a
valid Flagship matrix inside a single `message` member, served as text/plain.
The independent decoder now accepts this exact envelope and the documented bare
matrix, with unchanged native-value/geometry admission and actionable Note-size
mismatch. Duplicate/escaped-alias members, extra fields, nested/string layouts
and Cloud/outgoing envelopes remain invalid. Both implementations run every
existing pinned synthetic layout recipe in both forms. No pin change or private
device-response fixture is introduced. Corrected the existing exact error-label
test expectation to include already implemented reachability/import failures.
All 19 socket-blocked protocol/message tests and pinned toolchain/source gates
pass. Windows passes 37 focused Core Local API tests with zero Release warnings/
errors; its rebuilt production provider also decoded the owner's physical board
through a read-only GET. HA has not been installed or tested against that device.
No stored-key decryption, publication, enablement or configuration write occurred;
the owner supplied the plaintext key file specifically for this diagnostic.

## BACK-054/055 explicit atomic adoption backend (2026-10-26)

Implemented the owner's approved execution policies through the existing trusted
content Resume, retained SQL worker and precommit fence. Whole-plan adoption
checks catalog/generation, names, IDs and destination revisions; appends copies
in source order; preserves capture instants; and commits the complete original
receipt atomically with content. A separate explicit version-one SQLite receipt
participant retains up to 256 originals without aging or eviction. Normal setup
does not configure it or advertise adoption. Original lookup is read-only and
bound to the trusted registration/client/actor/approval context, even after edits.

All 129 relevant socket-blocked Python regressions and pinned source/toolchain
checks pass, including two actual process-exit boundaries, lost reply, older
Library restore beside newer receipts, actor-epoch mismatch and precommit
revocation. All 133 parent candidate vectors agree; imported contracts remain
unchanged. Windows passes 485 focused tests with zero Release warnings/errors;
nine actual candidate stdio scenarios include protected history, lost execution
reply, restart and original lookup/verification with exactly one Execute/copy.
No failures/skips, UI, live HA/device access, push or Linux attempt.

Next bounded non-UI slice: BACK-054/055 coherent backup/restore inclusion for the
adoption receipt participant and rejection of mixed/missing participant sets.
Then negotiated contract rollout and application composition/acceptance remain
activation gates. Ordinary files cannot detect coherent whole-folder rollback;
unknown original outcomes must stay unconfirmed. The November Linux harness
deferral below is unchanged.

## BACK-054/055 candidate adoption codecs and shared vectors (2026-10-26)

Added independent strict request/response framing in
`gateway_library_adoption_wire.py` and the explicit parent SHA-256-bound checker.
All 129 parent candidate cases agree with Windows; all 46 socket-blocked Library
tests and pinned toolchain/source gates pass with zero failures/skips. Windows
also passes 280 focused adoption/preflight/planner/recovery tests with zero
Release warnings/errors. Candidate framing preserves exact original bytes,
checks bounded ordered creations, shared names/logical messages/exact UTC times
and complete original-correlated receipts. Imported contracts and locks remain
unchanged. No router/capability activation, adoption executor, production
storage, UX, live HA/device access, Linux attempt or push. Parent adoption spec
owns numeric candidate limits and remaining approval/capacity/recovery gates.
Next non-UI slice: canonical command construction from the retained reviewed
apply plan without dispatch, followed by protected original checkpoints and
atomic transaction fault coverage after the owning policy gates. The owner's
November Linux harness deferral below is unchanged.

## BACK-078 Linux harness execution deferred until November 2026 (owner, 2026-10-26)

Owner deferred further Linux/CI harness work until November 2026 after the
runner-startup failure. Keep the existing isolated validation branch and run
evidence; no automatic retry, new workflow dispatch, environment installation or
remote publication is authorized by this deferral. Resume at the owner's request
in November or later, resolve the external runner-startup prerequisite, then run
the focused harness and inspect actual results. No native HA cases have executed.
This supersedes the earlier immediate-run authorization and does not defer
unrelated local, non-UI implementation work. This deferral is recorded locally;
no additional push or CI run was attempted.

## BACK-078 authorized Linux CI attempt blocked before runner startup (2026-10-26)

Owner explicitly authorized publishing the committed HA checkout to the isolated
codex/back078-native-attribution branch and running only the native harness.
Published source: 9912ca6a05353b3fb84da4045ebbd260a10b408f. Remote main remains
5c48ea45e8cb298d432bff8dc0530cb4029361f6; no PR or deployment was created.
Focused dispatch: https://github.com/bradleymauk/VestaHome-Assistant/actions/runs/40427093417
The isolated-ha-runtime job failed before any steps started; see the run's
authenticated check annotations for its external infrastructure diagnostic.
There are no executed HA cases or runner logs to assess. Other suites were
intentionally excluded by the focused selection. No retry or broader workflow
was dispatched, and no OS settings, live HA, credentials or board were accessed.
After the infrastructure issue is resolved, rerun the authorized focused job and inspect
actual case results; this infrastructure failure neither passes nor fails the
eleven native lifecycle cases. Existing local policy/foundation evidence stands.

## BACK-078 requested Linux attempt; focused CI ready for publication (2026-10-26)

Owner resumed the native harness run after discussing a November deferral. Local
WSL is still uninstalled and Docker/Podman are unavailable. The remote main ref
does not contain the native harness (16 local commits ahead at inspection), so
dispatching that old source would not test it. The existing workflow now has a
manual boolean native-attribution selection that retains pinned Linux/bootstrap/
runtime/no-skip isolation and excludes unrelated suites from the requested run.
Repository/workflow access was verified read-only. Publishing the local commits
to an isolated validation branch needs explicit push authorization under AGENTS.md.
No push, CI dispatch, environment installation or actual-HA test execution has
occurred. docs/HA_TEST_ENVIRONMENT.md owns the exact focused dispatch procedure.
All 21 focused environment/validation/scale-policy regressions pass with no
failures/skips; pinned lint/format/text checks pass. This does not run the HA cases.

## BACK-078 native lifecycle harness authored; Linux execution pending (2026-10-26)

Adds eleven focused cases over actual pinned HA flow/config-entry/user/registry
and admin-dispatch owners with real temporary product persistence. Provider-only
fakes/tripwires prevent board writes, enablement and address probes. Cases cover
create/reload/serialized actor receipts, reconfigure/reauth, native post-removal
cleanup, metadata failure and original-author recovery, unknown/nonadmin actors
and corrupt-store refusal before provider reads. A fixed --native-attribution
selection keeps the existing Linux/dependency/socket/warning/no-skip gates.
All 86 selected foundation actor/recovery/storage/runner-policy tests pass with
no failures/skips; pinned source checks pass. These are not the eleven native
HA cases: they are authored but unexecuted here because this Windows host has no
installed WSL/Linux runtime. No WSL/dependency installation, CI dispatch, live HA,
device, credential access or UX change. docs/HA_TEST_ENVIRONMENT.md records the
exact Linux command and transport/worker-reopen versus whole-host restart limits.

## BACK-078 native attribution, portable backup and retention (2026-10-26)

Native create/reconfigure retains the authenticated HTTP administrator in entry
options; setup/reload projects its original receipt. Combined editor/legacy saves
retain their WebSocket actor in the version-two recovery journal. Metadata faults
leave explicit recovery with original ownership. Native removal receipts persist
before projection; schedule cleanup still runs on failure and startup retries
metadata/cleanup only. A crash before the hook's first durable receipt remains
an explicit native lifecycle boundary. Version-two coherent portable bundles now
retain actor metadata/registration, names/legacy references and removal receipts;
old four-store bundles remain valid. Offline exact-plan retention requires a
matching verified backup and protects current scopes/native stamps/creators.
No UX, native registry restore, provider activation or live HA/device use.
The parent spec/user-attribution.md owns guarantees; parent TODO.md owns remaining
broader aging decisions and installed HA lifecycle acceptance; Windows retention
is implemented in the parent repository.
Verification: 184 selected socket-blocked backend/recovery/backup/package tests
and all 541 frontend checks pass, with no failures or skips; pinned lint/format/
text checks pass. No installed HA lifecycle or device acceptance is claimed.

## BACK-078 durable attribution and recovery (2026-10-26)

Library mutations, schedule definitions/creator references and acknowledged
History now commit actor references through a registered private SQLite
participant in the existing worker transaction. Virtual Current/History/actor
metadata share one commit; operation nonces and record revisions retain original
authorship after lost replies. Scheduler execution carries its saved creator,
explicit Publish now carries the requester and observations stay unknown.
Legacy receipts are not retroactively assigned. Missing/unsafe/corrupt/full actor
stores fail closed; physical ACK is never undone or replayed for a storage error.
No UX change, provider activation, HA/device access or deployment. The parent
spec/user-attribution.md owns exact guarantees and remaining native-configuration,
retention and content-only backup limitations. All 541 frontend and 210 selected
socket-blocked backend/backup/package tests pass, including actual process exits
before/after commit, rollback/retry, original ownership and scheduler restart.

## BACK-078 / BACK-079 / HA-003 profile and picker follow-up (2026-10-26)

Application settings starts with My Name inline editing, then a divider. A
missing server-owned name prompts at frontend startup. Stable HA user references
resolve historical actions after rename; the new private sidecar uses bounded
validation, fixed failures and atomic replacement. Confirmed Library/schedule/
publish and full-editor board actions begin recording actors. The parent
spec/user-attribution.md records remaining separate-commit, native-flow and
scheduler-context limitations; no other attribution UI is added. File-picker
cancel stops propagation and cannot dismiss Add Board. The loopback production
preview uses the actual profile store in its disposable directory. Verification
and native/installed acceptance are reported separately; no live HA/device use.
All 541 frontend and 55 socket-blocked backend/package tests pass, with zero
failures/skips. Pinned lint/format/text and Git diff checks pass. Synthetic browser
checks verify the startup prompt, inline rename and saved-name reload without
breaking board admission. Metadata failure preserves acknowledged send results
and records a fixed diagnostic instead of inviting another physical publish.

## BACK-079 / HA-003 import footer alignment (2026-10-26)

The product selector places import configuration at footer left on the same row
as cancel. File input and errors stay in content; file-picker/import admission
is unchanged. Synthetic production-UI browser measurements confirm both buttons
are 44px high, share the same footer and have zero vertical center offset.
All 533 frontend tests pass; source/diff checks pass. No real file import,
credentials, live HA/device or desktop-idle/native acceptance is involved.

## BACK-079 / HA-003 configuration import and board schedule deletion (2026-10-26)

The initial product selector offers filtered `.vestahome` import. A strict bounded
Format/Version 1 parser checks the eight metadata/credential fields, duplicate
names and normalized endpoints before reachability; success opens prefilled
existing-key authentication for explicit final read/Save. No API enablement or
entry write occurs during import. Exports from both credential modes use the
same portable format. Both credentials stay transient until ordinary validation.
Location maps to an existing Area or is shown as unmatched imported metadata.
Note/Cloud/unknown versions fail explicitly. Plug-zap checks and app-location
tooltips match 22 pinned WPF strings. Native entry removal deletes all schedule
states, including missed/uncertain/claimed, through the retained worker; late
completion cannot recreate removed entries and other targets remain unchanged.
The native callback follows HA registry deletion; there is no cross-store atomic
transaction. All 533 frontend and 59 socket-blocked backend/package tests pass
with zero failures/skips; pinned lint/format/source checks pass. Review tooling
offers the product import chooser but never certifies a physical connection.
No live HA/device/production credential use, imported contract refresh or deploy.

## HA-003 / RMAP-001 setup address shorthand and reachability (2026-10-26)

Physical Add accepts mobile-app bare hostnames/IPv4 (HTTP port 7000 by default),
with strict explicit-origin normalization before network or persistence. Native
connection editing accepts the same shorthand. Details Next submits a bounded
DNS/TCP check from the HA server with no API request, credentials or entry write;
failed/cancelled/obsolete checks cannot advance authentication. Controls lock
while awaiting the native form; its normalized checked origin must match the
returned defaults. Back requires another check. Authenticated read verification
still gates Save. Parent spec/local-api-address-input.md owns shared semantics.
All 531 frontend tests and 22 socket-blocked setup/configuration tests pass with
zero failures/skips; pinned lint/format/source/diff checks pass. No live HA,
device/network scan, production-data access, imported pin change or commit.

## BACK-075 Library opening selection (2026-10-26)

Opening Library selects and previews the first Graphics board after fresh detail
and collection-generation validation. Empty, failed or obsolete reads leave no
selection; Playground, publish and other page/tab selection behavior are unchanged.
All 529 frontend tests pass with zero failures/skips; pinned toolchain, lint,
format and source/diff checks pass. No live HA/device access or commit.

## HA-003 compact board flow and API option cards (2026-10-26)

Choose an API uses two bordered, vertically centered cards with matching title
tracks and Cloud API's unavailable note on a separate line. The shared board-flow
height is reduced from 720px to 620px, still bounded by the viewport. Synthetic
desktop browser measurements confirm zero content/dialog overflow for Details,
token-only, existing-key and backup-reminder states, with the same footer position.
API card centering measures zero vertical offset within the content area. All
525 frontend tests pass; source/diff checks pass. No WPF/pin changes, live HA,
real credentials, authentication submission, deployment or commit.

## HA-003 setup sizing, category menu and Guide previews (2026-10-26)

Physical setup keeps one viewport-bounded fixed height with internal content
scrolling and an anchored footer across credential modes. Both products use
lowercase next/get local api key, with updated exact WPF source label pins.
Library category menus omit up/down and reject stale ordering actions. Guide
rows expose WPF-sized 60x66 logical bit/range samples with shortcut text on hover
or focus, bounded placement and Escape/scroll/resize/page/close cancellation.
Preview packaging includes the new module. All 525 frontend tests pass with no
failures/skips; toolchain/lint/format/source/diff checks pass. Synthetic browser
review confirms identical 760x672 bounds/position/footer across setup modes,
Guide sample geometry and Escape dismissal while the Guide remains open. The
companion WPF cancellation fix passes 57 focused tests with zero build warnings/
errors and retains issued-key recovery. No live HA/device/real credentials,
authentication submission, imported contract refresh, deployment or commit.

## HA-003 / HA-002 setup copy and neutral theme parity (2026-10-26)

Authentication help is tooltip-only and pins WPF's common field guidance;
platform storage/enablement details remain accurate local tooltips. Both products
use lowercase back/next/validate and save and the same known validation failure copy.
The key backup reminder appears beneath valid token/key input, independently of
copy feedback, and clears on navigation. Twenty authentication labels pin the
reviewed WPF working-tree source hashes (UTF-8/LF); imported contracts stay intact.
Product surfaces now use WPF's fixed black/gray palette with HA blue accents,
including the VestaHome Settings tab, under either host theme. Physical board
finishes and logical bit colors remain independent. Four stale parity assertions
now match the previously approved Library copy and name-error behavior.
All 524 frontend tests pass with no failures/skips, as do pinned toolchain,
lint/format and source/diff checks. Synthetic browser review verifies tooltip,
reminder, cleared secrets on back, and computed neutral/blue colors. WPF's 52
focused setup tests pass with zero Release build warnings/errors. No live HA,
board/real credential access, authentication submission, deployment or commit.

## HA-003 / HA-002 Local API authentication parity (2026-10-26)

Product setup now pins 17 WPF authentication labels to exact committed source
hashes without changing imported contracts. The token request is an icon above
its textbox. Existing-key mode retains/requires the token, shows the key field
and copy/backup icons, and uses Validate and Save; actions require both valid
current fields. Native setup accepts that pair, validates token input and
verifies the key without enablement or token persistence. Key-only native callers
and new-key checkpoint/recovery stay compatible. Synthetic browser review confirms
layout, checkbox behavior and action gating without authentication submission.
All 42 affected frontend and 21 socket-blocked backend/contract tests pass.
No live HA/device/key access, imported pin refresh, deployment or commit.

## BACK-054 / BACK-055 closed-store restore validation (2026-10-26)

Added three guarded-ledger restore regressions, including both directions of
settled checkpoint/ledger mismatch. Matching closed-store copies retain exact
Unpair receipts/bytes and need explicit fresh-owner load/activation with no
runtime grants. Missing known checkpoint state is not initialized. All 85 affected
socket-blocked checkpoint/identity/management tests pass, as do pinned toolchain,
Ruff lint/format and text checks. Companion Windows native-protected relocation,
acknowledgment/capacity and corrupt/missing/misbound history tests pass in the
53-test focused selection, with zero Release analyzer warnings/errors.
This is the first backend validation increment for delivery slice 6; no runtime
fix was required. Production path/restore independence, existing-data adoption,
whole-host rollback limits and installed acceptance remain open. No full suite,
UI/native interaction, production data, live HA/devices, pin refresh or commit.

## HA-003 reviewed UI checkpoint (2026-10-26)

The combined affected frontend check passes all 218 tests with no failures or
skips. Tooltip fixtures now support the accessible-label DOM contract. Source
text and diff checks pass. Companion WPF evidence remains 156 focused tests,
zero Release build warnings/errors and the passing native Layout scope. The
full native timeout hold remains ENG-005 / ENG-009 / RMAP-008, the next prioritized
slice in the parent backlog. This checkpoint includes the owner's UI corrections
and WPF label consolidation; HA imported label pins remain unchanged. No full
suite, live HA/device/credential access, deployment or push.

## HA-003 History/picker/count correction (2026-10-26)

History previews now anchor above/below the complete row, clear of its actions;
hover no longer draws an inner name-button border. Category counts move another
40px left (80px total) and use a fixed action track so editing never shifts them.
Saved inline category width is halved and Add is centered. All 106 affected
frontend checks pass. Synthetic browser measurements confirm identical category
count positions before/during edit, 3:1 Name/category field widths, centered Add,
whole-row History focus/selection and an 8px preview gap below the complete row.
No full suite, installed/live HA/device/credential access, deployment or commit.

## HA-003 collection/Settings row follow-up (2026-10-26)

Complete-row focus/dividers now align Saved, Deleted, History and Schedule.
Hover tooltips are board-only; help paragraphs preserve WPF newlines. Clicking
outside idle Saved/category edits cancels drafts. Settings Vestaboards have
focus/selection, and category rows have dividers, whole-row edit focus, counts
40px left, red name errors and retained-node confirmed reorders with reduced-motion
support. All 158 focused frontend checks pass. Synthetic browser review confirms
red category error focus, whole-row editing and category/Saved click-away cancellation.
Companion WPF Release build has zero warnings/errors; native Layout passes (31s),
including footer-gap and category button/count geometry regressions. Source text
and diff checks pass. No full suite, installed/live HA/device/credential access,
deployment or commit. Local synthetic review: http://127.0.0.1:8775/.

## HA-003 confirmation/focus follow-up (2026-10-26)

Plain carousel context edit/delete, hidden extra item paging, removed move/order
notice and whole-row selection/focus/hover align with the owner review. Category
and rename errors sit beneath the name field with invalid/red focus and fallback
theme color; local labels pin shortened WPF copy and edit board. Saved/permanent
deletion descriptions match WPF; permanent lists omit saved-board suffixes.
History uses Delete history? and the approved publishes description, with a
standard right-aligned footer. No mutation/receipt/protection changes. All 145
affected frontend tests and 155 WPF view-model tests pass; WPF build has zero
warnings/errors; the native Layout check also passes (22 seconds). Synthetic browser review
confirms category/rename error styling/placement and plain context actions.
No full suite, installed/live HA/device/credential access, deployment or commit.

## BACK-054 explicit acknowledgment backend (2026-10-26)

Windows now implements the approved local acknowledgment disposition: complete
live Library review, exact owner-bound one-use review, explicit confirmation,
fresh unchanged-stamp check and atomic protected persistence. Original evidence
and operation IDs remain; acknowledgment never means success/rollback or permits
original execution. New edits need independent fresh proposals and authority.
Later explicit lookup can add proven committed evidence without erasing the
acknowledgment. No HA wire/schema/provider/imported-contract changes. Windows
Release passes 36 Gateway and 43 selected integration tests with zero build/
analyzer warnings/errors. Extended isolated Windows/Python tooling passes all
seven cases plus 23 prerequisites; the new case uses actual HA catalog checks
after acknowledging a typed conflict. No full suite, Debug for this slice,
installed/live HA/TLS/device/credential access or activation. The prior ENG-009
intermittent harness hold remains separate. User-facing recovery review and
other acceptance gates remain before write UI/provider activation.

## BACK-054 terminal-recovery decision approved (2026-10-26)

Owner approved explicit user acknowledgment after a fresh trusted Library read
and review, retaining the original operation and recovery evidence. A durable
acknowledgment may release that original's local new-edit block; it cannot imply
success, rollback, cancellation or permission to retry. The parent
spec/home-assistant-library-mutations.md owns the policy. Implementation of the
user-facing acknowledgment/review remains required before activation; unresolved,
unacknowledged originals stay blocked. No Python transport, receipt schema, imported contract,
provider or write UI activation changes. Documentation/text validation only.

## HA-003 UI correction pass (2026-10-26)

Carousel rename uses a name-only popup; Saved metadata editing stays inline.
Duplicate/invalid save/category names receive red field and focus treatment.
Saved editors omit visible Name/Category headers while keeping accessible names.
History omits selection instructions, preview captions and selection counts;
selected/focused rows include actions. Scrollable board lists reserve balanced
scrollbar space. Settings uses Vestaboards. Local presentation overrides mirror
owner AppText edits; imported/generated contract snapshots remain unchanged.
All 150 affected frontend tests pass, as do changed JavaScript syntax and source
text/diff checks. No full suite, live HA/device/credential access or deployment.
Companion WPF build has zero warnings/errors and 154 view-model tests pass;
native smoke exhausted its existing 120-second timeout. The separate native
Layout scope passes (37 seconds), including popup/category footer, row geometry
and minimum editor fit; this partial evidence does not clear full native
acceptance. Local synthetic product UI: http://127.0.0.1:8775/.
Human review remains for popup keyboard/focus behavior, duplicate field treatment,
History selected previews, row action focus outlines and scrollbar spacing.

## BACK-054 isolated candidate interoperability (2026-10-26)

Explicit Windows test tooling drives the new stdio peer using the actual HA
candidate dispatcher and temporary guarded approval/Library SQL stores behind
synthetic principals/reviewer. Windows exercises its actual pairing-context and
receipt decoders, Resume/read/cache/history owners. Six cases cover edit payload/
date preservation, lost execution reply/fresh-Resume original lookup after later
edits, typed conflict, revoked sessions, catalog/version mismatch and lost Prepare
acknowledgement without replay. Parent owns process lifetime and disposable paths;
no production dependency, provider default, imported lock or protocol change.
All 49 focused peer/client/mutation Python tests and Ruff pass. Windows Release
and Debug each pass six interoperability cases and 13 focused tests, with zero
build/analyzer warnings/errors or failed/skipped tests. Three unchanged Debug
interop repetitions also pass.
One preliminary normal-edit assertion failure did not recur after adding phase
diagnostics; its cause remains unproven and stays a diagnostic acceptance hold.
No full HA gate, full suite/Strict, installed/TLS/WebSocket or restart/restore
acceptance, UI, live data/device/credential access or deployment. Terminal recovery
policy remains a parent TODO BRAD decision before write UI activation.

## HA-003 Library board context menu simplification (2026-10-26)

Board context menus offer lowercase edit/delete for saved records/replacements,
delete only for ordinary bundled originals, and no actions for protected Color
Field. Move to new category and Item up/down are removed; category ordering
remains separate. Saved context edit uses the existing inline Saved row editor.
Updated menu/removed-action regression expectations; frontend tests and visual
verification were not run. The companion WPF CA1822 fix passed the repository's
build-only Release workflow with zero warnings/errors; no test suite was run.

## HA-003 Schedule/History/composer presentation follow-up (2026-10-25)

Schedule rows show board name above a 10px-indented date/time, with recurrence
and state beside the first line. Selecting the summary reads the captured
message through the existing guarded schedule get request and expands a preview
inline; it does not edit or publish. History titles omit `Published to ` while
retaining observed-source wording. Composer alignment buttons are centered
vertically beside the transition dropdown. Builds, tests and visual verification
are unrun at the owner's request; earlier evidence is historical.

## HA-003 Library presentation follow-up (2026-10-25)

Source changes add inline carousel name editing for saved boards/replacements,
pin local `edit` / `Color Field` labels, improve Saved cancel contrast, and align
Deleted category/origin/actions with a 25px origin-to-trash gap and indented
`deleted: ` date beneath the name. Imported contract snapshots are unchanged.
History dates also use Saved's 10px indentation beneath the row title.
Builds, tests and visual verification remain pending: the owner requested no
builds or tests in this pass. Earlier validation results below are historical.

## BACK-054 exact-session typed mutation route (2026-10-25)

The existing candidate client carrier routes strict prepare/execute/lookup to
the original retained Library mutation session after same-socket Resume and read
admission. Fixed correlated failures contain no private names/upstream text and
still require fresh delivery authority. The provider guard participates in the
loop precommit check; Library shutdown retires its registered memory permits.
Temporary-SQL tests cover committed original lookup/replay, conflicts/mismatch,
provider replacement, shutdown, cancellation drain and missing Resume. Windows
now binds its protected bounded history to an exact Resume and application
credential lifetime. Default provider activation, UI and live/installed acceptance
remain gated; source contracts/locks and schema are unchanged. Parent TODO.md owns
priority and terminal recovery/retention decisions. The pinned complete offline
foundation gate passes all 1,080 tests in 549.923 seconds, including six new route/
SQL/cancellation/provider cases, with no failures/skips and lint/format/text/
contracts passing. The explicit 49-case source corpus remains unchanged and
passes its hash-bound checker. Windows Release/Debug each pass 363 Gateway and
63 selected integration cases. No live data/HA/device access, deployment, UI,
commit or push; installed interoperability and full release gates remain separate.

## BACK-054 portable mutation candidate (2026-10-25)

Independent Python/.NET codecs validate bounded original prepare/execute/lookup
requests and correlated prepared/pending/committed/fixed-failure metadata. The
explicit hash-bound checker agrees with the parent 49-case original-byte corpus.
Temporary-SQL tests verify actual reservation and original committed result
serialization even after later edits. No runtime write decoder routing, provider,
UI, contract import, schema change, credentials or live HA/device access. Windows
has restart-validatable recovery metadata; protected storage/retained dispatch and
carrier integration are the next BACK-054 slices. Parent TODO.md owns priority.
The pinned complete offline foundation gate passes all 1,074 tests (245.027
seconds), including five new codec/SQL cases, with no failures/skips and lint,
format, text and contracts passing. The explicit checker passes all 49 parent
cases at source SHA-256 2f7ac3c43d570d6abb0e289fc0e23976c56c37ae0dad7eb877111eeab355f09a.
Windows Release and Debug each pass 338 Gateway tests; its remaining branch/
aggregate coverage and installed gates stay open. No commit or push.

## BACK-054 host-only online saved edits (2026-10-25)

The explicit mutation owner supports saved rename/move/atomic name-category edit
through the retained Library worker. GatewayClientConnection requires explicit
Resume plus its successful original-stamp read for new prepare/execute work.
Existing receipt rows bind the original proposal/snapshot to the server actor,
approval epoch and coordinator identity. Reconciliation can retrieve the original
committed result after later edits; pending lookup never executes. SQL uses a
bounded fresh loop recheck and one-use precommit permit, retired by principal,
pairing, coordinator or session invalidation. Cancellation keeps the SQL worker;
revocation before claim rolls back without poisoning the Library. Tests use
synthetic principals and temporary SQL only. No UI, wire write decoder, Windows
writer, provider activation, migration or live HA/device work. Parent
spec/home-assistant-library-mutations.md owns behavior and remaining gates.
The pinned full offline foundation gate passes all 1,069 tests (206.450 seconds),
including 16 new mutation/owner/session cases, with zero failures or skips and
lint/format/text/contracts passing. No .NET build, installed HA, HACS or device
validation is claimed. No commit or push.
Next BACK-054 slice: independent portable mutation codecs/vectors and Windows
durable original intent/token recovery before enabling the client write carrier.

## HA-003 explicit catalog-five to six upgrade and rollback (2026-10-25)

The package-owned offline content_admin CLI adds inspect-catalog, upgrade-catalog
and rollback-catalog, with explicit paths, identity/generation pins, stopped-host/
closed-client declarations and confirmation. Legacy admission pins the exact
committed schema-five SQL. Upgrade verifies a private native backup including WAL,
holds its read snapshot/path stamps through source COMMIT, and adds only the new
empty date table plus one generation increment in a fully validated transaction.
The inverse proves every prior row unchanged and refuses later edits, receipt
allocation, Current changes or deletion metadata. Exact lost-reply/crash retries
reconcile rather than repeating changes. No old deletion times are invented.
The synthetic tests cover populated records/links/receipts/Current, pending work,
backup failure/loss, mismatched/stale/corrupt inputs, WAL and seven abrupt-exit
boundaries. The pinned full offline foundation gate passes all 1,053 tests
(213.866 seconds), including 18 new maintenance/CLI/crash/WAL/compatibility cases,
with lint/format/text/contracts and no failures or skips. docs/CATALOG_UPGRADE.md owns the
operator runbook; ordinary startup still never migrates or resets. No live data,
credentials, HA/device access, install, commit or push. Installed/Linux upgrade
acceptance remains separate; parent TODO.md owns the next BACK-054 slice.

## HA-003 / WPF-014 Library review corrections (2026-10-25)

Carousel name editing applies to saved boards/replacements only. Color field has
no delete button/context actions and direct hide is rejected, including category
deletion (the original moves to Saved). Delete/overwrite are locally pinned
lowercase; imported label evidence is unchanged. Settings category editors put
cancel before right-aligned save. Saved/Deleted metadata use explicit recent
keyset paging, independent of carousel rank, and share category placement; Deleted
shows the actual indented deletion time, leaving legacy undated records undated.
Fresh catalog schema six retains original deletion times transactionally. Ordinary
startup rejects earlier catalog stores; the explicit maintenance owner above
upgrades schema five. Legacy
schema-four stores keep their existing owner. No automatic migration/reset.
Browser review found and corrected stale references to the retired separate Save
category-add button. Crash fixtures now decode catalog JSON explicitly as UTF-8,
including isolated children with a cleared environment. The pinned offline gate
passes all 1,035 tests (275.020 seconds), including lint/format/text/contracts;
exact Node 24.19.0 passes all 517 frontend tests, with zero failures/skips.
Browser review opened the actual page, loaded Library, verified Color field's
missing delete action, saved two fictional boards in chronological order, opened
and cancelled carousel rename and inline Saved edit, and archived a test save.
Deleted showed its actual indented deletion date and separate category. A reload
retained synthetic saves/deletions; normal HA restart/installed proof is separate.

Current working-tree visual review: http://127.0.0.1:8775/ (product components,
disposable synthetic Library only). Owner checks: carousel rename/cancel for user
records, no Color field actions, lowercase delete/overwrite, Saved cancel, category
cancel/save order with stable counts, newest Saved/Deleted ordering across page
boundaries/reload, and matching category/deletion-date placement for user and
bundled rows. Check normal/narrow/minimum sizes, keyboard focus and clipping.
Parent TODO.md owns WPF badge/dropdown/DPI checks and remaining slice priority.
No live HA, credentials, devices, install, commit or push.

## BACK-055 explicit Windows pairing controls (2026-10-25)

The existing dedicated client carrier adds bounded read-only proposed installation/
approval-base inspection. The independent normal HA administrator browser has an
explicit inspect installation action for comparison with the Windows confirmation;
neither inspection approves a request, initializes a provider or activates grants.
Windows now composes protected first-pair identity, original intent/receipt storage,
independent HA approval plus manual lookup, explicit Resume/unpair/disconnect and
credential replacement drainage. The pinned foundation gate passes all 1,033
tests (210.994 seconds), including lint/format/text/contracts, with zero failures
or skips. Exact Node 24.19.0 frontend validation passes all 515 tests, including
explicit read-only installation display and stale browser fencing. All nine
shared inspection cases agree by explicit source/hash. Parent Release/Debug each
pass 331 Gateway and 101 selected isolated integration tests with zero build/
analyzer warnings/errors or skips, including the loaded production WPF resource/
binding check and durable failure/restart/lifetime cases. New Gateway context/
receipt paths have 100% line/branch coverage in both configurations; aggregate
parent coverage still holds full Strict/release validation. Both repositories'
text/diff checks pass. Next BACK-054: shared Library/cache presentation, then
online edits and BACK-056 ownership presentation.
No production checkpoint provider/path/migration, imported lock, credential/device
access, installation, commit or push. Existing parent coverage/installed holds remain.

## BACK-055 retained Library-read transport bridge (2026-10-25)

The existing client command now routes strict read-only page requests through the
same socket's explicit Resume, live principal/content/coordinator lease and the
retained Library worker. First-page stamp pinning, exact continuation metadata,
Library owner/service replacement and post-await revocation checks fence delivery.
Windows adds the corresponding typed retained request and validated session/cache
bridge; WPF service exposure requires a current Resume. No default provider,
write, automatic reconnect, production path, imported lock or capability change.
The pinned foundation gate passes all 1,027 tests (286.006 seconds), including
lint, format, text and contract checks, with zero failures or skips. All five
shared request cases agree by explicit source path/hash. Parent Release/Debug
each pass 326 Gateway and 78 selected isolated integration tests, with zero build/
analyzer warnings/errors; new Gateway request/read paths have 100% line/branch
coverage. Both repositories' text/diff checks pass. No frontend code changed.
Next: explicit pairing/Resume controls, then shared Library
presentation and online edits. Parent aggregate Gateway coverage, checkpoint
independence/migration and installed HA/WSS acceptance remain held. No real key,
device, commit or push.

## BACK-055 Windows retained Resume/application service (2026-10-24)

The parent adds an explicit saved-context Resume owner over one retained protected
connection, immutable local lease, and credential-store-backed Windows adapter.
The actual WPF connection service now retires/drains explicit Resume work before
replacement Save and store disposal, without startup/Save auto-Resume or new UI.
Known local currentness does not prove unobserved HA role/token freshness; server
principal/grant checks remain required on every read. No Python runtime, browser
UI, shared frame, import/lock or production provider changes.

Parent Release and Debug each pass 318 Gateway tests and 50 isolated Windows/WPF
integration tests with zero build/analyzer warnings/errors or skips. New Resume
context/lease/owner classes have 100% line/branch coverage in both configurations.
Explicit close has deterministic cancellation coverage before linked callbacks.
The parent still holds full Strict/release validation for existing aggregate
Gateway coverage gaps in unchanged intent/journal/stamp codecs; no floor or guard
was weakened. All 65 selected HA server regressions and 47 shared Resume cases
pass, and both repositories' text/diff checks pass. Next BACK-055: Library-read session/stamp/
application wiring and explicit pairing/Resume controls. Production checkpoint
independence/migration and actual HA/WSS remain gates. No real HA/device/key,
installation, commit or push.

## BACK-055 explicit checkpoint management (2026-10-24)

Added browser-owned Inspect / Review / Confirm recovery and coordinator activation
over the existing configured guarded host. Inspection explicitly retires admission;
no first use, seed, migration, restore blessing, approval replay or client Resume is
introduced. Exact host/coordinator generations, metadata, reviewer and one-use
confirmation pin the decision. Recovery only settles the prepared successor and
closes an uncertain marker only for its exact known proposed hash. Reviewer
revocation/precommit checks fence checkpoint SQL settlement; cancellation/late
invalidation cannot leave active admission. Product Settings controls reuse the
fixed footer, unchecked consent and manual reinspection, with no notifications.

All 13 new maintenance tests and 188 selected gateway regressions pass. All 513
frontend tests pass with exact Node 24.19.0 and the unchanged permission/no-warning
gate; PATH's updated bundled Node initially failed preflight, then a retained
matching runtime was selected for this process only. No install/pin/gate changes.
The first complete pinned foundation gate passed all 1,020 tests (253.070 seconds).
A source review then found the private preview's static module list lacked the
management components; both are now included/versioned, with a synthetic archive
regression. All eight package tests pass. The final complete pinned offline gate
passes all 1,021 tests in 265.080 seconds with zero failures/skips, including
lint/format/text/contract checks; all 513 pinned frontend tests pass on the final
source tree. Both repositories' text/diff checks pass.
An actual-HA malformed-checkpoint
dispatch test is authored but unrun in this Windows/socket-free lane; no fresh
computed checkpoint-state min/max/theme/focus acceptance is claimed: the attempted
computer-use/browser attachment returned no available browser. No .NET
runtime changes, real HA/device/key, production provider/path choice, imported lock
change, commit or push. Next BACK-055: retained Windows Resume/application
composition, then Library-read wiring. BRAD: checkpoint placement/restore
independence and explicit format migration remain installation gates.

## BACK-055 Windows Resume framing and shared candidate vectors (2026-10-24)

The parent now has immutable typed Resume decoding, explicit saved-context
request construction and exact result comparison over the existing opaque
carrier. Independent Python matching and an explicit path/hash checker consume
the same shared candidate without copying imported fixtures or changing locks.
Neither codec sends commands, consumes callbacks, establishes trust or activates
grants; retained Windows Resume/application composition remains a separate gate.

All 47 shared cases pass in both independent implementations. The 21 focused
Python matcher/adapter regressions pass. Parent Release analyzer build has zero
warnings/errors and all 301 Gateway tests pass in both Release and Debug; the two
new classes have 100% line/branch coverage in both configurations. Parent .NET
evidence is Focused, not full-solution Strict; collectors noted existing TRX result
replacement. The complete pinned HA offline foundation gate passes all 1,007 tests
in 263.798 seconds with zero failures/skips, including lint/format/text/contract
checks. Both repositories' text/diff checks pass. Actual HA/WSS acceptance remains
unverified.
No real HA/device/credentials, production activation, frontend changes, imported
lock changes, commit or push. Next BACK-055: checkpoint activation/recovery
management and retained Windows Resume/application composition, then Library-read
wiring. BRAD: production checkpoint placement/restore independence and explicit
format migration remain installation gates.

## BACK-055 retained client command and Resume framing (2026-10-24)

Implemented admin-only vestahome/gateway/client with exact opaque inner-string
admission and one retained dedicated principal/controller per socket. Describe
and original-principal receipt lookup use existing guarded session dispatch.
The explicit candidate Resume envelope carries exact saved history/identity
revision; bare Resume and changed incarnations are rejected. Pair/Unpair only
stage independent browser review and return correlated uncertainty, never approve,
commit, activate or permit replay. Disconnect/cancellation/invalid authority and
provider replacement close owners/grants; binding/dispatch is serialized, bounded
and late private replies are suppressed. Setup creates no provider/path/capability.

All 17 new framing/adapter tests and 175 selected gateway regressions pass.
The final pinned offline foundation gate passes all 1,003 tests in 465.255 seconds
with zero failures/skips, including lint/format/text/contract checks. Both
repositories' text/diff checks pass. Three
actual-HA dispatch tests are authored but unrun in this Windows/socket-free lane.
No frontend or .NET runtime changes, live HA/device, real keys, imported locks,
provider activation, commit or push. The new parent candidate documents framing,
not frozen cross-platform parity. Next BACK-055: typed Windows Resume framing and
shared vectors, explicit checkpoint activation/recovery management, then Library-
read application wiring. BRAD: production checkpoint placement/restore independence
and explicit format migration remain installation gates.

## BACK-055 independent management review UI/adapter (2026-10-24)

Implemented a normal-browser administrator reviewer distinct from dedicated
clients, a bounded staged request/two-step server review owner, and the product
Settings / VestaHome consent/Review/Approve panel. The registered management-only
command retains one browser identity across messages and defaults to constant
unavailable without an explicitly configured provider. Setup creates no gateway
store/path or pairing capability. Client tokens cannot self-approve; confirmations
cannot transfer to another browser. Both client and reviewer fence precommit and
private delivery. Replacement/stop retires admission, and lost/cancelled approvals
stay uncertain without replay or silent repair. Existing original receipts survive.

All 17 new foundation tests, 158 selected gateway regressions and all 507 frontend
tests pass; lint/format pass. The first full gate ran 986 tests but had one
content_backup_timeout error; all 34 unchanged content-backup tests then passed
in focused discovery (40.687 seconds). No timeout/gate or backup source was changed;
the cause remains unproven. The final complete pinned rerun passes all 986 tests
in 608.941 seconds with zero failures/skips, including lint/format/text/contract
checks. Two actual-HA decorator/dispatch tests are authored but not executed in
this Windows/socket-free lane. No fresh rendered browser/theme/size acceptance:
browser/computer-control tools are unavailable in this session. Official pinned
HA browser connection/token source was reviewed; no real HA/key/device was used.
Next BACK-055: exact client mutation/Resume history framing and registered client
adapter, explicit checkpoint activation/recovery management, then Library-read
application wiring. BRAD: production checkpoint placement/restore independence
and explicit format migration remain installation gates. No .NET runtime or
imported-lock changes, production provider activation, commit or push.

## BACK-055 connection-bound session dispatch (2026-10-24)

Implemented internal retained ledger snapshots and a trusted connection/session
controller for Describe, original-principal receipt lookup and explicit Resume.
Resume requires a separately confirmed full identity/history plus exact durable
user/token/client/epoch/scopes/boards. It changes no durable row. Grants bind to
the exact principal/connection and coordinator generation; reconnects must Resume,
and an old connection's close cannot remove its replacement's grant. Pair/Unpair
submissions cannot self-approve through dispatch. Corruption/cancellation/revocation
deny private delivery; snapshots use the guarded host's existing worker owner.

All 18 new session tests and 141 selected gateway regressions pass, including
actual isolated SQLite/principal composition, post-Unpair receipt lookup,
reconnect, suspend/reactivate, retained cancellation and wrong-thread cleanup.
A read-concurrency review additionally keeps the pinned checkpoint visible during
read-only work and rejects busy writes before review consumption. The initial
full gate was deliberately stopped before changing inputs for that fix. The final
pinned offline foundation gate passes all 969 tests in 312.148 seconds with zero
failures/skips, including lint/format/text/contract checks. Both repositories'
text/diff checks pass. No production command family,
HA setup hook, management UI, capability, path, automatic Resume or imported-lock
change. This is the session-controller portion of the requested management/
dispatch slice, not installed HA dispatch or completion of BACK-055.
Next BACK-055: trusted management UI/independent reviewer lifetime, exact Resume
history framing and actual HA adapter registration, then the Library-read bridge.
BRAD: checkpoint placement/restore independence and explicit format migration
remain installation gates. No live HA/device, real credentials, commit or push.

## BACK-055 guarded pairing commits/recovery (2026-10-24)

Implemented the host-only GuardedLedgerHost composition over a distinct prepared
checkpoint format. Exact trusted review consumption precedes synchronous read/
grant retirement. One retained worker prepares independent before/after hashes,
holds the checkpoint writer lock across the ledger CAS and settles only an exact
observed hash. Explicit recovery never replays approval or activates authority.
The worker precommit fence rechecks principal/installation/stopped generation on
the event loop and claims a one-use memory permit bounded by principal expiry.
Revocation/cancellation before claim denies commit; later invalidation suppresses
private delivery without discarding the durable original receipt.

All 24 new focused tests pass, including Pair/Unpair, competing store locks,
lost preparation/ledger/final-checkpoint replies, restart-object recovery,
revocation after SQL update, expiry, cancellation before/after commit and retained
stop ownership. Recovery settles only the prepared successor hash: an old hash
after uncertainty cannot distinguish an absent commit from stale restore and
stays blocked for explicit management. A restart-object test proves restored
pre-Unpair approvals cannot be resurrected. Partial native first-use state also
remains unavailable/preserved, not silently repaired. The final pinned offline
foundation gate passes all 951 tests with zero failures/skips (658.304 seconds),
including lint/format/text/contract gates. All 123 selected gateway regression
tests also pass. Both repositories' text/diff checks pass. This is offline
foundation evidence, not installed HA, HACS, device or release acceptance.
No .NET runtime changes, imported contracts/locks, endpoint/UI activation, real
HA/device/credentials, production paths, commit or push. Next BACK-055: trusted
management UI and HA command/Resume dispatch, then the approved Library-read
bridge. BRAD: production checkpoint location/restore independence and explicit
format migration must be reviewed before installation. BACK-055 remains open.

## BACK-055 trusted checkpoint/review management (2026-10-24)

Implemented a distinct explicit-path checkpoint SQLite format/provider and a
retained management owner. The required first-use decision comes from trusted
management, not file absence. Known missing, corrupt, partial and foreign state
cannot become empty/fresh state. Exact CAS and next-generation-only advancement
reject rollback, same-generation replacement and silent history changes. Reads
create nothing and expose no expectation until complete; every I/O operation
retires coordinator admission. Confirmation consumes an exact one-shot object;
cancel/close retain actual writes and suppress stale publication until reread.

Trusted pairing reviews now bind the independent checkpoint, current coordinator
generation, live dedicated principal, outer operation/client/history/challenge,
exact independently approved scopes/boards and expected/proposed immutable ledger.
Pure proposal validation rejects stale bases and duplicate operations, without
persisting a ledger or activating grants. Copied/replayed/retargeted reviews,
revocation, suspension/reactivation and changed expectations cannot be consumed.
Cancelled cleanup still retires reviews; final lease/principal checks protect
against reentrant expectation callbacks.

All 27 new focused tests pass, including durable CAS/lost-commit behavior,
restart, stale/same-generation ledger restore and real checkpoint/coordinator/
principal composition. The full pinned offline foundation gate passes all 927
tests with no failures/skips; lint, formatting, text and diff checks pass. No installed
HA, endpoint, management UI, runtime-grant activation, automatic path selection,
credential access, imported-lock change, commit or push. BRAD: actual production
checkpoint location/restore independence must be reviewed; lexical separation
does not prove independent backup history. Guarded ledger/checkpoint commit,
uncertain-result recovery and worker precommit fences must precede HA dispatch
and the Library-read bridge. BACK-055 remains incomplete.

## HA-003 / BACK-074 continuation (2026-10-24)

Color field remains protected against replacement and rename-to-name even while
deleted; physical boards cannot claim Playground. Save Board uses the shared
category Add footer and indented fields. Inline category focus clearance and
Add category spacing now match the requested treatment. Flagship rows use equal
grid tracks; confirmed Saves briefly overlay green/check feedback without size
changes, with stale/error/uncertain outcomes excluded. Diagnostics Refresh uses
the common far-left position. Add Board starts with WPF-style Vestaboard, disabled
Note/Note Array cards and a separate use playground action. HA remains silent.

All 500 frontend tests and the full 900-test offline foundation gate pass, with
pinned lint/format/text checks and no failures or skips. Two old regression
fixtures now honor Color field's protected-name rule. WPF passes 223 selected
tests including its full native startup smoke with a zero-warning/error Release
build; the parent TODO owns its detailed evidence. Browser-control tools were
unavailable for a fresh rendered HA review in this resumed session.
Live HA/runtime and final rendered
browser/theme/DPI acceptance remain pending; no real keys/devices, production
data, imported-lock changes, commit or push.

## HA-003 board/settings/recovery parity follow-up (2026-10-23)

Owner follow-up: full Add Board setup parity is now approved, with HA silent.
The production config flow/UI now carry name, appearance, native Area and
automatic-read setup, explicit hostname resolution, emailed-token enablement,
new-key backup and read-verified Save. Initial native preferences are projected
idempotently; later edits retain the existing journal. Only newly issued keys
are offered for backup; stored keys are never returned. Uncertain enablement
aborts instead of inviting an automatic retry. Actual Library Saved/Deleted
hover placement (not only the shared History helper) now avoids row actions and
suppresses duplicate inline previews. Diagnostic refresh success text is quiet.
The three old restore assertions expecting active replacements to become trash
now check the approved active revised copy, payload and category preservation.
The full offline foundation gate passes 898 tests with pinned lint/format/text
checks; actual-HA/runtime acceptance remains pending. New actual-HA flow tests
are authored but not executed on Windows; they belong to the isolated Linux lane.

Boards now render identity text and right-side room/location headers without a
redundant Playground label. The editor uses matching symmetric body/control
insets, focus clearance, WPF-style compact BLACK/WHITE samples and pinned
`save board`. Native setup separates API selection, address and authentication;
Back clears entered keys; discovery/authentication use the real native flow.
The full setup extension above supersedes the earlier existing-key-only scope.
Counts are right aligned, Saved focus includes category, edit focus is isolated,
dropdown Add is centered/button-styled and hover previews avoid recovery actions
or defer to an existing inline preview. Popup refresh is far left, including
Settings/Library footer wrappers. Routine Settings/category/schedule/restore
success text is quiet; storage warnings, errors, tests and uncertain-outcome
guidance remain. Restore confirmations require an active replacement conflict;
the authoritative original-review generation/revision fence remains required.
All pinned frontend checks pass with no failures/skips/cancellations/todos;
text/diff checks pass. Isolated rendering confirms the changed views and setup
navigation; all edits/setup were cancelled without credentials or publishing.
WPF's focused/native evidence is in the parent TODO. No live HA/device/production
data, imported-lock changes, commit or push. Installed/theme/DPI acceptance remains.

## HA-003 adjacent button / parity follow-up (2026-10-23)

Filled adjacent action edges now match their own unfocused fill, with a standard
44px destructive fallback and explicit 36px compact rows. Deleted hover no longer
draws a misleading name-only inset inside the bundled focus group; the extra
50px action gap remains. Alignment uses WPF's geometry bounds/22px size/1.4px
rounded stroke. Saved is omitted from Settings category management, not removed
from data/pickers. Schedule/History tabs use Library's pill treatment. Restore
dialogs share single/bulk copy with WPF and omit "nothing is published".
All 486 pinned frontend checks pass with zero failures/skips/cancellations/todos;
text/diff checks pass. Isolated product rendering confirms matching 36px recovery
actions and 44px standard actions, same-fill borders, grouped bundled focus,
Saved omission and rounded Schedule tabs. Single and mixed restore reviews show
the pinned copy/bullets and were cancelled without mutation. WPF validation is
tracked in the parent TODO. No live HA, key, board, publishing, commit or push.
Imported locks are unchanged. Broader device/theme/DPI acceptance remains open.

## BACK-055 portable Library response (2026-10-23)

Host-only portable SQL reads emit bounded v1 categories/boards with request,
catalog and coherent snapshot correlation. The independent strict Python reader
agrees on all 30 explicit parent original-JSON cases. Actual authorized SQL
paging and prior read/identity/worker coverage pass all 62 focused tests.
The Windows reader and memory-only atomic cache pass the parent Release analyzer
build with zero warnings/errors and all five focused tests without skips.
No endpoint/capability, durable cache or production WPF
binding is enabled. Next: trusted management/runtime composition, then BACK-054
protected persistence and explicit cache viewing/adoption. No live HA/key/board.
The current broader HA run was interrupted after exceeding fifteen minutes
without returning a result; no full-suite pass is claimed. The preceding
completed full HA gate has three restore-expectation failures.

## BACK-055 Library-read worker integration (2026-10-23)

The authorized read session now composes with LibraryService's existing busy gate,
retained worker and shutdown drain. One read-only catalog transaction captures
logical pages/payloads and collection/generation/catalog binding. Continuations
and point fetches reject changed snapshots; legacy stores are not migrated.
All 61 focused read/identity/worker tests pass, including ten new temporary SQL
integration tests. Lint/formatting pass. The full pinned gate runs 888 tests:
885 pass; the same three prior archive-expectation assertions fail in
test_catalog_wire and test_library_bulk_recovery. All 33 explicit parent stamp
cases still agree; no new read-path failure. Prior HA-003 restore-test failures
are not resolved by this slice. No endpoint/capability is
registered; Python handoff bytes are not a portable response contract. Next:
portable page schema/vectors and .NET validation/correlation, trusted management/
runtime composition, then BACK-054 cache/adoption. No real HA/key/board, commit/push.

## HA-003 Deleted row action placement correction (2026-10-23)

The bundled marker now has its own column before the existing right-hand
Delete/Restore group, rather than forcing that group onto a new line. Narrow
layouts retain the marker immediately left of right-aligned actions below the
name. This is presentation only; recovery and selection behavior are unchanged.
Owner follow-up adds 50px after a visible bundled marker, in addition to the
existing row gap, while leaving Delete/Restore anchored at right. Empty user-board
marker columns receive no additional margin.
The name/category and bundled badge now share one focus group; Delete/Restore
remain outside its outline. The extra 50px gap is outside that focus group.
All 481 pinned frontend checks pass and git diff --check passes. Rendered confirmation remains
pending because the prior Firefox computer-use session was policy-blocked.

Parent roadmap: VestaHome RMAP-006 / HA-001–003 / SPEC-006. This file tracks only
Python delivery; VestaHome TODO.md owns cross-product priority and decisions.

## Shared Library delivery scope (owner choice 2026-10-23)

The first BACK-055 connection-only slice is now implemented in source: a registered
constant-descriptor check on HA's existing authenticated WebSocket channel, wired
to Windows Test HA access after token authentication. See the checkpoint below;
this is not yet Library access, download/cache delivery or installed acceptance.

Initial BACK-054 delivery is online shared Library editing plus read-only cached
viewing while HA is unavailable. Target one LAN-only HA/VestaHome Assistant
installation and 2–3 WPF clients, with no Internet relay or exposure. Standalone
operation and drafts remain independent; reconnect refreshes the cache before
shared writes, with no offline shared-edit queue or automatic local-content upload.
Parent BACK-076 retains full offline editing/reconciliation as owner-deferred
future work, not a first-delivery gate. BACK-055 secure connection/compatibility
and BACK-056 state/UI work remain necessary. The narrowed contracts and first
connection-only check are recorded below; trusted Library-read admission and cache
delivery remain separate next slices, not expansion of offline Library intents.
Existing schedules/credentials and deferred work are unchanged.
The contract-narrowing pass now explicitly separates parent initial acceptance
from preserved BACK-076 design/acceptance. Existing schemas, imported lock hashes,
vectors and reusable components/tests are retained; no offline edit machinery is
automatically composed or required for initial feature acceptance. Common online
authorization and uncertain-request receipt recovery remain active. Next is the
Library-read identity/authorization and snapshot contract before cache delivery.
This Library scope decision implies no live authorization or completed sync.

## BACK-055 minimal authenticated connection check (2026-10-23)

Implemented `vestahome/connection/check` with a completed-current-setup marker and
fresh dedicated administrator principal checks. Replacement setup, shutdown,
revocation and cancellation cannot emit a successful descriptor; callbacks always
close. The exact descriptor exposes product, connection version and only
`connection-check-v1`, never identities, content, permissions or Library readiness.
No persistent store, client registration, offline queue or mutation was enabled.
The WPF client performs one check after auth on the same protected socket/deadline;
incompatible results block explicit connection Save and preserve existing settings.

All 31 explicit parent response cases agree in independent .NET/Python readers.
Nine isolated Python tests cover the codec, fresh principal, lifecycle and actual
source decorator/registration order. The full pinned offline gate passes all 861
tests without failures/skips; lint/format/text/contracts pass. Parent Release
gateway and connection/discovery focused tests pass; see parent TODO for final
counts and evidence. The actual HA decorator/dispatch regression is authored in
tests/ha/test_gateway_connection.py but not executed on this Windows offline host.
No real HA, credentials, board, installed TLS/browser/native UI, full Strict,
commit or push. BACK-055 as a whole remains incomplete. Next is the trusted
Library-read identity/authorization and snapshot contract before BACK-054 cache
delivery, not BACK-076 offline shared-edit composition.

## BACK-075 Library double-click shortcuts (2026-10-23)

Implemented for Graphics carousel cards and Graphics/Saved board previews using
the existing revalidated Playground load. Deleted, unresolved, stale, editing and
disabled targets remain ineligible; Saved name/metadata double-click still edits.
An in-flight first-click selection may retain a double-click only for the exact
row/session/view/generation. Failed or obsolete reads cannot load another board.
No publish, Library mutation or new transport was added. Eight new isolated
frontend tests and all 477 frontend checks pass; the full pinned offline gate
passes all 852 tests without failures/skips. Parent Release analyzer build and
partial Layout native smoke also pass, including WPF interaction routing.
Owner rendered/browser acceptance remains open; no installed HA, physical device,
real credentials, full release validation, commit or push. Parent TODO.md owns
cross-product status and priority.

## Current BACK-055 offline exchange checkpoint (2026-10-23)

Independent strict mutation/Describe/failure decoders now consume the parent's
candidate envelopes. Exact kind-dependent fields, original-byte admission,
history/operation identity and inner request/review/receipt comparisons preserve
the existing pairing invariants. Resume is not a durable mutation; Describe is
correlation only. Constant bounded failures expose no grants/raw errors and never
prove rollback or authorize replay. Trusted host review must bind the entire
outer intent, not merely an inner review ID. No emitter, HA command/adapter,
durable client intent store, callback consumption, grant activation or sync added.

Six new isolated tests and the full pinned offline gate (852 tests) pass with no
failures/skips; lint/format/contracts/text/diff checks pass. The explicit-path/hash
checker passes all 97 shared exchange cases without importing contracts or
changing the lock; prior 52 pairing-wire and 35 reconciliation cases still agree.
Parent Release/Debug analyzer builds pass all 234 gateway tests in each with zero
warnings/errors and measured 100% line/branch coverage. This is not installed HA,
TLS/device/native UI or full release acceptance. No real keys, commits or push.

Parent TODO.md owns sequencing under the later online-only scope decision, not
the older proposed offline retained client exchange/callback item. Common
uncertain online-operation ownership/recovery remains required. Independent
checkpoint persistence/advancement and
lost-commit recovery, current-authority/precommit/delivery orchestration, runtime
grant retirement, trusted full-envelope review, retention and installed adapters
remain gates. Existing private metadata owners still admit no mutable composition
or endpoint through this codec alone; BACK-055 is not complete.

## HA-003 narrow Library carousel follow-up (2026-10-23)

The Graphics track keeps 128px minimum cards and single-line names with full-name
tooltips/accessibility labels. Arrows reveal each admitted card before advancing
the existing four-card window; Previous opens the prior window at its right edge.
Scroll/resize updates edge availability; keyboard selection reveals its row.
Selection, detailed preview, rail sizing and the four-payload bound are preserved.
All 469 pinned frontend checks pass with no failures/skips/cancellations/todos.
The pinned offline foundation gate also passes all 846 tests with no skips;
lint/format, contract, text and diff checks pass.
Rendered product review with synthetic data reproduced 27.5px previews at a
600px dialog before the fix and measured 112px afterward. Card-aligned Next and
keyboard selection were checked; the 960px layout retained four equal cards.
This is local product rendering, not installed HA, device or owner acceptance.
The wider WPF/HA comparison and prior modal final-render review remain separate.

## Earlier BACK-055 offline coordinator/history checkpoint (2026-10-22)

Explicit integration-owned identity initialization, stable coordinator/CAS history
rotation and independently supplied exact identity/ledger checkpoint validation
are implemented. Missing first use creates no metadata. Corrupt/partial/foreign/
missing observed state never regenerates; a known independent expectation prevents
reinitialization after local metadata loss even across restart. Activation requires
explicit reconciliation. Stale/same-generation replacement, changed expectations,
suspension, shutdown and cancelled/obsolete completion cannot silently activate.
One owner reserves its installation token and both paths until actual I/O drains,
including when a caller cancels or selects new directories for the same token.
History rotation preserves old receipts without rebinding them. Trusted management
reads create/activate nothing; the validated-identity getter is not Describe/auth.

40 new isolated tests and all 154 focused Python gateway tests pass. The final
full pinned HA offline gate passes all 846 tests with no failures/skips; pinned
lint/format, text and diff checks pass after the installation-token refinement.
All 35 shared reconciliation cases pass via explicit path/hash without changing
imports/lock. Parent Release Gateway passes all 227 tests with zero compiler/
analyzer warnings/errors and measured 100% line/branch coverage. No live HA, keys,
devices, native UI, commits or push. This is not installed or full release acceptance.

The expected-checkpoint source is a trusted independent seam, not an implemented
production persistence provider or a checkpoint copied from the same backup.
Do not compose mutable ledger work before independent checkpoint advancement,
lost-commit reconciliation and current-authority/precommit orchestration. No
production identity/Describe adapter, grants, endpoints, pairing UI or sync added.
Next bounded BACK-055 item: reviewed mutation/Describe/failure candidate envelopes
and offline codecs. Parent TODO.md owns cross-product priority and remaining
production checkpoint, restore, runtime grants, retention and installed gates.

### Earlier offline ledger checkpoint

The separate version-two private approval/receipt ledger is implemented without
v1 migration, production paths, setup/commands, runtime grants or pairing UI/sync.
One SQLite expected-generation transaction saves the approval change and exact
original receipt together. Permanent retired markers deny operation-ID reuse;
local capacity exhaustion never evicts. The retained host checks current principal
and pinned installation/history before dispatch and private delivery. Read-only
lookup remains scoped to the original user/token/client after Unpair removes its
grant. Revoked/obsolete/cancelled callers cannot receive a late private result;
uncertain writes require reload and never automatically replay.

33 new isolated tests cover model/format, crash/CAS, retirement, lookup ownership,
revocation/history replacement, cancellation and executor ownership. All 114
focused Python gateway tests and the full pinned offline gate (806 tests) pass,
with no failures/skips. Lint/format/text/diff checks pass. The explicit path/hash
checker still passes all 35 parent reconciliation cases without imports/lock
changes. Parent Release Gateway regression passes all 227 tests with measured
100% line/branch coverage and zero compiler/analyzer warnings/errors. This is not
installed HA/Linux, full release, live device or authentication acceptance.

Next bounded code item is the authoritative persistent coordinator/history owner
and expected restore-checkpoint seam, not endpoint/UI exposure. Runtime grant
retirement, worker precommit fencing, enclosing mutation/Describe/failure schemas,
production retention/capacity review and installed acceptance remain gates. The
parent TODO.md owns cross-product ordering; BACK-055 as a whole remains open.

HA-003 owner visual approvals (2026-10-22): action-row heights/spacing/bottom
insets; Settings order/dividers/orange VestaHome/removed introduction/About board
placement; continuous Categories scrolling/focus/drag/unshaded rail; carousel
spacing/outside arrows/dividers; centered Saved/Deleted empty messages;
random/solid switching; Keyboard Map fit/Guide History wording; and BACK-068
Manage empty state are approved. They are not pending visual checks. Parent
TODO.md records the companion WPF approvals; this does not establish installed,
live device, auth or release acceptance.

HA-003 Library follow-up (2026-10-22): WPF-equivalent metadata insets/category
labels, dropdown divider/add retaining Saved drafts, modal-only add wording,
far-left Restore all bundled, shared trash widths, Save Board footer gap and
raised category-rail Add are implemented. Local production UI with disposable
data confirmed category creation retains an unsaved name, explicit row Save,
Deleted category display and the Save footer gap. Browser review exposed and
fixed detached-footer lookup and an old strict-client Deleted-details refusal.
Full offline backend gate passed 773 tests. All 458 final frontend tests and
pinned lint/format/text/diff checks pass without failures/skips/cancellations/todos.
Rendered compact-row and selected-board footer trash both measure 46px, and
Restore all bundled is visibly at the far-left footer edge. Owner confirmation
applies to these new corrections, not the approved visuals.
Current local review: http://127.0.0.1:8773/. No live HA/key/device or publishing.

HA-003 full Boards editor implementation (2026-10-22): native names, Home
Assistant Areas, physical automatic reads, appearance and startup default now
share one combined Save/Cancel with a durable recovery journal. Native Add/
connection reconfigure, read-only Test and confirmed physical Delete are wired
inside Settings. Playground has native Area support and no Delete/polling UI.
Owner selected no HA notifications: dashboard cards silently consume Current,
with bounded cached-stream reattachment after native reload, never publication
replay. Legacy appearance/default commands share the same gate/journal.

Evidence: full pinned backend gate passed 770 tests after an initial unrelated
backup crash-test timeout (the unchanged 30-test backup suite also passed on
rerun). The two final regressions and lifecycle refinements passed in 67 focused
tests; all 452 final frontend tests and pinned lint/format/text/diff gates pass.
Local product UI confirmed combined name/Area/appearance persistence on reopening,
inline Cancel, and native setup form opening without entering credentials or
publishing. Narrow-width inspection found cramped fields and was corrected with
responsive grid columns. Owner visual confirmation, isolated installed HA/auth/
native registry-flow tests and physical connection acceptance remain open.
No installed/deployed HA update, real keys/devices, commit or push. Current local
review is http://127.0.0.1:8772/ with disposable synthetic data only.

HA-003 Step delay follow-up (2026-10-22): changed the transition delay input's
step from 1 to 25 ms, matching the current WPF Step setting. Existing custom
Increase/Decrease buttons use that input step, as do native keyboard arrows.
Zero/device-default, 10,000-ms maximum, Classic disablement and Step size's
one-unit increment are unchanged. All 436 pinned offline frontend tests and
text/diff checks pass without failures/skips/cancellations/todos. No backend,
physical timing, installed HA or native WPF change/validation was performed.

HA-003 requested pass checkpoint (2026-10-22): standardized the remaining
dialog/Library/Settings command footers on shared 44px button/row height, 8px
command gap, non-wrapping action groups and bounded feedback. Removed competing
wrapping/margin rules without changing compact row actions. All 435 pinned
frontend tests and 758 offline foundation tests pass with no failed/skipped/
cancelled/todo tests; pinned lint/format, contract and text gates pass. No HA
layout/installed/auth/device validation was run.

Prior foundation checkpoint, superseded by the full editor above: owner selected one combined Save
with a recovery journal and native HA Areas. Added strict secret-free intent,
private durable journal and retained coordinator foundations with 18 isolated
tests, including partial native effects, permission loss, cancelled callers,
shutdown, stale edits, uncertain replacement and restart loss of delayed native
writes. Completed receipts are retained because native HA readback does not
confirm disk persistence. This foundation is not registered or frontend-wired;
the current appearance/default-only editor is unchanged. Next code item:
HA-003 native config-entry/device/Area adapter plus shared admission with the
existing BoardSettingsHost, followed by admin command, combined editor/recovery
UX, add/remove/config-flow and read-only connection test. Applicable notification
subscription behavior, synthetic end-to-end transport and installed acceptance
remain open. BOARD_SETTINGS.md owns the approved recovery boundary, not a claim
of full native multi-store ACID or completed WPF parity.

HA-003 Manage History delete visibility: footer trash starts hidden and appears
only for multiple selected boards on a deletion-capable store. Single selection
keeps its row action; empty/legacy History does not show a disabled footer trash.
Busy/pending guards and fixed footer height remain intact. All 434 pinned
frontend tests pass without failures/skips/cancellations/todos; text/diff checks
pass. No layout check authorized.

HA-003 Library feedback follow-up: accepted tab changes clear stale operation
status before the destination read; busy/unresolved/invalid/same-tab attempts
retain feedback. Removed the redundant catalog/storage description above the
tabs without removing read admission. Included in the 433-test frontend pass
below; no layout check.

HA-003 Guide/Manage spacing follow-up: Keyboard Map rows are 40px with smaller
20x28 samples and reduced cell padding, retaining scroll fallback. Guide History
no longer lists globally disabled controls; it explains editor undo/redo and its
actual shared capacity, distinct from publish History. Classic step controls
remain intentionally disabled with contextual tooltip guidance. Manage feedback
and buttons share a fixed 44px row outside the collection instead of the 96px
reservation. All 433 pinned offline frontend tests pass without failures/skips/
cancellations/todos; text/diff checks pass. Owner retains visual confirmation;
no browser layout check or installed HA validation was run.

HA-003 / BACK-063 bulk-deletion wording follow-up: board-only History/Deleted
actions and confirmation headings use Delete selected boards, matching WPF.
Tooltips/accessibility names follow the same labels; permanent-removal guidance
is retained. Mixed template/board recovery remains generic. All 429 pinned
frontend tests and text/diff checks pass; all 11 reviewed labels match WPF.
WPF Release analyzer build and 15 focused source/wording tests pass without
warnings/errors/skips. No layout check authorized.

HA-003 owner-label/casing and density-position follow-up: reviewed latest working
WPF AppText and centralized applicable current board labels outside the unchanged
imported snapshot. Updated schedule/empty/deletion copy and board-only Library
feedback; technical keys, user content and mixed/template wording remain intact.
The density shift came from the global important hidden rule collapsing swatches;
random now uses visibility/inert/aria-hidden plus disabled buttons, without hidden.
Added exact-copy and global-hidden-rule regressions. All 428 pinned frontend
tests and 740 offline foundation tests pass without failures/skips; lint/format,
text, imported-contract and diff checks pass. All nine reviewed labels match
current WPF wording/casing/punctuation exactly. Restarted the local synthetic
review to admit the new module; its asset returns HTTP 200.
WPF copy was not edited. Remaining WPF generic deletion labels/count bodies are
recommendations only, not silently changed. No layout check authorized.

HA-003 Manage footer/History wording follow-up: Schedule and History retain
existing content/feedback/action nodes under their original owners, but only
the nested content collection has a rounded border; feedback/actions sit below
it in a fixed 96-pixel footer. History empty copy uses the generated existing
WPF NoHistoryMessages label from the unchanged authenticated contract revision.
All 427 pinned offline frontend tests and 9 isolated contract-delivery checks
pass without failures/skips; pinned lint/format, text, generated-contract and
diff checks pass. No layout check, owner retains visual confirmation.

HA-003 / BACK-063 empty-state and category-contrast follow-up: Saved/Deleted
use pinned `no saved boards` / `no deleted boards` wording, centered inside
their collection surface. Library category rail and idle rows are transparent;
selection/hover/focus remain. Imported labels/lock and store behavior unchanged.
All 426 pinned offline frontend tests pass with zero failures/skips/cancellations/
todos; text/diff checks pass. No layout check, owner retains visual confirmation.

HA-003 color controls follow-up: random/solid retains swatch layout space while
hiding/disabling random-mode swatches; removed density tick-mark datalist without
changing density values or pattern behavior. Included in the 426-test frontend
pass above; no browser layout measurement or installed HA acceptance claimed.

HA-003 carousel spacing follow-up: Graphics reserves a 24-pixel top content
inset above its thumbnail track and arrows. The empty overlay uses the same
inset; other tabs and outer dialog dimensions are unchanged. All 423 pinned
offline frontend tests pass with zero failures/skips/cancellations/todos. No
layout check, with visual confirmation reserved for the owner.

HA-003 continuous Categories follow-up: removed First/More controls. Small
metadata batches load automatically into one coherent scrollable list, without
incremental row replacement or a display cap tied to the reorder budget.
Generation/connection/navigation fences, Saved protection and explicit action
receipts remain unchanged. All 423 pinned offline frontend tests pass, with zero
failures/skips/cancellations/todos, including multi-batch, stale/duplicate/cyclic,
failed and closed-session reads, and display beyond the reorder request budget.
No layout check was run; owner retains visual confirmation.

HA-003 About/refresh follow-up: About starts directly with its decorative board,
without a duplicate title or reserved heading row; navigation still names the
panel accessibly. All frontend refresh action labels, including the workspace
icon tooltip/accessible name, use lowercase. Sentence capitalization and action
behavior are unchanged. All 419 pinned offline frontend tests pass, with zero
failures/skips/cancellations/todos. No layout check was run; owner retains visual
confirmation.

HA-003 navigation/carousel follow-up: Settings follows applicable WPF order
(retained deferred Scheduling notice before Application), with Diagnostics,
divider, orange VestaHome, divider and About last. VestaHome is informational,
not an active setup/client/sync feature. Carousel arrows now flank the inset
thumbnail-track background; non-interactive dividers separate adjacent boards.
All 417 pinned offline frontend tests pass, with zero failures/skips/cancellations/
todos. The date-module/asset addition also passed the 740-test offline Python
foundation gate. Text/diff checks pass; refreshed local review and its date
module return HTTP 200. No browser layout check or installed HA/device test.

HA-003 friendly-date follow-up: Saved/History/Live/schedule summaries use one
full-month display formatter. Localized date order is retained; schedule wall
time is not shifted into the browser's time zone. Storage/wire/native inputs
and exact UTC datetime metadata are unchanged. Added offline formatter tests
and admitted its module into the existing private-review asset inventory.

HA-003 presentation follow-up: Guide bit samples and their heading are centered;
keyboard-reference rows are one pixel tighter with reduced vertical padding.
Preview transition now shows a play icon, switching to a stop icon and red
background while running without replacing its button or cancellation owner.
Owner withdrew animation-speed investigation; no timing behavior changed.
Settings shell/category changes remain in progress; Boards parity is not complete.
No layout check was run; visual fit remains for owner confirmation.

HA-003 Categories icon follow-up: Edit uses the existing Library pencil glyph
with a neutral foreground/background; Delete uses the shared red trash glyph.
Both reserve 36-pixel square bounds and an eight-pixel gap, retain contextual
accessible names/tooltips, protected Saved controls and original action handlers.
Inline Save/Cancel and removal confirmation semantics remain unchanged.

HA-003 Settings/Manage presentation follow-up: all six right-hand headings now
share a 44-pixel row and 12-pixel bottom gap. Diagnostics/About body insets reuse
the current WPF 50/24-pixel values. Schedule/History share a centered muted empty
collection treatment; not-enabled scheduling remains distinct. Feedback moves
with its existing live region into reserved footer space; initialization and
recovery remain explicit. Owner retains visual confirmation; no layout checks.
All 411 pinned offline frontend tests pass, with zero failures, skips,
cancellations or todos; text/diff checks pass. Local synthetic review returns
HTTP 200. These checks do not establish computed browser layout or installed HA
acceptance. No real HA, credentials, device access, commit or push.

HA-003 latest owner follow-up: removed the Settings description; footer reserves
one WPF-height 44-pixel action row instead of 132 pixels. Added theme-derived
surface contrast tiers without changing physical board colors or semantic red/
primary actions. About renders a centered 3x15 ABOUT board using the existing
renderer, followed by description/divider/details. Board cards now treat virtual
Playground like physical rows, with decorative per-board finish previews,
dividers, cancellable inline appearance editing and a draft-only default star.
Full WPF Boards functionality remains active: native HA Areas selected by owner;
name/polling/Area editing, add/remove/test and applicable subscription behavior
need real backend/editor owners and a reviewed multi-owner Save confirmation
strategy. Existing metadata persistence is unchanged; no silent schema upgrade.
All 415 pinned offline frontend tests pass, with zero failures/skips/cancellations/
todos; text and diff checks pass. Local synthetic review returns HTTP 200. No
native/browser layout check or real HA/device/credentials were used. Full Boards
parity is not marked complete by these presentation checks.

Save-dialog follow-up (WPF-014 / HA-003, 2026-10-22): category creation now uses
`add` beside the dropdown, with an eight-pixel gap and standard control heights,
matching WPF's scoped Save action. Other Add category labels, the label/select
association, original modal/busy/receipt/focus owners and generated pinned
resources remain unchanged. All 405 exact-Node offline frontend tests pass with
zero failures/skips/cancellations/todos; HA text/diff checks pass. No rendered
layout/browser/HA/device test was run; owner reserved visual confirmation. This
presentation-only change does not affect discovery or synchronization.

- Added the independent product-presence handler/decoder under the parent
  `spec/home-assistant-discovery.md` contract. The credential-free public GET view
  exposes constant product/protocol metadata only after completed domain setup,
  waits for existing HTTP registration and denies while stopping. No identities,
  content, board keys, tokens, permissions, pairing endpoint or sync is exposed.
- Parent WPF keeps generic HA hints internal and only admits confirmed advertised
  HTTPS roots; plain HA and unsupported/malformed/unreachable responses cannot
  unlock setup. No HTTP upgrade, TLS bypass or redirects. Discovery version is not
  app-release compatibility or pairing/capability negotiation. Informational app
  version and distinct incompatible/update-required UI remain parent BACK-055
  follow-up before acceptance; customized WPF labels were not changed.
- All 29 explicit-path/hash shared presence cases agree with the independent .NET
  decoder. The pinned full offline foundation gate passes 740 tests, zero failures/
  skips, with lint/format/text/contracts passing. Parent Gateway passes 227 tests
  with unchanged 100% line/branch coverage and 55 focused WPF regressions pass.
  Two real-HA view tests are authored for the isolated Linux lane, not executed by
  the Windows foundation gate. Installed HA/TLS/reverse-proxy/DNS-SD and Windows
  successful-result acceptance remain required. No dependency, credentials, real
  HA/board, deployment, native UI, sync, contract-lock change, commit or push.

## Previous BACK-055 candidate reconciliation checkpoint (2026-10-22)

- Added the independent pure read-only reconciliation query/receipt decoder and
  exact original-review/query comparison. Pinned history, durable operation ID,
  fresh lookup and original mutation correlations stay distinct. Committed
  receipts bind exact reviewed scopes/boards and base-plus-one revision; unknown/
  expired contain no private snapshots and never permit replay. This does not
  activate a grant or implement durable receipt persistence.
- All 35 parent shared reconciliation cases agree with the independent .NET
  consumer through an explicit path/SHA-256 checker; no imported contract, lock
  or runtime checkout dependency changes. Four new Python decoder/checker tests
  pass. Full pinned offline gate passes 738 tests, no failures/skips, with lint,
  formatting, text and contract checks passing. Parent Gateway passes all 216
  tests in Release/Debug with zero build warnings/errors and 100% line/branch
  coverage. No dependency, real HA/key/board/native UI, deployment, sync or commit.
- The parent candidate records the reviewed HA storage/discovery source findings
  and required fail-closed coordinator/history lifecycle. Actual trusted identity
  owner, atomic approval-plus-receipt ledger, retired markers and current-principal
  lookup/delivery remain next, together with mutation/Describe/failure schemas.
  Current private approval format one is not silently migrated or treated as a
  ledger. Restore, SQL precommit, isolated HA identity and Windows TLS/DPAPI/native
  acceptance remain gated. No setup endpoint/UI exposes these candidates;
  BACK-054/056 and physical/release priorities are unchanged.

## Previous BACK-055 candidate JSON/review checkpoint (2026-10-22)

- Added the independent pure candidate request/review/result JSON decoder and
  exact permission-snapshot comparison. Strict original UTF-8/duplicate/unknown
  field admission, canonical counters, exact identity/review/base revision and
  explicit scopes/boards deny added or removed permissions. Decoded review kind
  is not host approval; metadata never activates a grant. No production command
  or UI composes this candidate with the principal/approval/transport owners.
- All 52 parent candidate wire cases agree with the independent .NET consumer,
  using explicit source path/SHA-256 rather than an imported contract or changed
  lock. Five new Python decoder/checker regressions cover malformed bytes/types,
  bounds, scope/board equality, cancellation/replay and bounded checker expansion.
  Full pinned offline validation passes 734 tests, no failures/skips, with lint,
  format, text and contract checks passing. Parent Gateway passes all 213 tests
  in Release/Debug with zero build warnings/errors and 100% line/branch coverage.
  No dependency, credentials, HA, device, native UI, deployment, sync or commit.
- Next BACK-055: failure/Describe/Reconcile and durable operation/receipt schemas,
  authoritative coordinator source, trusted review capture and composed current
  principal/authorization/commit/delivery fences, then restore/stale approvals and
  installed identity/transport/UI acceptance. A reconcile operation is currently
  rejected, not treated as Resume or permission to resend. BACK-054/056 remain
  gated; physical/release priorities and isolated HA execution holds are unchanged.

## Previous BACK-055 candidate-binding checkpoint (2026-10-22)

- Added the independent pure typed Pair/Resume/Unpair binding owner and explicit
  candidate-corpus checker. Current root/coordinator/client/challenge, canonical
  epoch and callback generation govern metadata acceptance; stale callbacks do
  not consume newer pending work. Cancel never implies remote rollback. Accepted
  metadata does not activate a grant or bypass current principal/approval checks.
- All 43 parent candidate transcripts agree with the independent .NET runtime
  consumer. Source path and exact SHA-256 are explicit; uncommitted vectors are
  not manually imported, copied into contracts or admitted by a lock change.
  No production runtime depends on a neighboring checkout or a development fixture.
  The parent spec owns this candidate, not an installed/frozen wire protocol.
- Six new Python binding/checker tests pass. Full exact-pinned offline foundation
  gate passes all 729 tests, zero failed/skipped; lint/format, source-text and pinned
  contract checks pass. Parent Gateway passes 210 tests in each configuration with
  unchanged 100% line/branch floors. No dependency, credentials/real HA/board/native
  UI, deployment, sync, commit or push was used. Existing isolated HA identity and
  installed acceptance holds remain; candidate checks do not establish those gates.
- Next BACK-055: strict bounded wire/review/Reconcile schemas, exact reviewed
  permission equality, authoritative coordinator adapter and durable mutation
  receipts, then restore/stale grants and content-worker precommit/delivery fences.
  No endpoint, pairing controls, provisioning or timer is exposed. BACK-054/056 and
  full runtime/physical/release priorities remain unchanged.

## Previous BACK-055 durable-approval checkpoint (2026-10-22)

- Added private immutable approval snapshots, explicit-path transactional SQLite
  storage and a retained approval host. Root/coordinator context, client/user/token
  IDs, scopes/board grants and increasing durable epochs are approval intent only,
  never token values or active permissions. Read/restart retires all runtime grants;
  explicit resume must check current principal, client and saved epoch. Re-pair
  cannot reuse an old epoch; stale unpair fails without changing a newer approval.
- First use is reserved exclusively on explicit save, never construction/read.
  Header checks precede SQLite recovery; complete schema/digest/snapshot checks and
  writer-transaction compare-and-save protect existing generations. Unknown,
  partial, missing observed, corrupt, duplicate and oversized inputs never reset.
  Failure/uncertain save blocks replacement until successful complete reload.
  Cancellation/shutdown retain actual worker ownership and cannot activate late
  grants. Schema, budgets, backup/privacy and whole-host rollback limitations are
  owned by ARCHITECTURE.md, not imported/frozen sync contracts.
- Final exact-pinned offline gate passes 723 tests, zero failed/skipped, including
  39 added approval tests; focused approval/authorization passes 64. Ruff lint/
  format, text and contract integrity pass. Evidence includes competing first use/
  writers, before/after-commit faults and abrupt exits, corruption and actual
  temporary-store worker/restart bridging, stale/revoked grants and retained I/O.
  No new dependency, real HA/key/path/device, content store, installed UI, deployment,
  sync, commit or push was used. The five authored isolated HA identity/callback
  tests remain unexecuted pending Linux; this is not installed HA/Green or native
  Windows/filesystem/power-loss/backup-restore acceptance.
- Completes the requested offline approval-persistence/restart slice, not all
  BACK-055. No setup composition, pairing endpoint/UI, verified coordinator wire
  proof or timer is exposed. Next: explicit pairing protocol/UI, verified origin/
  coordinator binding and stale/full-host-backup approval reconciliation, content
  worker/SQL precommit fencing and independent semantic consumers before BACK-054/
  056. Existing runtime/physical/release holds and their order are unchanged.

## Previous BACK-055 authorization foundation checkpoint (2026-10-21)

- Added unregistered `gateway_ha.py`, `gateway_principal.py` and
  `gateway_authorization.py`: current server-established user/token identity,
  dedicated long-lived-token liveness/expiry, administrator role and installation
  ownership precede any explicit host approval. Exclusive token/client grants,
  scopes/board references, original receipt metadata and in-owner epochs fence
  impersonation, same-user token reuse, unpair/re-pair and obsolete work.
- Disconnect/revocation/user-change observations precede awaited lookup and are
  rechecked afterward. HA event callbacks retain loop affinity; notification
  traversal never removes its own entries. Every principal has explicit cleanup.
  Queued loop-owned work checks before commit and before private reply; a completed
  commit survives revocation but does not emit a private late reply or replay.
- Final pinned offline foundation gate passes all 684 tests, zero failed/skipped,
  including 25 new production-owner/synthetic-identity regressions. Ruff lint/
  format, text and pinned-contract checks pass. Five actual HA AuthManager/
  ActiveConnection/callback tests are authored in the isolated Linux lane but
  remain unexecuted in this Windows session. No dependency, imported contract,
  real HA/key/board, native UI, content store, deployment, commit or push changed.
- Scope is an authorization foundation, NOT completed pairing or sync. Setup and
  existing commands do not construct these owners. Registrations are session-only;
  restart begins unpaired. No endpoint, approval persistence/UI, origin/coordinator
  wire proof, token provisioning or timer is exposed. Next BACK-055: reviewed
  durable approval/restart persistence, explicit pairing protocol/UI and protected
  origin/coordinator binding, executor/SQL commit fencing and actual isolated HA
  adapter acceptance. Parent BACK-054/056 runtime semantic-vector gates remain.
  HA Green, physical/runtime and packaging holds and their priorities are unchanged.

## Owner scope and priority

- Owner Settings decisions (2026-10-20, recorded here 2026-10-21): connected-board
  appearance and preferred/default board are shared with WPF through the gated
  board/sync authority. Animation enabled and WPF 1–5 speed remain local. HA uses
  explicit Save/Cancel and native polling at the fixed 30-minute interval, not
  synced. Applicable navigation follows WPF's order and includes Categories,
  Diagnostics and About. Quiet Hours/scheduling now follow the parent consolidated UX slice. AI remains deferred.
  Parent SETTINGS_SYNC_INVENTORY.md owns the shared/local decision contract.

- Owner reprioritization (2026-10-20): hide catalog Templates and defer their
  functionality; retain stores/compilers and four-store backup integrity. HA
  Settings is authorized. Historical device-unavailability notes are not current
  access grants: follow the latest explicit desktop/test authorization, with live
  HA/device access still separately gated. Packaging/release is
  last; physical-board acceptance is immediately before it, with remaining
  ENG-005/ENG-009 quality evidence before physical proof. Existing AI, Workbench,
  heartbeat and hosted CI deferrals remain; availability is not authorization.

- HA-003 owner review update (2026-10-20): HA local visual testing is complete
  for now. Scheduling is explicitly left for a later review; do not count it as
  visually accepted. This closes the current owner local visual-review pass,
  not isolated installed/auth/browser, persistence/restart, accessibility or
  physical-board acceptance. Existing deployment and CI deferrals remain.

- Owner clarified on 2026-10-20: about 2500 rows is the testing maximum, not an
  application limit. Recurring synthetic Library/catalog probes now use
  1k/2k/2.5k, retaining all twelve workloads and existing guards. Earlier larger
  measurements remain historical evidence. No production cap, eviction or
  protocol-batch-bound change is introduced. Fresh local verification passes all
  615 foundation tests and all twelve revised scale workloads without failures
  or required skips; lint, format, text and contract gates also pass. This is
  offline evidence, not installed HA/Linux/browser or hosted CI acceptance.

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
- Owner approved the bounded HA-003 Templates tab on 2026-10-19: use WPF's four
  starter defaults, named text parameters, preview/undoable Playground transfer
  and durable deletion/recovery. This does not resume Workbench/source/data
  editors, AI, external data retrieval or any live installation.
- Replicate the current WPF desktop UX as closely as possible, including layout,
  gestures, selection/focus, labels and case. Keep required HA/browser-specific
  differences explicit; functional equivalence alone is not the visual target.
- Mobile/iPhone control is not a requirement. It is optional, lowest-priority
  backlog work, below the desktop work and other deferred features; it does not
  block desktop acceptance or release. Desktop keyboard/IME, focus and spoken
  accessibility checks remain applicable.

## Active owner desktop-parity expansion — HA-003 / RMAP-006

Owner request 2026-10-19, resumed 2026-10-20. Keep this full scope visible;
the earlier carousel checkpoint is not completion of this expansion.

- Implemented: balanced Library divider spacing; smoother, failure-fenced
  tab/category rendering; hidden Saved-filter defect; preview 25% faster and
  Escape cancellation. Animation speed is a local Settings
  preference, explicitly excluded from cross-application sync.
- Implemented HA dialog/surface parity: compact move/new-category dialog, WPF
  titles/case/unlabelled category input, rounded borders/backgrounds, bundled
  lower-left thumbnail marker, and upper-right X instead of Close buttons
  (retain Escape and explicit Cancel for uncommitted edits/confirmations).
- Implemented combined Scheduled/History window: tabbed navigation,
  History 50% taller/75% wider within viewport bounds, inline selected-row
  preview only for a single selection, no redundant footer Playground transfer.
- Implemented in both products: consistent add-category while saving; Copy Live
  between Clear and Library, copying the top accepted board into Playground
  as one undoable edit, without publishing; HA Copy Current is removed.
- Implemented WPF: All categories in Graphics; inline expanded previews for Saved
  and Deleted single-selected rows. Retain multi-selection/bulk-action behavior.
- Implemented HA workspace: proportionally narrower upper/lower boards reserving
  aligned right action columns without narrowing the command row; WPF-positioned
  guide divider/icon; tabbed/multi-column Playground guide; dropdown-only upper
  board header; removed finish/top Schedules/redundant target label;
  Reconnect beside Refresh. Scheduling remains reachable through combined
  Scheduled/History, and physical-board actions remain explicitly authorized.
- Owner addition 2026-10-20: the upper board header shows only the dropdown,
  without a Current board heading or adjacent observed-status label. Retain
  accessible board naming and the separate read-health feedback.

<a id="current-checkpoint"></a>

## Historical source/package checkpoint

The following source/package narrative is a dated checkpoint, not the current
1.0.0 release mapping or a claim that the latest worktree is packaged/deployed.
See the parent TODO for active implementation and acceptance boundaries.

ENG-005 / ENG-009 crash-fixture isolation (2026-10-21): owner approved replacing
the incidental artifact rename with fixed distinct destinations for the Library
copy, History copy and complete phases. The child remains restricted to its owned
synthetic root. All crash points, exit/output/timeout and incomplete/complete
assertions remain; added exact member sets, preserved earlier-phase hashes and
source-byte/Current/Saved/History invariants. No product backup, retry, timeout,
permission or gate change. All 22 focused user/catalog backup tests, ten fresh
crash-fixture instances and the complete 659-test network-denied foundation gate
pass without failures or required skips. Lint/format/text/contract gates pass.
The original lock holder remains unknown;
removing this test-only rename is not a product backup fix. [Design and evidence](docs/reviews/2026-10-21-backup-rename-investigation.md).

ENG-005 / ENG-009 backup-fixture investigation (2026-10-21): isolated the recorded
WinError 5 to the post-assertion preservation rename after the History-copy crash,
not a backup validation failure. Twenty unchanged focused instances passed;
ten additional instrumented instances passed with all 115 parent SQLite
connections explicitly closed. Controlled holds on either copied SQLite file
reproduced the exact code in both user/catalog families; receipts remained valid
and rename succeeded after the known handle closed. Directory holds instead
returned WinError 32. The original lock holder remains unconfirmed; do not blame
antivirus or mark the intermittent fault fixed. [Evidence and limits](docs/reviews/2026-10-21-backup-rename-investigation.md).
That diagnostic pass changed no production/test code, retries, timeouts, assertions
or gates and claimed no full-gate rerun. The later owner-approved fixture
follow-through above supersedes its proposed per-phase destination next step.

HA-003 / SPEC-006 Categories, Diagnostics and About (2026-10-21): Settings now
follows Boards/Categories/Application/Diagnostics/About, retaining Scheduling's
separate deferred-review notice. Categories shares the production Library client,
metadata/counts, naming, busy admission and receipts: Add popup, inline Save/Cancel
rename, reviewed Keep/Delete removal and coherent full-order Up/Down/drag with
protected Saved last. No new store/client/schema/publish path. Diagnostics exposes
fixed session/Library statuses only; no message/key/address/log export or physical
refresh. About shows actual frontend-package metadata, safe explicit links and
unpublished policy/release placeholders. Compatible labels and official/support
links are generated from three additional reviewed/hashed WPF source blobs at
the unchanged pin. SETTINGS.md owns behavior/provenance. All 659 network-denied
foundation tests and all 404 frontend tests pass without failures or required
skips; lint, formatting, text and authenticated-contract checks pass. Final row
alignment and the authored browser selector also pass follow-up frontend/source
checks. Installed browser/focus/computed-layout acceptance is authored, not run.
Visual review: http://127.0.0.1:8774/ (root and new modules verified HTTP 200;
not visual acceptance).
Next: targeted Settings acceptance; the approved fixture isolation is verified
above. Synchronization remains separately gated. No
.NET build, live HA/Green/board/key, installation, CI, commit or push.

HA-003 / SPEC-006 Board settings (2026-10-21): implemented a strict HA-owned
per-board appearance/startup-default document and administrator-only command.
Explicit Save commits the full revision-checked draft atomically; caller
cancellation retains pending writes, shutdown fences admission under one shared
deadline, and unconfirmed saves require read reconciliation rather than replay.
Corrupt/future/missing-existing data is preserved, not reset. Removed defaults
remain visibly unavailable rather than silently changing target. Boards now
precedes Application; board appearance overrides the legacy browser fallback in
workspace/previews, and startup default never overrides an explicit/current target
or publishes. WPF's Startup default caption is generated from the unchanged pin.
The production store/host/UI also run in the disposable loopback review; no
browser-only board model or preference storage is introduced. Offline validation
passes all 657 foundation tests and all 391 frontend tests, with zero required
skips; lint, formatting, text and contract gates pass. The first foundation run
had one Windows WinError 5 while the existing Catalog backup crash test renamed
its owned temporary directory; the unchanged complete rerun passed. Retain this
intermittent fixture failure for offline quality investigation, without weakening
the gate or adding blind retries. Actual HA/auth/browser cases are authored,
not run. Synthetic visual review: http://127.0.0.1:8773/ (HTTP/module checks only,
not visual acceptance). No .NET build, real HA/key/board, install, CI, commit or push. Next:
Categories/Diagnostics/About and remaining navigation/wording; portable identities,
preferred-board schema/vectors and authenticated WPF sync remain gated separately.

HA-003 / SPEC-006 Application settings follow-through (2026-10-21): committed the
existing HA checkpoint as 6c66979; the parent WPF checkpoint is 377554a. No push.
The continuing Application slice adds persistent local flap enablement, a WPF
1–5 stepper/default 4 with matching visual cadence, and explicit draft Save/Cancel.
Flaps-off retains transition preview without intermediate tiles; speed changes
do not retime transition groups or alter physical send options. Version-two
storage converts old percentages to nearest supported flap cadence on read,
preserves the legacy finish fallback, and writes only on Save. Application no
longer edits global board appearance. Apply failures restore the last committed
preferences; denied browser storage is explicitly session-only. Two additional
WPF labels are generated from already authenticated bytes without advancing the
source pin. Validation passes all 634 network-denied foundation tests and all 378
frontend tests with no failures/skips; pinned runtime, lint/format, text and
authenticated-contract gates pass. Updated installed-browser Save/Cancel/Escape,
disabled-speed and reload cases are authored, not run. Visual testing uses the
disposable product review at http://127.0.0.1:8772/ (root/new module HTTP 200), not
installed/native/Green/physical acceptance. No .NET build, push, live HA, real
credentials, dependency installation or deployment. Board authority follows in
the later checkpoint above; Categories/Diagnostics/About and applicable navigation/
wording remain, with authenticated cross-app delivery separately gated.

ENG-005 / ENG-009 offline hardening (2026-10-20): added ten deterministic Python
cases and one frontend warning regression. BACK-070 reproduced cancellation at
observed-History metadata/write barriers leaving pending feedback; it now marks
only the latest capture unconfirmed and propagates cancellation. A disposable
SQL commit barrier proves the worker remains owned/busy, can commit once after
caller cancellation, and does not recapture the same observation. Older cancelled
captures cannot replace newer saved feedback. The warning now says save was not
confirmed, never falsely claiming rollback or asking for a repair publication.
BACK-071 reproduced regular-looking Windows child reparse metadata passing the
backup gate; it is now refused consistently with ancestors before payload/SQL
admission or output creation. Cases cover every store/registration/hold, seal and
restore markers, hashing, ordinary attributes and POSIX-style metadata.
BACK-065 gained a captured-task permission test: child/unrelated tasks cannot
inherit shutdown receipt permission. No new schema, send/retry path or capacity
limit was introduced. [Reproductions and limits](docs/reviews/2026-10-20-offline-hardening.md).
Focused cases and all thirty full backup/restore/crash tests pass; all 373 frontend
tests pass without failures or skips. Final verification passes all 634
network-denied foundation tests and all twelve 1k/2k/2.5k storage workloads,
with no failures or required skips; lint/format/text/pinned-contract checks pass.
BACK-070/071 are fixed for this offline scope. Installed/native/HA Green/board, privileged Windows link behavior,
power-loss, heartbeat/CI and release evidence remain separate holds. No live/key/
production-data access, dependency install, restart, commit or push.

HA-003 / SPEC-006 Settings/wording audit (2026-10-20): inspected current WPF
Settings views/text against the production HA panel and adjacent workspace
actions. [Audit and disposition inventory](docs/reviews/2026-10-20-settings-wording-audit.md)
distinguishes compatible wording, HA-native ownership and unimplemented parity.
Application replaces General visibly; Boards, Black/White, descriptive text,
Live board and the board selector use seven newly admitted WPF literals. Added
the reviewed AppText.Settings.cs hash at the unchanged authenticated revision;
no commit, pin advancement, C# execution or AI/template exposure. Copy Live still
requires a later source checkpoint. Removed obsolete not-implemented tooltips.
Settings now clears old Saved/error feedback on editing or refusal, uses fixed
failure wording and never persists after an application failure. All 372 frontend
tests and eight contract-delivery tests pass. The complete network-denied
foundation gate passes all 624 tests without failures or required skips; lint,
formatting, text and authenticated-contract checks pass. Installed Application-tab/feedback cases are authored,
not run. No native/browser, HA/Green/board/key, install, CI, commit or push.

Those Settings choices were resolved by the later owner decision above. Current
remaining implementation is per-board appearance/default-target persistence using
HA-owned authority, Categories/Diagnostics/About and applicable navigation parity,
then the separately deferred scheduling/quiet-hours review. Local motion and the
1–5 control are implemented in the 2026-10-21 follow-through. Native polling at
the fixed 30-minute interval is selected; no custom-interval choice remains.
Windows startup/tray/toast/file-log controls do not transfer literally. Explicit
Save/Cancel and session-only failure feedback remain required.

HA-003 / ENG-009 review follow-through (2026-10-20): BACK-064/065 P1 fixes are
implemented. Scheduled manual publication carries the live lease/admin/owner/
scheduler guard through both runtime and target dispatch admission; blocked
original receipts preserve the future schedule and never replay. Shutdown fences
external admission synchronously, permits only captured scheduler tasks to settle
claims, and retains one drain through the shared public deadline/cancellation.
Scheduler failure still closes Library admission. All 23 scheduling tests, three
shutdown tests and six-mode actual-adapter-body authority regression pass.

BACK-067/068 fix the hidden promoted Settings X, tab/panel accessible naming and
duplicate Schedule preview sizing. BACK-066 replaces the old static/demo browser
fixture with authenticated disposable production transport/storage, persistence
across reload, actual row actions and Schedule components. Installed authority,
X/focus/tab and Saved/Schedule computed-size regressions are authored, not run.
BACK-069 removes unreachable active Templates navigation/selection hooks and
corrects README/architecture/motion/old-demo wording, preserving all deferred
stores, compilers, mixed recovery modules/tests and four-store backup ownership.
All 369 isolated frontend tests pass without failures or skips; lint, formatting,
text and pinned-contract checks pass. The first full foundation run found only
a new inert-test-fixture error; that fixture is corrected and focused checks pass.
Final verification passes all 623 network-denied foundation tests without failures
or required skips, plus all twelve 1k/2k/2.5k Library/catalog scale workloads.
The corrected fixture and final shutdown diagnostics are included in that run.
No application capacity cap, production-data access or runtime acceptance is implied.

Settings now explains HA-native Enable polling, the fixed listener-owned
30-minute interval, independent manual/readback paths and Playground's no-poll
behavior. Board appearance is newly consumed through the authenticated WPF
allowlist at the unchanged source revision; Schedule edit save uses the same
pinned command label. The later owner decision retains native polling at the
fixed 30-minute interval without a custom integration interval option.
No custom option, monitoring behavior change, new pin or commit is implied.
Scheduling UX and Copy Live/new text-file inventory remain for their existing
later-review/source-checkpoint gates, not silently resumed features.

BACK-055/054/056 gated sync preflight: the parent design harness verifies all
five approvedDesignOnly artifacts, 43 accepted/80 rejected syntax fixtures and
ten unique identities. Candidate syntax is not runtime interoperability. The
Windows gateway source/license/dependency review, authentication binding,
measured resource budgets and independent .NET/Python behavioral-vector consumers
remain prerequisites to adapters. No HA sync contract imports, pairing, endpoints,
secret provisioning, ownership handoff or timers were enabled. Installed HA/auth/
browser, native desktop, heartbeat/CI and physical/release holds remain intact.

HA-003 / ENG-009 quality review (2026-10-20): completed the initial repository-wide
risk-based source pass. [Evidence and acceptance criteria](docs/reviews/2026-10-20-codebase-quality-review.md)
record BACK-064–069, allocated in the parent backlog. Isolated production-path
probes confirmed scheduled manual dispatch after revocation/disconnect, Library
admission remaining ready after scheduler timeout, a hidden Settings X, and the
480px rule overriding shared Schedule preview sizing. Browser fixture/assertion
and active-doc drift are source-traced, not newly executed installed failures.
All 366 frontend, 20 focused scheduling and seven contract-delivery tests pass;
the probes exercise missing coverage. At that initial review stage no application fix, native/browser run,
HA/board/key access, installation, restart, commit/push or CI was performed.
No new full-foundation, release, security-certification or absence-of-defects
claim is implied. The follow-through checkpoint above supersedes that review's
original next actions.

HA-003 Settings / deferred Templates (2026-10-20): implemented the production
Settings surface with General/Boards/Scheduling pages. General saves validated
browser-local finish/animation speed, with explicit session-only fallback and
cancel/Escape draft isolation. Boards delegates connection ownership to HA's
existing configuration UI; custom monitoring/polling settings are still absent.
Scheduling is explicitly awaiting later review. Deferred Templates no longer
construct their UI or admit tab navigation; backend data/compilers are retained.
All 366 frontend tests, seven preview-package tests and 616 network-denied
foundation tests pass with lint/format/text/contract gates. Installed Settings
save/cancel/reload/Escape and hidden-Templates cases are authored, not executed;
installed/visual/native acceptance is unavailable.

HA-003 / SPEC-006 shared-string continuation (2026-10-20): expanded the existing
literal-only WPF importer by 19 labels at the unchanged authenticated source pin.
Production consumers now share field/alignment/category wording, overwrite help,
Schedule empty-state text and logical clipboard validation. HA-specific receipt,
delivery, storage/authentication, browser clipboard and filtered/observed-history
messages remain local where WPF semantics differ. Copy Live and additional WPF
text-file inventories still require an authorized source checkpoint/hash review;
no commit, pin advance, live access, installation or CI is authorized by this pass.
All 360 frontend tests and 616 network-denied foundation tests pass, including
per-label literal-admission regressions; lint/format/text/contract gates pass.
Local product review verified alignment names and Save/add-category wording and
cancel behavior without saving or creating content. The existing isolated
production-UI review server was restarted on 8770 because the old process had
stopped; its disposable data starts fresh. Installed HA/browser acceptance remains
pending. No WPF build, live HA/key/board access, commit/push or CI run.

HA-003 preview/wording/Guide follow-up (2026-10-20): History and Saved/Deleted
inline boards share a centered 640px cap; the captured schedule board uses the
same cap with responsive shrinkage. Manage now uses WPF's Schedule/History tabs
and app-name + lowercase manage title. Library follows the corresponding library
title; Cancel/Close, Schedule, Save board and Add Library category wording comes
through the existing authenticated literal-only WPF importer at the unchanged
source pin, not hand-edited generated labels. Dialog cancel controls normalize to
WPF's lowercase cancel. Guide navigation is left-aligned, rounded and stable,
with WPF-like heading and descriptive-text insets. Escape from managed non-modal
children delegates to existing dismissal owners; inner confirmation/editor and
previously handled/IME events retain priority. Managed History hover cancels
without consuming that same Escape, unlike a real editor/confirmation.
Local product review confirmed
History width 640px and Escape closure/focus return; installed assertions remain
authored only. All 358 frontend tests pass; 615 network-denied foundation tests
passed after the label-import change, with final frontend/source/package checks
covering the later History-hover Escape follow-up.
No live HA/key/board, install/restart, CI, commit or push.

HA-003 category-scrollbar follow-up (2026-10-20): the category scroller now
reserves a stable native gutter plus 16px end padding so scrollbar thumbs do not
cover category borders/counts. The existing measured divider/content inset still
mirrors that space, added outside the preferred category width rather than
squeezing labels; the outer Library does not become a second scroller. All 354
frontend tests pass, with final lint/format/text/contract checks clean. Local
product review measured 16px clearance and no horizontal overflow; no installed
HA/browser or live-device acceptance is implied.

HA-003 Saved/Deleted inline-board follow-up (2026-10-20): single-selected board
rows now expand their verified board below the metadata/action line. Only one
row materializes a preview; multiple selection, inline editing and leaving the
view remove it. Deleted Ctrl-toggle back to one board revalidates that remaining
board. Closing Library releases the preview. Rendered local product review
verified both Saved and Deleted expansion without saves/restores/deletes/sends.
All 353 frontend tests pass without failures/skips. Installed Saved/Deleted
geometry/multi-selection cases are authored, not executed. No live HA, keys,
board, install/restart, CI, commit or push.

HA-003 spacing/category-edit follow-up (2026-10-20): Color mode groups use WPF's
18px separation and 20px configuration insets, with wider 8px swatch gaps and
20px before Density. The reserved configuration track, carousel and preview
alignment remain; narrow color rows wrap without horizontal overflow. Category
rename now replaces its original button with one horizontal name/Save editor;
the original button returns on cancellation/completion. Local product review
measured the editor at the original 44px height/top, with the next category's
position unchanged; Escape restores the category focus without saving. All 351
frontend tests pass, including row replacement/restoration and spacing contracts.
Installed geometry assertions are authored, not executed; no live HA, board,
keys, commit/push, restart or CI run.

HA-003 carousel/Guide follow-up (2026-10-20): removed the disabled-opacity pulse
on within-page and cross-page Library navigation by retaining the appearance of
previously enabled controls during admission. They remain disabled; genuinely
unavailable controls retain dimming, and failure/session/generation fences remain.
Guide glyphs now use an inner flex wrapper inside native table cells, with
top-aligned tables and uniform 45px rows. Rendered review confirms identical
cell/row border coordinates across all three keymap columns. All 350 frontend
tests pass without failures/skips; installed-browser geometry assertions are
authored, not executed. Product UI review uses the existing synthetic transport
on 8770, not a parallel demo or live HA/board. No commit/push or CI run.

HA-003 desktop completion continuation (2026-10-20): the remaining requested code
is implemented in both repositories. Copy Live replaces the old clipboard-based
Copy Current; Save reuses Add Library category and retains the captured board/name
while selecting the new category. Both full-width command row and proportional
board/action columns remain; upper, guide and command action rails align. The
upper heading is dropdown-only. The Guide matches WPF's four tabs and three-column
keyboard map, with canonical shortcuts only and explicit browser clipboard help.
The obsolete standalone Schedules toolbar insertion was removed, not relocated.

Verification: 615 network-denied foundation tests, all 347 frontend tests and
seven focused preview-package tests pass. Final presentation-only Guide/rail
refinements were followed by frontend/package, analyzer, text and contract checks.
Rendered product review on 8770 verified Copy Live without publication, WPF-like
sidebar Guide tabs/three-column key map, nested Save-category creation with
retained name and immediate Saved visibility, dropdown-only header, equal 952px
board widths and aligned action edges (within 0.02px). No browser warnings/errors.
Follow-up centering review: both boards are now 882px wide with matching 89px
outer-panel margins, reduced proportionately from the earlier 952px. The command
bar retains its 1022px width and horizontal position; action columns retain
their horizontal positions. Original row footprints remain reserved, with only
sub-0.04px vertical rounding differences. All 347 frontend tests pass after this
CSS change; installed-browser equal-margin assertions are authored, not executed.
WPF build/runtime evidence and the unresolved full-native 120-second hang guard
are owned by parent TODO.md under ENG-005/RMAP-008; no clean release pass is
claimed. Installed HA/browser acceptance and CI remain deferred. No commit/push,
live HA, key, board, restart or installation access. Next: parent native-smoke
diagnosis, then HA-003 isolated installed acceptance and owner visual review.

Prior checkpoint:

HA-003 popup/manager continuation (2026-10-20): compact Add Library category
dialogs now share the WPF title/unlabelled input/action wording, Library has a
rounded browser surface and original-only lower-left bundled markers, and
read-only Close controls move to a common upper-right X (edit/confirmation Cancel
is retained). The combined Scheduled/History host uses the existing product
panels/clients over unchanged stores, not another model. History is viewport-
bounded at 980x660, expands one row inline, hides preview on multi-selection and
has no redundant footer transfer. Same-tab clicks are inert; explicit refresh
remains available. The top-level Schedules button is hidden.

Verification: 615 offline foundation tests, 342 frontend tests and seven focused
package tests pass, with no required skips or failures. Rendered checks confirm
compact category popup/Escape, native tab switching, X dismissal from Scheduled,
exact manager dimensions, row-inline History and multi-selection hiding both
preview and actions. Visible divider gaps measure 46px on both sides with native
scrollbar space included. Saved content appears after reload and switching from
Graphics without another save/restore. No browser warnings/errors were captured.
A nested outer/inner Close selector collision found by rendered review was fixed
and regression-tested. Preview 8770 has the expanded module allowlist
and separate disposable data; older preview stores were not reset. Existing
running preview processes need a controlled update for the new modules; do not
tell the owner merely to refresh an older allowlist process. No live HA, key,
board, install, CI, commit or push. This checkpoint preceded the remaining
cross-product/workspace/guide implementation above.

Prior checkpoint:

HA-003 carousel/drop follow-up (2026-10-19): card rows now center on the same
vertical line as both carousel arrows, without changing the reserved gallery
or preview footprint. Add-category drops now carry their source row, user-only
projection and lifecycle state into the existing context admission, fixing the
reproduced undefined-row exception without weakening stale/session checks.
Regression tests first failed against the previous code, then passed for both
original/saved drops and detached/revised/reclassified/generation-changed sources.
All 330 pinned frontend tests pass. Rendered single-card/arrow centers are exactly
equal; the production new-category dialog successfully committed an original move
through the context-menu route in separate disposable storage. Native browser
drag automation did not deliver a drop; genuine handler tests cover that route,
and existing installed drag acceptance remains pending with the deferred Linux
gate. Added installed-browser centerline checks for one/four cards are not claimed
as executed. The owner's 8767 store/tab was not reloaded or altered; refresh that
preview to load the fixed frontend. No backend/store/schema change, HA/board/key,
installation, CI, commit or push. HA-003 next: owner confirms the native drag/drop
gesture in the refreshed review, then the existing isolated installed acceptance.

Prior checkpoint:

HA-003 desktop review corrections (2026-10-19): implementation now covers the
reported category disclosure, Colors/Density overflow, carousel silhouettes,
Template selection stability, same-row footer status, slower local animation,
selected-transition synthetic Publish and lossless Copy Current round trip.
Destructive actions share WPF's trash geometry across Library/category actions,
Templates, Deleted, History and Schedules, including explicit confirmations.
Pinned offline validation passes 615 foundation tests and 328 frontend tests,
with no failures or required skips. Rendered checks confirm all four Template
selections retain identical editor/preview/footer bounds, Colors/Density have
no internal overflow, History row/bulk trash actions are red with white glyphs,
and copied text/color boards round-trip through the real clipboard and editor
(including all 132 Orange tiles while Current is still animating). Drift Publish
visibly progresses right-to-left. A production Save creates an isolated QA item
that remains after page reload. Visual proof is retained in the parent workspace
at artifacts/library-parity/2026-10-19-history-trash-buttons.png. Existing paste
placement is unchanged: whole-board Copy Current requires the first cell.
HA-003 next: owner visual acceptance of the updated product review, then isolated
installed HA/browser acceptance under the existing HA-001/packaging gates.
The existing 8766 review/store remains untouched; an updated product instance
uses separate disposable synthetic data at 8767. No live HA, physical board,
credentials, production paths, installation, CI, commit or push are authorized.

Prior checkpoint:

HA-003 schedule review fixes (2026-10-19): the two reproduced review defects are
fixed. Ledger admission checks SQLite integrity and the exact singleton row;
insert/update requires one affected row, so corrupt data cannot manufacture a
durable claim or enter a sealed backup. Finite-calendar recurrence exhausts
without overflow: terminal success completes, while failure/uncertainty stays
resolvable instead of permanently claimed. Eight new regression tests first
failed against the old implementation and now pass, alongside all twenty
existing scheduling tests. Final pinned offline validation passes all 614
foundation tests, 324 frontend tests and twelve required storage workloads
through 5000 items, with no failures/required skips. The separate 13-step
copied-product rehearsal also passes; fixed-source evidence is in
artifacts/content-backup-hardening-20261019-114547.json. Final text/contract and
diff checks pass. This remains code-only evidence, not installed HA acceptance.
No schema migration, reset, HA install/restart/key/board, CI, commit or push.
The owner's existing local previews remain running and were not reset or cleared.
SCHEDULING.md owns the boundaries; installed acceptance remains separate.

Prior checkpoint:

HA-003 offline operator/package-boundary continuation (2026-10-19): the product
now owns a maintenance CLI for backup/validate/stage/activate/schedule-review/
resumption, with explicit stopped-host/closed-client declarations, separate
confirmations and redacted JSON outcomes. A copied-product rehearsal snapshots
the working tree into disposable storage, exercises the real operator module in
isolated socket-denied children, advances all four originals after backup and
verifies earlier restored versus later original data. Package tests admit all
four storage owners and the operator module without altering the committed-source
builder. All 606 foundation tests, 324 frontend tests and twelve required storage
workloads through 5000 items pass locally with no failures/required skips. The
13-step copied-product rehearsal passed separately; redacted evidence is in
artifacts/content-backup-operator-20261019-113556.json (non-installable source
snapshot f7d8d1e8b14b1a61d4a3bf61310ab3cd6648bb60170375e3db56bf53770333dc).
The existing checkout is dirty, so no current installable ZIP is produced or
falsely labelled with HEAD. No commit/push, CI, installation,
live HA/key/board, restart or production restore. CONTENT_BACKUP.md owns procedure;
installed operator/filesystem/rollback acceptance remains open.

Prior checkpoint:

HA-003 coherent content backup/restore pass (2026-10-19): four production stores
and required registrations now share simultaneous DELETE-mode snapshots, native
copies, semantic admission and a final size/hash seal. Never-initialized stores
stay absent. Restore is exclusively into a new stopped-data directory; partial
or unapproved targets block product startup. Exact-bundle activation preserves
the old directory as rollback, and restored schedules remain held until separate
current-generation offline review. Original identities/receipts, Current, payloads,
quiet policy and retained claims are preserved. CONTENT_BACKUP.md owns procedure,
privacy, compatibility and evidence limits. All 600 foundation tests (including
34 new backup/restore checks), 324 frontend tests and all twelve required storage
workloads through 5000 items pass locally, with no failures or required skips.
Child exits cover every database copy, completion and activation for both Library
formats. Cancellation retains/drains the original worker, pending restores block
product startup, and restored runtime/manual schedule attempts resolve no target
or provider while held. No live HA, installation, keys, board, CI, commit or push.
Installed stopped-host selection, operator tooling/UI and restore/rollback
acceptance remain separate gates.

Prior checkpoint:

HA-003 combined desktop/functionality pass (2026-10-19): shared WPF tooltip/help
inventory, Playground guide/keyboard map, Template/History hover, unified typed
Deleted rows and logical-bit History badges are implemented. Standalone durable
scheduling now includes explicit initialization, CRUD/conflicts, preserved message
snapshots, stable recurring series, bounded missed catch-up, quiet-hours/one-send
override, retained claims/original outcomes and shutdown ownership. WPF-style
active observed History uses a distinct source and explicit schema-three upgrade;
first-view/passive/unchanged/matching-readback cases remain quiet. The production
review now attaches Library, Templates, History and scheduling owners over one
disposable service/SQL boundary; no parallel demo UI exists. See SCHEDULING.md,
HISTORY_DESIGN.md and FRONTEND.md for the contracts.

Validation: 566 foundation tests, 324 frontend tests and all twelve required
storage workloads (1k/2.5k/5k, including ordering/catalog families) passed locally;
no failures or required skips. Root text policy and diff checks passed. Rendered
review verified guide geometry/help, captured schedule preview/create/edit/reload,
synthetic scheduled Publish into History, and generation-fenced Template hover.
The nested Escape regression now preserves its management parent.
Linux HA/auth/browser cases are authored but not executed
here. Nothing was committed, pushed, installed or deployed. The old Green preview
and prepared package remain unchanged. Parent BACK-062 tracks Template parameter
fields for WPF, backlog only. HA-003 remains open for installed/native acceptance,
board settings parity and operational backup/rollback across all content stores.

Prior checkpoint — HA-003 global bundled recovery and parity audit (2026-10-19): Restore all bundled
now reviews both fixed registries across category/page filters, not user-saved
Deleted items. A final Library-generation probe brackets the template status read;
execute still fences both captured stores/generations. Mixed batches use the
existing attached transaction; graphics-only/template-only use one existing
receipt, never an empty mixed batch or sequential partial success. Missing template
first use is not initialized by this action. Unavailable/stale registry reads fail
closed. Removed the duplicate Restore all templates control. Local rendered
verification restored Color field and Warm welcome from an unrelated category,
left a user save in Deleted, focused Cancel and preserved Current with zero
simulated sends. No deployment/live HA/key/board, CI, commit or push.
The requested source-backed UX/functionality/tooltip comparison is recorded in
docs/reviews/2026-10-19-desktop-parity-audit.md; it distinguishes incomplete work,
necessary platform differences and approved scope choices. AI/Workbench remain
deferred; optional mobile is lowest priority. Final pinned offline evidence:
541 foundation tests and 315 frontend tests pass with no failures/skips, plus all
twelve storage workloads through 5000 items. Rendered proof is retained in the
parent checkout at artifacts/library-parity/2026-10-19-restore-all-bundled.png.
The separate disposable QA tab/server were closed; the owner's HA Green and
existing previews were not changed.

HA-003 mixed recovery wiring (2026-10-19): strict mixed prepare/execute/reconcile
now runs through the existing admin Templates command, retained Library worker
and identical disposable-review dispatcher. No new executor, schema, startup
creation or automatic retry. Reconciliation verifies the descriptor against the
Library receipt without requiring a healthy template file. Typed browser state
keeps the original token across close/reconnect; unknown outcomes block other
Library/template writes until explicit reconciliation/retry. Production Deleted
shares current-page board/template Ctrl/Shift selection and an exact named review
with Cancel focused; template-only batches retain the standalone template owner.
Multi-selection hides row actions, and committed display-refresh failure cannot
be mistaken for a failed transaction. Rendered synthetic checks verified mixed
restore, retained Saved/template availability after reload, purge cancellation
preserving both selected items, unchanged Current and zero simulated sends.
No permanent deletion was confirmed through the browser. Installed HA/auth/browser
tests are authored but unexecuted; coherent multi-store backup, native drag and
installed/accessibility acceptance remain open. No live HA/keys/board, deployment,
CI, commit or push. Final offline evidence: all 540 foundation tests, all 309
frontend tests and all twelve storage workloads through 5000 items pass with no
failures/skips. Rendered evidence is retained in the parent checkout at
artifacts/library-parity/2026-10-19-mixed-recovery.png. The separate QA tab/server
were closed; no owner preview was reloaded or stopped.

Initial HA-003 mixed recovery continuation (2026-10-19), superseded by wiring above:
added an explicit-path,
unregistered storage candidate for exact board/template restore or confirmed
purge in one attached DELETE-journal transaction. Existing Library/catalog and
template lifecycle owners are reused; both changes and one original Library
receipt commit together, without schema migration or a second commit. Focused
synthetic checks cover rollback, retries, stale/changed stores, locked files,
unsafe journals, receipt expiry, both Library schemas and abrupt process exits.
Current UI still has separate recovery groups. Next: retained-worker/strict
command admission and original-outcome reconciliation, then exact mixed selection
review and Cancel-first purge; finish native drag and installed acceptance after
that. Recovery/backup boundaries must remain explicit; no physical power-loss or
mid-COMMIT filesystem-fault proof is claimed. No deployment, live HA/key/board,
CI, commit or push. MIXED_LIBRARY_RECOVERY.md owns the candidate design.
Final offline evidence: all 533 foundation tests (including 18 new mixed-recovery
tests), all 292 frontend tests and all twelve storage-scale workloads through
5000 items pass with no failures/skips. The first full run correctly blocked a
new test's ordinary Windows event-loop socket; that fixture now uses the existing
socket-free loop, and the complete gate passed unchanged. No network-isolation
exception or production workaround was added.

Initial HA-003 bounded Templates continuation (2026-10-19), superseded by mixed
recovery wiring above: the production Library now
has Graphics/Templates/Saved/Deleted in WPF order. Four starter defaults and
metadata match a newly authenticated inert source snapshot at the same pinned
WPF revision; corresponding labels are generated, not hand-edited. Heading and
Message parameters render through the existing safe template/text formatter.
Changed fields invalidate transfer until Preview/Enter; plain list keys navigate,
and transfer revalidates unchanged parameters/store/draft/target before one
undoable Playground edit. No implicit Save, publish, Current update or source UI.
Separate templates.sqlite3 lifecycle metadata has explicit first use, exact
receipted hide/restore/purge, bounded original receipts and guarded native recovery
on the retained Library worker. Existing Library/History schemas are unchanged.
Deleted template recovery is a separate named transaction group; mixed
board/template bulk selection and the board-only Restore all bundled action are
not extended across stores. Full desktop parity remains open. Actual installed
HA/auth/browser and native drag acceptance remain pending; AI/Workbench/mobile,
CI and heartbeat remediation remain deferred. No live HA/keys/board, deployment,
commit or push. TEMPLATE_PRESETS.md owns design and evidence limits.

Templates validation: 515 offline foundation tests and 292 frontend tests pass,
with no failures or skips; all twelve 1k/2.5k/5k storage workloads also pass.
Isolated rendered production-interface checks verified keyboard selection,
parameter Enter/Preview, one undoable transfer with Current unchanged and zero
simulated sends, explicit recovery initialization, deletion surviving page reload
and restoration. Screenshot evidence is retained in the parent checkout at
artifacts/library-parity/2026-10-19-desktop-templates.png. Linux HA/auth and
installed Chromium/Firefox suites are authored but not executed; this is not
deployment, native drag, accessibility or physical power-loss acceptance.

HA-003 desktop continuation (2026-10-19): production paging reserves its layout
strip during reads and single-page results; thumbnails fill their tracks; only
the main dialog supports bounded desktop resizing. Graphics footer follows WPF's
Delete/use in playground, retaining browser Close. Healthy recovery and
single-page category paging chrome no longer consume space. Saved/Deleted row
icons and compact selection status now follow the desktop layout while retaining
accessible keyboard help. Owner approved the Saved editor's date refresh for
future explicit edits; it commits atomically and receipt replay cannot sample
time again. Existing records and standalone organization contracts are untouched.
Full desktop parity is not complete: Templates scope was subsequently approved,
native drag still lacks successful proof, and installed/theme/Firefox/IME/spoken
acceptance remains pending. No live HA, key, board, deployment, CI, commit or push.
Final pinned offline evidence: 501 foundation tests and 283 frontend tests pass
with no failures/skips, plus all twelve 1k/2.5k/5k scale workloads. Separate
synthetic rendered checks also verified a 960x672 dialog resizing to 860x616,
future Saved edits updating the date, retained data after reload, compact picker
paging and row actions, without publication. The owner's original preview was
not reloaded or stopped; the separate QA fixture was closed after review.

HA-003 Saved/Deleted endpoints follow-up (2026-10-19): plain Home/End now reaches
the active category/view's first/last item through one bounded first/tail read,
with current metadata reuse at an already-admitted endpoint. Saved user-only and
Deleted lifecycle scopes are preserved. Shared page/endpoint selection finish
retains generation, category/view/session, exact admitted page and pointed-read
checks. Modified-key ranges/focus remain page-bounded. No schema/query/dependency
changes, live HA/board, deployment, commit, push or CI. Native keyboard acceptance
remains pending.

HA-003 Saved/Deleted keyboard-boundary follow-up (2026-10-19): plain Up/Down and
PageUp/PageDown now cross to one adjacent metadata page, carrying viewport distance
with clamping. Selection/anchors clear before the read; one new row is selected
through existing pointed read/generation checks only after exact admitted page,
session, view and scope fencing. Modified-key focus/ranges and Home/End remain
page-bounded. No hidden off-page bulk targets, queued held keys, schema/query or
dependency changes, live HA/board, deployment, commit, push or CI. Native keyboard
acceptance remains pending.

HA-003 Saved/Deleted Previous-page follow-up (2026-10-19): Previous items now
sits between First and Next, using the existing bounded reverse cursor query.
Both directions fence generation/view/category/session, retain Saved projection,
clear selection/anchors before reading, and reject modal/busy/unresolved/drag
navigation. Previous is disabled with help on the first page and hidden in
Graphics. Usable paging-button focus is retained; at an edge focus returns to a
new row/empty list without selecting it. No schema/query/dependency changes,
off-page batch selection, live HA, board, deployment, commit, push or CI. Native
browser focus and layout acceptance remain pending.

HA-003 Graphics endpoints follow-up (2026-10-19): Home/End now reaches the first/
last item of the active category across the full collection. A bounded first/tail
read replaces page walking; a reverse read without a cursor means the tail page.
Existing generation, scope, session, exact admitted page and pointed-selection
fences apply. Endpoints already present reuse current metadata. Saved/Deleted
selection remains page-bounded. Regular scale probes now measure tail/reverse
reads under unchanged limits through 5000 items. No schema, dependencies, live
HA, board, commit, deployment or CI; native keyboard acceptance remains pending.

HA-003 continuous carousel follow-up (2026-10-19): production Previous/Next and
boundary Left/Right now cross metadata pages both ways. Read-only reverse keyset
queries return bounded ordered summaries and previous/next anchors without a
browser page stack, OFFSET scan or payload cache. Collection/projection/category/
generation fences remain; late keyboard selection checks exact admitted page
identity and session. First/last arrow disabling is collection-aware. Home/End
remain current-page commands. No schema, mutation, dependencies, commit, push,
CI, live HA or board access; native browser acceptance remains pending.

HA-003 carousel chrome follow-up (2026-10-19): product Previous/Next now flank
the Graphics thumbnails at WPF's 32 x 72px size. The extra visible navigation row
is removed; position remains an accessible status. First/Next metadata-page
controls remain separate and hidden for a single page, with first/last, busy and
uncertain-state disabling. Refresh clears old cursors before reads. No change to
four-thumbnail payload loading, generation fences or focus ownership. All 252
frontend tests passed; native geometry and continuous cross-metadata-page carousel
navigation remain pending. No new demo, schema, dependencies or live access.

HA-003 category-width follow-up (2026-10-19): the product layout now retains
completed pointer/keyboard width changes in one versioned browser-local scalar.
Malformed/missing/blocked storage is safe; cancelled/capture-lost/closed drags do
not save. Viewport clamps preserve the preferred width for later expansion.
Observer ownership stops on close/non-Graphics navigation. This is per browser
origin/profile, not HA-user persistence or sync; no content, schema or HA config
changes. Code-only offline evidence: 250 frontend tests passed; no native browser
geometry, live HA, board, deployment, commit, push or CI was performed in this slice.

HA-003 Deleted action parity follow-up: Restore all bundled is now visible only
when a global bounded, generation-matched deleted-originals snapshot is nonempty.
It does not depend on the selected category/page or deleted user saves. Refresh
invalidates old availability before reads; errors/stale/session changes cannot
retain it. Existing exact-set Cancel-first confirmation and receipted recovery
are unchanged. Product UI only; no preview-specific behavior or new schema.

HA-003 production-UI review replacement (2026-10-18): owner explicitly prohibited
parallel demo interfaces. The review now boots the normal workspace, LibraryPanel
and LibraryClient. library-review.js is transport only; its old model/dialogs were
removed. The scheduling UI prototype moved to tests/frontend/archive and is not
mounted or packaged as a runtime/static module. Product scheduling remains disabled.
The loopback fixture admits only Library JSON with an exact Host/Origin and random
per-server capability. One no-queue worker uses the real installation selector,
catalog wire and production repository in a disposable temporary store; no HA
imports, key/config discovery, production data paths or physical I/O. The shipped
30-item catalog loads. Reload retains synthetic saves; stopping the server deletes
only its owned temporary data. Static hosting cannot supply this backend and has
no alternate UI fallback. HA Green/old ZIP/static backups remain unchanged.

Direct local product-UI checks verified catalog loading, Save, name/date/category
rows, inline rename, reload retention, soft delete, Cancel-first purge review,
restore and one-undo Playground transfer with unchanged Current and zero sends.
The real UI exposed/fixed stacked Saved name/date flow, primary transfer styling,
and color controls incorrectly left outside the content pane. Shared empty-gallery
geometry had identical populated/empty preview bounds in the isolated local check.
The final production shell also keeps its preview inside the content pane; at
654px width, populated and empty categories had identical board bounds
(357 x 106.56px, top 605.34px). Compact paging uses the existing product handlers.
Full current validation is recorded below; installed HA/auth/runtime acceptance
and native HTML drag remain separate. Known remaining WPF differences include
carousel/paging chrome and capture-time versus
edit-time semantics. No commit, push, live install or CI is authorized by this pass.

HA-003 visual follow-up (2026-10-18): the owner's 654px desktop preview reproduced
the hidden category divider (the old below-700px rule). Both adapters now retain
a visible 14px grip at that width; local pointer drag changed 170px to 190px.
Removed the separate new-category drop controls entirely; the existing add
category button is the only new-category drop target. Offline handler regressions
cover both adapters. A direct local browser HTML drag attempt did not open the
move review; native browser drag acceptance remains unverified, not claimed passed.
Graphics now reserves its gallery slot and overlays the empty-category message
to keep the preview from moving. The subsequent production-UI replacement above
supersedes the old alternate Saved/Deleted demo. No live HA/data/keys/board,
deployment, commit, push or CI. Current visual-fix validation is recorded below.

HA-003 / SPEC-005 continuation (2026-10-18, uncommitted): the History regression
reproduced original-request loss when administrator access was revoked after SQL
commit. Fixed retention on unauthorized replies and added connection-generation
admission to upgrade confirmation. Offline scenarios cover late/closed replies,
disconnect/reconnect, original-request identity and upgrade confirmation fences;
actual HA/browser scenarios for committed lost replies, post-commit admin/owner
changes and explicit legacy upgrade are authored but unexecuted. Added the six
shared Local API layout recipes through the authenticated importer at unchanged
VestaHome 1671875, SHA-256 efe11167b29717c4b3196c0111c268d66ef36036e06935caa2ce01b657da7af0.
Admission matches; detailed WPF malformed-message/character codes map explicitly
to HA's existing invalid_response, and valid Note geometry to board_type_mismatch.
No protocol values, UI error vocabulary or physical identity claims changed.

HA-003 Library source review and first parity pass (2026-10-18): full non-AI
tab comparison is in docs/reviews/2026-10-18-library-tab-parity.md. Both HA surfaces
now share a stable main shell, empty Graphics board, bounded pointer/keyboard
divider and compact modal Add category. Existing category drag/move/new-category
and receipt/reconciliation behavior is retained. Category names align left and
separate counts align right with tabular digits on both surfaces; long names wrap.
Follow-up moves organization commands to right-click/keyboard context menus and
makes Saved/Deleted full-width; permanent filters/paging remain under Browse
categories rather than a sidebar. The earlier demo row/selection gaps are removed
by using the product UI directly; Templates scope remains an explicit difference,
not a completion claim. The later width follow-up above supersedes the transient
divider limitation. A separate
loopback-only in-app-browser visual check passed empty-board, 960 x 800 tab size,
170-to-230px mouse drag, keyboard resizing, 420 x 254.5 category modal, Enter,
duplicate rejection and Cancel/reset. That check found/fixed an overly tall
secondary dialog. Firefox automation was stopped by its URL-policy limitation;
Windows ran elevated and was not driven around that restriction. No live HA,
key, board or private data was read. The hosted Green preview/package is unchanged;
the current static graph contains thirteen files without the retired scheduling
prototype and cannot supply the local fixture backend. Any future hosted update
requires a supported backend/install plan and separate approval.

BACK-057 reconciliation (2026-10-18): superseded checkpoint narratives were moved
unchanged into [the checkpoint archive](docs/archive/checkpoints/through-2026-10-18.md).
Historical decisions, approvals, IDs, source revisions and execution evidence are
preserved, but are not standing instructions. Existing uncommitted implementation
and documentation changes remain intact. This cleanup changes no runtime behavior,
contract pin, package, deployed static file, database or gate.

### Implementation and evidence

- SPEC-006: shared portable Playground corpus consumption is complete. HA's lock
  pins VestaHome 16718752a263b2350880132ae1b265f7d342502f; HA's latest committed
  source is 46698dd3bdcb6a2219a8455684756428a6bbd609. Parent VestaHome's
  docs/validation/SPEC_006_CONSUMPTION_AUDIT.md maps the independent consumers.
  Fresh audit evidence: pin/generated-file verification, 30 focused Python tests
  and all 224 frontend tests passed, zero failures/skips. No imported/generated
  contracts changed; the parent's formatting.md correction is status prose only.
- HA-001 / HA-002: independent package/config flow, connection edit/reauth,
  Local API client/coordinator, refresh/status and authenticated publication exist.
  Installed/release acceptance and the deferred upstream heartbeat gate remain open.
  Physical acknowledgement is separate from observed readback and local storage.
- HA-003: direct board editing, visual preview, virtual Playground/Current,
  catalog-backed permanent Library, Save/edit/category/order/drag/recovery and
  confirmed Publish History are implemented. Latest uncommitted History management
  adds single/bulk Cancel-first deletion, metadata rows/inline actions, Ctrl/Shift
  selection and exact-request reconciliation. Current, Saved and draft stay separate.
  History schema one remains readable/publishable without startup migration;
  schema-two deletion requires explicit Upgrade History on an older store.
- Final pinned foundation gate passed 501 tests after the desktop/date follow-up,
  including source policy, contract import and package checks. The
  frontend gate passes 283 tests, no failures/skips. Local synthetic menu checks
  verified right-click, Shift+F10, Escape/focus return, category ordering and
  Cancel on Move to new category; no publish occurred. Storage scale gate
  passed all twelve 1k/2.5k/5k workloads. These are offline/synthetic checks, not
  installed HA/auth/browser, Firefox/native clipboard, hardware or power-loss proof.
  Recorded Windows editing evidence was inspected, not rerun in this cleanup.
- Actual Linux HA/auth/browser cases are authored but their current execution is
  pending. No Linux/WSL or browser dependency installation is authorized here.
  Real scheduling execution and complete WPF parity are not claimed.

### Version and deployment distinction

| Surface | Identity / contents | Evidence boundary |
| --- | --- | --- |
| Hosted static demo | Last recorded worktree-572bb231d533; thirteen static files, disconnected/in-memory editor and Library review | Visual review only; no permanent Library/History is mounted; not refreshed by this cleanup |
| Prepared package | Committed HA 46698dd3bdcb; VestaHome-Assistant-private-preview.zip SHA-256 c7a218a8b70fa276dc8196612ebd1b6aeb180c97c658877334b303b41f04be1a | 97 files / 295215 bytes; offline inventory/hash/import verification, not install readiness |
| Package addendum | Separate digest-bound INSTALL_ACCEPTANCE.md/JSON beside the unchanged ZIP | Corrects first-use History guidance; does not alter the ZIP or add new runtime code |
| Current worktree | History management, Library parity and product-UI local review over disposable production storage | Uncommitted, not included in the prepared ZIP and not deployed to HA Green |

The prior ZIP/addendum and static backups remain unchanged under ignored artifacts.
No private integration/Library database has been installed on the owner's HA Green
by this work. [PRIVATE_PREVIEW.md](docs/PRIVATE_PREVIEW.md) owns the version-specific
procedure and approval/backup/rollback boundaries.

## Prioritized next work

The parent VestaHome TODO's Current delivery slices owns the joint order. The
previous October 20 list is preserved in the archived TODO snapshot; BACK-064/065
are fixed offline and are not new P1 implementation slices.

Next is consolidated connected UX (BACK-054/055/056/083, HA-003/WPF-014), including
the parent's ha-wpf-parity-bundle. Normal role/group/private/Quiet Hours/scheduling
setup and views must use the existing explicit backends. Bundle recent WPF
form/text/button parity into that work rather than making another prerequisite.
Then complete consolidated software/visual acceptance; installed Linux/HA/browser
proof remains for November owner resumption, followed by a separately authorized
physical pilot. Release/HACS packaging stays gated and separately resumed.

## Installed acceptance checklist

Pending, not permission to execute:

- [ ] HA-001: resolve or explicitly review the heartbeat deployment gate without
  undocumented overrides; do not infer approval from the owner's availability.
- [ ] HA-003 / ENG-005: execute the current isolated Linux HA/auth/browser cases
  when a supported, separately authorized route is available; CI stays deferred.
- [ ] HA-003: commit/review a new package containing current code only after
  explicit commit approval; retain exact source/hash evidence. No push by default.
- [ ] HA-003 / RMAP-006: agree target HA version, backup/rollback and restart window.
  Use only task-supplied keys if live API access is separately approved; never
  access locally stored/encrypted HA keys.
- [ ] HA-003: test real saved catalog items, editing, categories/order, recovery,
  Cancel/Overwrite and independent Current/draft with synthetic test content.
- [ ] HA-003: test History first use, preview/transfer/undo, confirmed exact deletion,
  original-request recovery, any explicitly approved upgrade and restart/reopen.
- [ ] ENG-005: record exact package/browser/version and outcomes; preserve data and
  stop repeated writes on uncertain results. Never copy a running SQLite file.

## Historical evidence

[Archive index](docs/archive/README.md). The compatibility headings below retain
old TODO fragment destinations; they are not another active backlog.

## Checkpoint investigation history (superseded status, retained evidence)

Moved unchanged to [checkpoint investigation history](docs/archive/checkpoints/through-2026-10-18.md#checkpoint-investigation-history-superseded-status-retained-evidence).

## First foundation slice

Historical only: [first foundation slice](docs/archive/checkpoints/through-2026-10-18.md#first-foundation-slice).

## Historical next slices (superseded; retained planning evidence)

Historical only: [planning evidence](docs/archive/checkpoints/through-2026-10-18.md#historical-next-slices-superseded-retained-planning-evidence).

## HA-002 pure input preparation — 2026-10-15

Historical only: [input preparation](docs/archive/checkpoints/through-2026-10-18.md#ha-002-pure-input-preparation--2026-10-15).

## Toolchain foundation pass — 2026-10-15

Historical only: [toolchain evidence](docs/archive/checkpoints/through-2026-10-18.md#toolchain-foundation-pass--2026-10-15).

Final visual check: one accent SVG clock, no legacy pseudo-clock, scroll frame
Tab index -1, Escape stays inside Settings, final revision confirmed. Latest
restart completed in 20.32 s (Library 18.48 s; tags 4.10 s; rotations 2.84 s;
platform imports 5.08/4.85 s), slower than the earlier sample. No fresh Activity,
sensor or schema error listed. BACK-150 / BACK-158 follow-up: startup variation
and a pre-ready shared Quiet Hours read briefly marked unavailable; verified
Refresh recovered once startup completed. No cause or startup speedup claimed.
Final screenshot: VestaHome artifacts/quiet-checkbox-20261124/live/quiet-time-picker-final.jpg.
