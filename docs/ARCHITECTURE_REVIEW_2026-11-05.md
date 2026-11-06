# HA architecture and performance review — 2026-11-05

This source and isolated-runtime review covers request admission, persistence,
publication/recovery, backup, frontend ownership and presentation resources.
It does not establish physical-board performance or an installed HA hardware SLA.
Current implementation/backlog status belongs to TODO under BACK-146, HA-003,
BACK-130 and ENG-005; this report records evidence and bounded recommendations.

## Scope and method

The static inventory covers 292 Python modules (45,687 lines) and 114 JavaScript
modules (10,335 lines). The generated 1,457-line naming catalog is data, not an
authored-module refactoring target. Python AST inspection includes deferred and
type-only imports; its ten strongly connected components are coupling leads,
not ten proven circular-import failures. Request/commit ownership was traced
through native and connected carriers, LibraryWork/LibraryService, repository
transactions, rotation publication, schedule execution, content backup and the
workspace/managed-panel lifetimes. Tests use synthetic data and disposable stores.

## Findings and recommendations

| Priority | Finding and evidence | Recommended boundary and acceptance |
| --- | --- | --- |
| P1, corrected in this pass | Managed tabs used native disabling during reads, fading the selected tab to 45% opacity; History cleared its list before the fresh reply. Desktop frame capture reproduced blank intermediate content. | Keep tab geometry, focus and appearance; gate activation with the existing work owner and accessible busy state. Show explicit loading in the existing list surface. Verify no blank/missing-panel frames or opacity change and preserve failed-read/close/connection retirement. |
| P2, corrected in this pass | WPF had 20 unreferenced literal resources, chiefly obsolete token-setup UI and transition catalog duplicates. HA retained obsolete imported keys and separate Rotation/Quiet Hours literals. The failed frontend runner also swallowed its captured assertions. | Remove confirmed dead declarations only, preserve dynamic resource consumers, hash-pin reviewed WPF presentation sources, and retain HA-specific zone/connection help locally. Report failed assertions before failing the unchanged test gate. |
| P2 | `frontend/rotation-browser.js:read` reads policy before and after the page; each `editor.request` performs another policy read. Eight visible definitions therefore require eight definition reads and ten policy reads, excluding metadata discovery. Retained identical rows save DOM work but still repeat content reads. | First add content-free request-count/latency measurements. Then evaluate a bounded read-only page endpoint carrying exact source revisions, with fresh actor access before/after and retirement checks. Do not cache permission, parallelize writes or reuse a publication permit. Estimate 1–2 days for a measured design/prototype; protocol acceptance is separate. |
| P2 | `frontend/index.js` statically imports Library, Settings, History and Schedule owners at initial workspace load. Packaged JS totals 1,115,545 uncompressed bytes; Library and styles account for 139,784 and 124,007 bytes respectively. These are source sizes, not compressed network transfer or measured HA startup time. | Measure cold/warm module requests and parse time first. Consider lazy-loading dialog owners behind one cancellable creation promise, preserving the versioned relative module graph and initial inert shell. No bundler/dependency change is justified by this inventory alone. Estimate 1–2 days after baseline capture. |
| P2 | `library_service.py` is 817 lines and spans startup, bounded execution, typed Library/History/schedule access, adoption fences and backup. The host calls some private service/repository internals. The import graph links these owners through deferred imports. | Extract explicit typed read/write and maintenance ports while retaining one queue, one shutdown aggregate and existing commit fences. Move one operation family per change with its existing cancellation/backup tests. Avoid a generic service locator or a second queue. Estimate 2–3 days incrementally. |
| P2 | `connected_library_wire.py:parse` spans 372 lines; gateway dispatch and repository query dispatch are also large operation switches. Exact-field/operation admission is spread across family validators. | Extract family parsers behind an explicit closed dispatch table. Preserve duplicate-member rejection, exact field sets, byte bounds, unknown-operation refusal and canonical original lookup. Keep transport/authentication outside the domain. Estimate 1–2 days, one family at a time. |
| P2 | `frontend/library-panel.js` is 1,119 lines/139,784 bytes and still coordinates metadata, selection, paging, context actions, inline editors and recoverable writes. Schedule/History have separate render and close owners; some freshness predicates use complete JSON comparison. | Extract presentation/selection owners along the existing navigation, composer and mutation boundaries. Reconcile changed History/Schedule rows by stable identity only after successful fresh admission; preserve selection/scroll where valid. Never turn failed reads into empty collections or bypass original-outcome controls. Estimate 2–3 days over small slices. |
| P3 | Workspace base/subclass teardown, manager tab lifetime, panel drain and tooltip cleanup are separate cooperating owners. Review found the subclass already disconnects Schedule/tooltips; the base alone would give a false leak finding. | Consolidate a small documented disposable-owner contract and test actual detach/reconnect and failed loading. Do not centralize transport/mutation state in a visual manager. Estimate 0.5–1 day. |

