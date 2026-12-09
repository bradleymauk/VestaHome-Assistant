# HA-003 / ENG-009 repository-wide quality review

Review date: 2026-10-20. Scope: current uncommitted working tree, not the older
prepared installation ZIP. This is a risk-based source review, not a claim that
every line, dependency or runtime interleaving is formally verified. TODO.md owns
current status and priority; the parent VestaHome TODO.md owns immutable BACK IDs.

## Scope and evidence limits

The package inventory contains 105 Python, JavaScript and data/resource files.
The inventory was surveyed across domain, HA adapters, transport, persistence,
runtime, frontend and delivery/test tooling. Direct boundary inspection included:

| Area | Source/evidence reviewed | Result/boundary |
| --- | --- | --- |
| Logical contracts and compilers | domain/message.py, configuration.py, templates.py; pinned importer and contract tests | Logical-only immutable messages, duplicate-member rejection, bounded input and redacted credentials are established patterns; retained compilers are not deferred-UI exposure by themselves. |
| HA/auth/transport | config_flow.py, websocket.py, schedule_websocket.py, library_websocket.py, connection.py, client.py, frontend_setup.py | Admin-only surfaces, bounded non-redirecting private transport and ordinary Publish's dispatch guard are positive controls. Scheduled manual dispatch differs: BACK-064. |
| Lifetimes and background work | coordinator.py, presentation_source.py, history_capture.py, library_service.py, library_host.py, schedule_runtime.py | Generation fencing, retained worker ownership and acknowledgement/History separation are valuable. Scheduler-first shutdown leaves an admission hole: BACK-065. |
| Storage and recovery | library_database.py, installation/service ownership, content_backup.py, content_admin.py, mixed-recovery ownership and existing crash tests | Explicit paths, transactional generations/receipts, offline non-overwriting restore and retained template stores should be preserved. No new migration, data-loss or corruption defect was established by this review. |
| Frontend and accessibility | index.js, session.js, editor.js, Library/History/Manage/Settings panels, shared chrome/styles and associated tests | Session fencing and local-only preferences are positive. Settings dismissal and duplicate preview CSS are confirmed defects: BACK-067/068. |
| Test and delivery consistency | tests/ha/test_schedules.py, test_library_host.py, tests/ha_browser/test_workspace.py, review.html/transport, module packaging, README/ARCHITECTURE/FRONTEND | Offline suites miss the observed paths. Installed browser fixture/assertions and active feature descriptions have drifted: BACK-066/069. |

Generated catalogs/mappings were assessed through their integrity/consumer
boundaries rather than manually re-deriving protocol data. No vendor protocol
facts were changed. Existing upstream heartbeat, runtime acceptance and feature
gaps remain separate gates, not newly discovered findings.

No live HA, credentials, board, production data, desktop/browser interaction,
installation, restart, external request or hosted CI was used. The synthetic
publication target below records calls only; it never sends anything.

## BACK-064: P1 scheduled manual publication lacks a dispatch-time authority fence

Source: schedule_websocket.py:74/93; schedule_runtime.py:109/123; compare the
ordinary websocket_send admission callback in websocket.py.

The schedule adapter checks administrator permission on initial admission and
again before returning its response. Between those checks it awaits
ScheduleRuntime.manual(), including claim/storage waits and publication. The
runtime's final admission closure checks runtime/target/time/quiet policy, but
does not receive the requesting connection's lease/user/owner guard. Thus reply
suppression or an unauthorized reply can occur after a manual physical dispatch.

An isolated probe compiled the adapter's actual function body without HA
decorators, supplied an initially authorized fake connection, and ran the actual
ScheduleRuntime with a barrier-controlled fake store and fake target. Revoking
the user's admin flag while the claim was held produced one synthetic dispatch
followed by an error reply. Closing the request lease produced one synthetic
dispatch and no reply. This establishes the internal path, not an installed HA
exploit or a physical-board result; HA decorator/runtime behavior still needs its
separate acceptance lane.

Acceptance: propagate a current authority/connection/owner fence to the last
manual-publication admission point. Barrier tests must cover revocation,
disconnect, owner/target replacement and shutdown before dispatch; no target call
may occur in refused cases. Preserve exact request receipts and safe blocked/
uncertain reconciliation without automatic replay. Do not require a connected
browser for normally executing already-admitted durable background schedules.

## BACK-065: P1 scheduler-drain failure bypasses Library admission closure

Source: library_host.py:47-56; schedule_runtime.py:210; LibraryService.async_close.

LibraryHost awaits scheduler.close() before service.async_close(). If the former
times out, the exception handler records an error but never closes Library
admission. A source-module probe with a synthetic scheduler raising TimeoutError
left LibraryService.state == ready and its actual _admit() still accepted work.
No database or production owner was opened by that probe. In addition, sequential
independent 60-second drains do not enforce one end-to-end 60-second host budget.

