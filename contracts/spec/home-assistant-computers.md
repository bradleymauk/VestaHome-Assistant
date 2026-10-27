# Computer management and execution choices (BACK-054 / BACK-055)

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

Normal HA setup may initialize wholly absent private authority once and activate
matching complete state using HA's configured HTTPS origin. HA manages the
checkpoint beneath its configuration tree, separately from identity and ledger
stores. Partial, foreign, unsupported or inconsistent state is unavailable, never
reset. Existing explicit external-checkpoint configuration remains supported.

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