## Architecture worth preserving

- Python remains independent of .NET, with logical messages and pinned shared
  contracts. Domain modules do not import Home Assistant, SQLite or sockets.
  Rotation's parent-package imports lead to pure transition/error definitions;
  they are a layering cleanup opportunity rather than an HA dependency.
- LibraryWork admits at most four audited readers and 32 ordinary jobs. A queued
  writer fences later readers, queue wait is bounded, and backup has a reserved
  writer slot. Increasing concurrency or adding another cache/queue would weaken
  understandable ownership without evidence of need.
- Access/principal checks remain live, including before/after connected results.
  Publication uncertainty retains original-operation ownership; imports and reads
  do not publish. Cancellation does not prove an already dispatched SQL/physical
  operation stopped.
- Metadata pagination avoids board payload decoding. Existing cursor/generation,
  private filtering, immutable-original reuse and read-only connection boundaries
  should survive any query refactoring.
- Backup/restore is a coherent, non-overwriting maintenance owner, not a browser
  filesystem API. Preparation and cleanup retain their actual drains through
  caller cancellation.
- Public static assets contain code only; private data uses authenticated WS.
  Content-addressed module URLs invalidate the full relative import graph.

## Performance evidence and limits

The existing socket-denied scale gate passed all twelve legacy/catalog,
regular/ordering workloads at 1k/2k/2.5k records, with unchanged allocation and
operation guards. One 2.5k catalog sample measured first page 28.5ms, reverse page
31.7ms, tail page 31.6ms, startup 464.9ms and backup 926.5ms. Traced startup peak
Python allocation was 103,825 bytes. These are local synthetic observations,
not p95 estimates, HA Green measurements, improvement claims or durable latency
requirements. The complete raw reports remain under
`C:/Dev/Vestaboard/artifacts/text-consistency/storage-scale.log`.

The highest-value next performance measurement is request count plus wall time
for opening a full saved-Rotation page and changing metadata, followed by cold
workspace module parse/transfer. Current evidence does not justify replacing
SQLite, changing journal durability, globally caching authority, raising worker
limits, removing bounds or introducing automatic write retries.

## Verification boundaries

The 2026-11-06 hosted browser follow-through found a real contrast defect for dark
HA accents on the fixed dark product surface. The text-theme owner now derives
contrast-safe foregrounds while retaining the selected accent fill, coalescing
theme refresh and canceling its pending frame on detach. Pure contrast/lifecycle
checks and actual browser coverage protect that boundary. The remaining initial
failures reflected obsolete notices/Deleted layout, a generic data-finish selector
matching board renderers, and legacy startup faults. Later investigation reproduced
two product defects: gateway identity lookup invoked a catalog-only transaction
on an admitted user-only store, and unsupported managed adoption could invalidate
that otherwise usable Library. Storage-family metadata dispatch and early feature
refusal preserve the original store and schema. Confirmation creation also needed
an explicit focus handoff after controls unlock, while subsequent retirement must
still refuse focus. Tests retain interaction, freshness, byte preservation and
no-replay checks; no private-content/controller boundary was broadened.

The full local foundation subsequently passes 1,900, frontend 968, gateway/storage
packet 32 and package 12. GitHub refused new hosted jobs because of account billing
or spending limits; the owner confirms the hold lasts until December. Remaining
installed-HA browser cases and required WPF Strict validation are not claimed green.

The reviewed UI uses actual product components with disposable synthetic
transport on desktop windows only. Existing browser CI must use desktop widths
1280/800; no phone/mobile review, emulation or viewport testing is authorized.
Foundation, storage, frontend and focused WPF evidence are recorded in TODO and
the pass handoff. Linux installed-HA/Chromium/Firefox jobs remain hosted CI proof,
not owner-device acceptance. WPF Strict stays fail-closed until its separate
native/protection test-isolation migration is complete; this review does not
authorize DPAPI tests or weaken that gate.
