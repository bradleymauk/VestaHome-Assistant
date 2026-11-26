# Computer management and execution choices (BACK-054 / BACK-055)

## Transport requirement update (2026-11-02)

[LAN-only client transport](home-assistant-client-transport.md) supersedes earlier
HTTPS/WSS-only admission in this document for Windows and future macOS clients.
Local HTTP/WS and optional HTTPS/WSS share LAN admission; HTTPS retains normal
certificate checks. Installed/runtime acceptance remains separate from offline proof.

This document describes the legacy execution-flag baseline. The approved design in
[connected-computer-roles-and-privacy.md](connected-computer-roles-and-privacy.md)
records newer owner decisions: User/Owner/Admin, a common role/ownership scope
for linked computers, removal of Publishing/Scheduling switches, and a userless/
computerless HA controller. Private content is hidden in HA too. HA directly
performs warned/confirmed linking and migration. Versioned role/library/identity/
scheduling backends now implement those requirements through explicit composition.
Legacy flags and version-one frames remain separate; they are not reinterpreted
as roles. Normal setup/UX activation follows the root TODO's consolidated slice.
No migration of unreleased development stores is required or implied.

The explicit role-bound backend is now defined in `connected-library-v2.md`.
It uses fresh schema-seven content and version-two group roles, and refuses
legacy unguarded mutations on that content. Default setup/UX is not silently
activated by these backend APIs; fresh activation may reset development stores.

VestaHome Assistant owns its Shared Library inherently. There is no separate
Library enablement wizard or per-computer Library switch. Each approved computer
uses Shared Library; disconnect retains cached read-only viewing.

The HA settings page is named VestaHome, with the WPF brand-orange title/tab.
Titles/subtitles remain outside the scrolling body on every settings page in
both products. Computer membership is implicit; no Shared Library required label.
One bottom-right save applies auto-approval and edited computer execution choices
in a single compare-and-save revision. Invalid, stale or revoked rows reject the
whole batch; no partial change is persisted. Approval/revocation remain explicit
confirmed actions. Saving unrelated execution choices does not renew standing
auto-approval authority.

Publishing and Schedule execution default to yes for new approvals and are
editable independently per computer. Revocation blocks new admitted requests;
already dispatched physical writes cannot be undone. Auto-approve new computers
defaults to false. Enabling it is standing administrator consent for new pairing
requests only, never authentication alone or reapproval of a revoked computer.
The current granting administrator and normal browser token must remain valid;
a dedicated client token cannot grant itself permission.

For an existing computer, the HA browser's Approve computer button is the
administrator's explicit confirmation. The browser still obtains the
revision-bound review, submits the reviewed change, and checks the saved status.
The administrator can choose the role before clicking Approve computer.
HA applies the selected group role and approval in the same revision.
Computer management generates operation UUIDs on both local HTTP and HTTPS.

Normal HA setup may initialize wholly absent private authority once and activate
matching complete state using HA's configured local HTTP/HTTPS origin. HA manages the
checkpoint beneath its configuration tree, separately from identity and ledger
stores. Partial, foreign, unsupported or inconsistent state is unavailable, never
reset. After an approved Pair or Unpair settles all participants, the managed
gateway validates and reopens the settled checkpoint. Client Resume still
requires its own approval checks. Existing explicit external-checkpoint
configuration retains its separate activation workflow.

The standard HA backup hooks persist a restore-review marker, retire/drain gateway
authority, and pause/drain the retained Library worker before the backup. The live
copy is unpaused/disarmed after backup; the backed-up copy stays armed. Restoring
that copy blocks computer access and auto-approval until explicit administrator
review. Review leaves auto-approval off and every computer requiring fresh approval.
An interrupted backup can conservatively require the same review. VM/filesystem
snapshots taken outside these hooks do not gain an unsupported rollback-detection
guarantee. Uncertain edits, copies, approvals, and physical writes never replay.

The browser-only administrator command `vestahome/computers` accepts exact action
fields: status; auto (revision/enabled); edit (revision/client/publishing/scheduling);
save (revision/auto_approve/computers, each changed row containing exactly client,
publishing and scheduling, at most 256 unique approved clients);
revoke (revision/client); approve (revision/client/confirmed); restore-review
(revision/confirmed); retry-setup (confirmed, no paths). Revisions are canonical nonnegative decimal strings. Changes
are compare-and-save and fenced against the granting browser at commit. Status
contains revision, auto_approve, restore_pending, ready and bounded computers;
each computer contains client, approved, publishing, scheduling, shared_library
(always true). It contains no token IDs, token values or profile names.

Connected Windows execution performs a fresh read on its exact content-approved
Resume, without reconnecting or caching a grant. The inner version-one request
contains exactly version=1, kind=execution-policy-request, request=canonical UUID.
The result contains exactly version=1, kind=execution-policy-result, matching
request/client/coordinator/history, sharedLibrary=true and boolean publishing/
scheduling. Wrong binding, duplicate/extra fields, missing required Library,
disconnection or unavailable policy denies execution. Shared Library read/edit
authorization remains separate from these execution choices. Standalone Windows
operation retains its existing owner. This does not implement schedule handoff.

Publishing and Schedule tooltips use the selected board name:
`Publish the current Playground preview to {name}` and
`Schedule the current Playground preview to {name}`. The recurrence tooltip is
`Frequency`. Disabled actions retain their actionable prerequisite explanation.

## Pairing review notifications

A guided pairing request is eligible for review after the computer proves
ownership of its enrollment key. Home Assistant saves proved requests awaiting
review and restores their notification after restart. The notification clears
when no requests await review. The review record does not contain credential
material or administrator consent.

A verified first-time credential claim may wait briefly for the decision on
its exact request. Approval or denial wakes the waiting claim immediately.
Approval still requires current administrator authority before any credential
is issued. Clients reissue a pending claim within the same operation and retain
compatibility with Assistants that answer pending immediately.