Acceptance: fence new external work at shutdown entry while allowing already
admitted scheduler/SQL work to finish safely; do not simply prevent a claim's
required final receipt write. Apply a shared bounded shutdown deadline and retain
ownership on timeout/cancellation. Tests must hold scheduler/store work, exercise
each failure order, reject new requests and verify later safe drain. Never cancel
SQL or discard an owner to satisfy the deadline.

## BACK-066: P2 installed browser acceptance has stale fixtures and assertions

Source: tests/ha_browser/test_workspace.py:210-281, 361, 489;
tests/frontend/review.html:17/29; frontend/library-review.js:7.

The older synthetic Library browser case serves current review.html but replaces
neither its review capability token nor its production review transport endpoint.
The current transport refuses that placeholder. The case also expects the old
memory-only "lost on page reload" UI. Other assertions still require uppercase
Save/Cancel and a Current board region although production uses lowercase shared
commands and the Live board region. These are source-proven contradictions, not
a newly executed Linux browser failure.

Acceptance: reconcile each case's intended evidence surface (actual installed
HA versus product UI with a disposable production transport). Use real production
components and storage boundaries, not a parallel demo. Update obsolete label/
region/preview assertions while retaining behavioral coverage. Add dispatch-auth,
shutdown, Settings X/focus and computed CSS-size regressions. Execute the complete
isolated browser lane only on a supported authorized host; no required-test skips
or claim that offline string tests replace it.

## BACK-067: P2 Settings X remains hidden; accessibility coverage is incomplete

Source: settings-panel.js:22/28; dialog-chrome.js:10/15; styles.js:46.

Settings creates its original Close button with hidden. dialogChrome recognizes
the Close label and moves that same element into the title bar without clearing
hidden. An isolated production-module DOM-state probe confirmed that the promoted
dismissal control is still hidden; the global [hidden] rule is display:none
important. Boards/Scheduling consequently have no visible X (Escape still exists).
Existing chrome fixtures did not start from a hidden Close control.

Settings tabpanels also lack explicit accessible labelling relationships to their
tabs; keyboard helpers alone do not establish screen-reader parity.

Acceptance: make exactly one visible, accessible X delegate to the existing close
owner, preserve Cancel and Escape/no-submit/focus-return behavior, and give tabs/
panels complete stable relationships. Test all pages, invalid/unsaved input,
storage denial, reconnect/detach and reduced-motion guidance. Native/screen-reader
proof remains a later quality gate, not implied by a DOM fixture.

## BACK-068: P2 later Schedule CSS overrides shared inline-preview sizing

Source: styles.js:146 and 166.

The shared rule sets .schedule-editor .board to the centered 640px variable cap
and 8px margins. A later rule with the identical selector replaces it with a
480px cap and 16px margins. An isolated stylesheet inspection confirmed both
rules in that order. The existing source test finds the earlier declaration but
does not establish the cascade winner. Saved/History are not overridden by that
later selector. This is separate from the owner's later scheduling UX review.

Acceptance: give Schedule/History/Saved/Deleted detailed inline previews one
effective sizing owner, preserve proportional shrinking and row actions, and
verify computed sizes at normal/constrained viewports rather than matching only
an earlier source string. Do not resume unrelated scheduling features.

## BACK-069: P3 active documentation/deferred-feature ownership cleanup

Source: README.md:6 onward; docs/ARCHITECTURE.md Templates and mixed-recovery
sections; frontend/library-panel.js deferred Templates branches; settings-panel.js.

The active README still advertises a present Templates tab/mixed Deleted UI;
ARCHITECTURE still describes template-panel.js as the active installed/review UI.
The current Library deliberately does not construct it. Remaining unreachable
Template navigation branches and scattered local labels/CSS make future changes
harder to reason about, but file size alone does not justify a rewrite. Settings'
reduced-motion statement also needs precise scope: automatic Current honors the
media preference, while an explicitly requested preview has no equivalent check.
That distinction needs contract-consistent wording/behavior, not an invented policy.

Acceptance: reconcile active docs, feature inventory, shared/local string owners
and deferred UI branches; preserve historical evidence and intentionally retained
compilers/backend data/recovery. Keep missing Settings monitoring/polling controls
explicit under existing HA-003 rather than creating duplicate backlog work. Extract
presentation owners only where tests demonstrate a real coupling/duplicate policy.

## Review validation

The unmodified production code passes 366 frontend tests, 20 focused scheduling
tests and seven contract-delivery tests during this review. Earlier full offline
foundation evidence is recorded in TODO.md, not rerun or promoted to installed
acceptance here. Passing baseline tests do not negate the reproduced findings;
the probes specifically exercise gaps in those tests. No application fixes were
made in this review. No P0/data-loss/credential-disclosure defect was established;
that is not certification of their absence.
