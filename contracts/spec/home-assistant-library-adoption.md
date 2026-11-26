# Existing-data adoption execution candidate (BACK-054 / BACK-055)

## Transport requirement update (2026-11-02)

[LAN-only client transport](home-assistant-client-transport.md) supersedes earlier
HTTPS/WSS-only admission in this document for Windows and future macOS clients.
Local HTTP/WS and optional HTTPS/WSS share LAN admission; HTTPS retains normal
certificate checks. Installed/runtime acceptance remains separate from offline proof.

The owner-approved automatic owned merge contract in `connected-local-merge.md`
supersedes this document's manual migration-choice/review UX. The v1 framing,
repository restrictions, retained originals and compatibility guards below remain
the description of the existing implementation; they must not be repurposed as
an automatic owned merge capability by removing confirmations. BACK-103 owns the
separate implementation and activation.

Status: approved execution policies and explicitly composed candidate backend,
2026-10-26. Installed production capability and provider activation remain gated.
The ordinary mutation command set remains rename/move/edit; adoption uses its
own candidate framing, route and receipt participant. The existing
preflight, immutable apply plan, protected choices and live one-use review remain
the inputs; loading a draft never restores permission to execute.

## Candidate atomic command

Introduce a separately versioned and explicitly negotiated `adopt_saved_copies`
capability before admitting a new command. Unsupported peers reject it without
reserving an operation or changing content. Do not reinterpret an existing edit
command or advertise support from a read lease.

### Version-one negotiation and scoped contract pins

After an explicit content-approved Resume, the client sends one read-only
`{version:1,kind:"library-adoption-negotiate",request,versions,contract}` frame on
that exact connection. `request` is a fresh canonical nonempty UUID; `versions`
contains 1..8 strictly increasing positive Int32 JSON integers. `contract` is the
lowercase SHA-256 of the exact UTF-8 descriptor
`home-assistant-library-adoption-v1.json` after CRLF-to-LF normalization. The
descriptor binds request/result framing, numeric budgets, logical geometry,
atomic/order/capture/receipt/recovery policy and minimum coherent backup version.

The response is exactly
`{version:1,kind:"library-adoption-capabilities",request,status,selected,contract}`.
`supported` requires selected version 1 to occur in the offer and the exact
version-one descriptor digest in both request and response. A host without an
explicit adoption receipt owner returns `unsupported`; a configured host with no
matching version/digest returns `incompatible`. Both refusal statuses carry null
selected/contract. Duplicate/extra members, malformed strings/UTF-8/counters,
wrong correlation and contradictory selections are rejected. Each negotiation
frame is limited to 4096 bytes and four JSON container levels.

Successful negotiation is retained only by the current exact Resume/connection,
content approval, host/service and receipt owner. It is neither authority nor a
storage/health/capacity reservation. Every operation still rechecks trusted
principal/actor/epoch, identities, source review, target snapshot and precommit
fence. Prepare, Execute and original lookup all require compatible negotiation.
Unsupported/mismatched peers cause no checkpoint creation, operation reservation,
adoption dispatch or fallback. Existing read/ordinary-edit features may remain
available. Load/select do not negotiate; after restart, reconnect, service/receipt
replacement or retired Resume the caller must explicitly negotiate again.
Negotiation and reload never replay an original. Re-negotiation withdraws prior
support before sending and a failed/retired response cannot restore it.

The HA adoption contract uses a separate authenticated additive pin set, preserving
the existing WPF label/resource and logical-vocabulary lock unchanged. Its
descriptor, owning spec and both operation/negotiation corpora come from one
explicit committed parent revision. Import/check never fetches or executes
upstream code and never silently advances a pin. Default installed provider
composition stays unconfigured; this contract does not authorize deployment.

## HA trusted gateway configuration

Optional trusted local HA configuration supplies the existing provider through
`vestahome.gateway`. Absence/null or exactly `{enabled:false}` keeps it disabled
without opening gateway files. Enabled configuration contains exactly
`enabled:true`, `origin` and `checkpoint_directory`. The origin must satisfy the
LAN HTTP/HTTPS-root contract; it is never inferred from discovery,
client requests, forwarding headers, Describe or Local API board addresses.
The checkpoint path must be absolute and outside, and not an ancestor of, HA's
configuration directory. Existing worker-level plain-file/reparse and distinct
path checks still apply. Lexical placement cannot prove an administrator's
physical backup/storage independence.
Configuration is applied during domain setup/startup; this slice adds no YAML
reload service, UI editor or first-use provisioning command.

The application selects fixed identity and ledger directories beneath
`<HA configuration>/vestahome/gateway/identity` and `ledger`. All three stores
must already exist and be admitted in their existing formats; the independently
prepared guarded checkpoint is opened with first use forbidden. A missing,
partial, foreign, future or inconsistent set leaves the provider unavailable,
without initialization, migration, reseeding or repair. The observed identity/
ledger must match either the confirmed checkpoint or its exact pending successor.
A pending checkpoint remains pending for the existing explicit recovery review.
Ordinary Local API board setup remains independent of gateway configuration errors.

One process-owned runtime composes CoordinatorOwner, GuardedLedgerHost,
GatewaySessions and GatewayManagement under a fresh installation-owner object.
Actual session retirement is installed before guarded I/O. Successful setup
publishes the manager suspended: no coordinator activation, grant, client Resume,
pairing replay, token provisioning or adoption enablement occurs. The existing
normal-browser checkpoint inspection/review/confirmation explicitly activates
authority; the client then explicitly Resumes its already approved scopes.
The separate adoption control still requires its own explicit enablement and
exact-connection version negotiation. No browser/client command accepts these
trusted configuration fields.

Reconfiguration synchronously retires the old provider, browser/client leases,
runtime grants and coordinator before draining actual work. Old owners and path
reservations remain retained until cleanup completes; a new provider cannot reuse
them while an old worker is active. Invalid replacement configuration still
retires/drains the previous provider. Concurrent replacements refuse admission;
cancellation, owner replacement or HA stop cannot publish a late provider.
One retained stop task survives public cancellation/deadline expiry. Domain
reload and process shutdown own this runtime; individual board-entry reload or
removal does not. First-use preparation, destructive recovery, confirmation UX
and installed acceptance remain separate; configuration never blesses a restored
checkpoint or waives the November Linux deferral.

## Explicit first-use provisioning backend

The admin-only `vestahome/gateway/provision` backend is separate from startup,
provider configuration and the deferred UX. It uses only the already validated
trusted local gateway configuration and current process-owned Library. Requests
cannot supply a path, origin, actor, credential, store, digest or expected identity.
All actions bind a fresh normal-browser administrator reviewer; dedicated-client
content grants cannot provision an installation.

Exact actions are:

- `status`: no extra fields, or one canonical nonempty UUID `operation` for original
  lookup. Results contain only `state` and `operation`. States are `fresh`,
  `existing`, `incomplete`, `complete` or `unknown`; unknown never proves rollback.
- `review`: requires both `new_installation:true` and `independent_checkpoint:true`.
  These are the administrator's explicit independent first-use assertions;
  filesystem absence alone is not treated as proof of freshness. Read-only review
  returns `state:review`, a fresh operation UUID, one confirmation UUID and the
  configured local HTTP/HTTPS origin. It creates no files and expires after 30 seconds.
- `confirm`: requires that exact `operation`, `confirmation` and `confirmed:true`.
  The review is one-use, bound to the same live connection/user/token ID, unchanged
  target Library collection/configuration and owner generation. Another browser,
  expired/revoked reviewer, stale context or repeated confirmation cannot create
  another identity or reset any original.
- `reconcile`: requires an original `operation` and `confirmed:true`. Only a fully
  matching initial store set may receive its missing completion record. It never
  creates a missing participant or repairs malformed metadata; complete originals
  return their original completion, not a new provisioning operation.

Fresh admission requires absence of the whole gateway directory, independently
configured checkpoint directory, adoption database/registration and journal/WAL/SHM
remnants. Existing, partial, foreign or restored participants block new first use.
One retained Library worker rechecks collection and namespace before claiming an
administrator/host/shutdown-fenced permit. No HA identity API runs on that worker.
Retirement before claim creates nothing. After claim the fixed creation may be
inevitable; caller cancellation/revocation suppresses success but does not abandon
actual work or imply rollback.

The worker exclusively reserves the gateway directory and durably writes
`provisioning.json` before creating identity, physical empty ledger, independent
seeded checkpoint and create-only adoption receipts. It uses existing store
primitives, not migrations or replacement files. The empty ledger has no approvals
or receipts; the checkpoint binds its exact revision-one identity/generation-zero
hash. The adoption participant is scoped to the current Library and contains no
originals. No Library content, physical board, publication or schedule is changed.

Private intent/completion records are bounded duplicate-free version-one JSON
(4096 bytes each), binding operation, trusted context and originating administrator
ID. Files use exclusive creation and flush; POSIX directory synchronization is
attempted as well. `provisioned.json` is written last after complete cross-admission.
Startup refuses a journaled set without a valid matching completion. Existing
pre-provisioned legacy sets without these records retain their prior admission.
These files do not establish provenance against administrator rewriting/removal,
coherent rollback or untested hardware power loss; independent checkpoint checks
remain mandatory.

Interrupted setup preserves its exact original and partial files. New confirmation
never reruns it. Explicit completion recovery requires the original intent, exact
empty identity/ledger/checkpoint and zero-receipt participant; missing, modified,
later-used or malformed sets remain blocked without reset. Lost successful replies
are settled by explicit original status, including after restart. The configured
receipt expectation stays retained for coherent backup even after a failed attempt.
Runtime replacement/stop retires review/permits and drains provisioning before
opening replacement authority paths. No provider activation, pairing approval,
Resume or adoption enablement is part of provisioning.

## HA application enablement

The application registers the admin-only `vestahome/library/adoption` control
command. Its exact fields are `id`, `type` and `action`; `action` is `status`,
`enable` or `disable`. Mutating actions additionally require `confirmed:true`.
No request may supply a path, store, actor, installation identity or credential.
All actions bind a fresh live normal-browser administrator reviewer, with the
existing disconnect, token revocation, active-user, expiry and owner checks.
Dedicated long-lived clients cannot enable adoption with their content grant.
The result contains only `enabled` and `changing` booleans; failures are fixed
payload-free classifications.

Normal setup and process restart leave adoption disabled. Explicit enablement
requires a ready process-owned Library and an already initialized canonical
`adoption-receipts.sqlite3`/`adoption-receipts.registered` pair in its private
directory. The existing read-only cross-admission runs on the retained serialized
Library worker. It validates the complete receipt schema, collection, generation,
originals and created-record references against the current Library. This command
never initializes, migrates, repairs or resets either participant. Missing,
foreign, future, partial or corrupt sets remain unchanged and disabled without
poisoning ordinary Library reads/edits. Existing explicit offline participant
initialization is a separate prerequisite, not an automatic setup fallback.

Successful enablement publishes a fresh receipt-owner instance only after the
administrator and current host are rechecked. Concurrent enables are refused;
caller cancellation, revocation, replacement, disable or stop cannot revive a
late result. Actual validation remains owned and drained after caller cancellation.
The configured receipt expectation remains retained for coherent backup even
after disable or failed validation, including loss of both receipt files.

Disable immediately withdraws the exposed receipt owner and retires only adoption
commit permits; ordinary edit grants remain intact. Retirement before claim denies
COMMIT. After a permit has been claimed, COMMIT may already be inevitable: late
disable suppresses delivery but preserves the complete original outcome for
explicit lookup after re-enable and fresh negotiation. Neither case retries or
replays an original. Re-enable never reuses an earlier negotiated receipt owner.

Domain reload, Library retry and integration stop retire enablement. Board-entry
reload/removal does not own this process-wide participant. Shutdown fences
admission immediately and retains one drain through optional validation and
actual SQL cleanup; cancelling the public stop waiter does not abandon it.
Enablement is process-local, not a new persisted setting or backup participant;
receipt schema and coherent bundle version are unchanged. This control does not
construct the separately configured trusted gateway management/identity provider,
grant content approval, waive confirmation/recovery UX or authorize deployment,
installed HA/device access or the November-deferred Linux acceptance run.

## Operation execution

One reviewed apply plan becomes one original operation, one bounded transaction
and one generation advance. It contains only explicit new categories and new
independent saved-board copies. Keep-local and map-existing choices create no
records. No overwrite, merge, rename, delete, bundled replacement, template,
schedule, credential, physical board or publish operation is included. An empty
creation set is a local no-op; it reserves no operation and advances no generation.

Before Prepare, revalidate the exact source snapshot, profile/catalog/collection
stamp, explicit choices and immutable proposal through the retained live review.
Bind the exact canonical command bytes to the original identity, current trusted
registration/actor, approval epoch and original stamp. IDs must be canonical,
nonempty, fresh and mutually unique across every new category and board. Names
must pass the shared canonical/reserved-name rules, including installed bundled
names and concurrent user creations. Mapping requires an active existing category
at its reviewed revision; a proposed category must occur in this same command.

The server checks the complete expected generation, catalog binding, identities,
names, mappings and payload bounds again within the retained Library worker's
transaction. It claims the existing fresh, one-use authorization permit before
COMMIT. A changed source invalidates client review; a changed target conflicts
the entire command. Neither path silently adjusts the proposal.

## Ordering, revisions and time

Approved policy: append new user categories after existing user categories and
before the final Saved system sentinel, ordered by the
captured source category ordinal. Within each destination category, append copied
boards after existing boards, ordered by captured Saved source ordinal. Do not
derive order from UUIDs, alphabetical display order or current timestamps. Mapped
categories and pre-existing user records retain their positions and revisions.
Only the Saved sentinel's internal position advances to preserve its final slot.
Allocate positions using the Library's ordinary ordering owner, inside the same
transaction. Exhaustion/overflow rejects the complete operation; never silently
renumber unrelated records or split the batch.

New records start at revision 1. Copies preserve the source logical message and
source capture instant, normalized to the exact UTC timestamp form accepted by
the shared Library. Capture time describes the original saved content, rather
than the import wall clock. Invalid/unrepresentable timestamps block review;
never substitute now or truncate precision silently. The receipt records the
server commit instant separately. Existing content timestamps remain unchanged.
Local source records remain untouched after success, failure or acknowledgment.

## Capacity, persistence and recovery

Admission must precompute and enforce command byte, logical payload, record,
position and original-receipt budgets for the whole command. Exact limits belong
to the negotiated version and shared vectors, not a platform-local silent default.
Capacity failure occurs before content changes. Pending/uncertain evidence cannot
be evicted to make room. Do not implement automatic chunking or a continuation
queue; a smaller selection requires a newly reviewed proposal.

Windows durably saves the exact prepared original in a dedicated protected
operation checkpoint before dispatch. An adoption-choice draft is insufficient:
it stores neither command bytes nor a live review. HA stores the content changes,
new generation and complete correlated original receipt atomically in the same
Library transaction. No second content journal or cross-system atomicity claim.
Do not expose success until the correlated receipt is validated and local recovery
state is durable. A failed local save after remote commit remains uncertain.

| Event | Required result |
| --- | --- |
| Unsupported capability, invalid choice or budget failure | No dispatch/content changes; explicit failure |
| Target stamp/name/ID/category conflict | Whole transaction rejected; no partial categories or boards |
| Cancellation or revocation before commit permit | No commit; preserve any reserved original evidence |
| Cancellation/revocation after permit claim | Commit may be inevitable; suppress stale delivery and reconcile original |
| Crash before server COMMIT | No partial content; original lookup remains non-executing |
| Lost reply or failed local receipt save after COMMIT | Uncertain; explicit lookup with exact original, never resend |
| Lookup confirms committed original after later edits | Report that original receipt; never replace it with current content |
| Expired/unknown/mismatched original | Unconfirmed; explicit fresh review and acknowledgment policy, never infer rollback |
| Partial/corrupt/misbound checkpoint restore | Fail closed; no subset publication, replay, reset or repair |
| Matching whole-store rollback | Not detectable by an ordinary local file; independent continuity evidence is required |

Prepare/Execute/lookup use the existing same-session and retained-worker lifetime
rules, but require explicit new codecs and command admission. Restart, reconnect,
timeout, draft reload and acknowledgment never execute adoption automatically.
Acknowledgment records an unconfirmed disposition; it is neither a success receipt
nor permission to reuse old IDs. Later new adoption requires a new fresh review,
new original identity and verification that proposed target IDs are still fresh.

## Candidate wire framing

`SharedLibraryAdoptionJson` in Windows and HA's independent
`gateway_library_adoption_wire` implement the following review candidate. The
shared corpus is `test-vectors/home-assistant-library-adoption-v1.json`.
This does not extend the admitted mutation command set or imported HA pins.
Syntax admission proves neither currentness, freshness, installed catalog
agreement, authorization, retained review, receipt durability nor execution.

Every object has exactly the listed fields; duplicate members (including escaped
aliases), unknown fields, malformed UTF-8/scalars, trailing JSON, comments and
non-JSON numbers fail. JSON integer constants such as version must be integer
tokens, not floats or booleans. UUIDs are nonempty lowercase canonical D strings.
Counters are canonical decimal strings in `0..9223372036854775807`; revisions and
token sequences are positive. Source ordinals are in `0..2147483647`.

The original request object has `version: 1`, `kind: "library-adoption"`,
`request` (correlation UUID), `phase` (`prepare`, `execute`, `reconcile`),
`proposal`, and `token`. Prepare has a null token; Execute and non-executing
Reconcile carry exactly `{collection, sequence, nonce}`. Collection matches the
proposal stamp; the nonce is a UUID. No client-supplied actor grants authority.

The proposal has exactly:

| Field | Candidate syntax |
| --- | --- |
| `stamp` | Existing snapshot stamp v1: exact installation/history/collection/generation binding |
| `catalog` | Existing `{id, revision, sha256}` binding: ID `[A-Za-z0-9_-]{1,128}`, positive revision, lowercase 64-digit SHA-256 |
| `command` | `adopt_saved_copies` only |
| `categories` | At most 16 `{source, id, name}` creations in strictly increasing source order |
| `boards` | At most 32 `{source, id, name, category, category_revision, captured, message}` copies in strictly increasing source order |

The combined creation set is nonempty; an empty local plan stays a local no-op.
Creation IDs are unique across both arrays. Names are canonical shared Library
names (1..80 UTF-16 units), unique ignoring ordinal case within each namespace;
creating the reserved Saved category is rejected. Board names may contain `:`.
A board targets either a category created in this proposal with null
`category_revision`, or an existing category with a positive reviewed revision.
All references to the same existing category agree on that revision, and no
existing-category reference may collide with a newly created board ID.
Installed reserved identities, current names/IDs, bundled records and active
category revisions still require authoritative whole-plan validation later.

`message` is the strict portable logical message v1 (6 rows, 22 columns, 132
logical names), never provider codes. `captured` is required and uses
`yyyy-MM-ddTHH:mm:ss[.ffffff]Z`, with 1..6 fractional digits when present and a
valid calendar instant. Offsets, missing times, leap seconds and greater
precision are rejected, without rounding or substituting the clock. The same
format applies to the server receipt's independent `committed` instant.

Candidate request and response limits are each 262144 original UTF-8 bytes and
eight JSON container levels. These limits bound framing only; they do not
establish negotiated Library, position, storage or retained-receipt capacity.
The codecs own accepted bytes and losslessly re-encode those exact bytes;
they do not normalize, sort or mint a new original. The reviewed-plan builder
below establishes canonical candidate bytes; the retained checkpoint owner must
retain those exact bytes before Prepare. Equivalent reserialized bytes are not
assumed interchangeable.

Responses have exactly `version: 1`, `kind: "library-adoption-result"`,
`request`, `phase`, `status`, `token`, `result`, `code`. Request and phase match
the admitted original. Prepared is Prepare-only, pending is Reconcile-only;
both have a matching-collection token and null result/code. Committed is
Execute/Reconcile-only, with the exact original token and null code. Its result
is exactly `{generation, committed, categories, boards}`: generation advances
by exactly one without overflow; each creation appears once in proposal order
as `{id, revision: "1"}`, with no omissions or extras. This receipt is evidence
about the original, not a replacement current snapshot. Failed has null
token/result and only `conflict`, `denied`, `expired`, `invalid`, `unavailable`
as its safe code. No parser or rejected private payload text is exposed.

The opt-in HA checker takes an explicit parent corpus path and its exact SHA-256.
It does not copy/import the candidate into locked contracts or contact HA.
Positive/negative vectors and isolated local tests establish codec agreement;
these checks alone do not establish transaction or runtime acceptance. The backend
evidence and remaining production gates are described below. November's Linux
harness deferral is unchanged.

## Canonical reviewed-plan construction (candidate, read-only)

Windows `SharedLibraryAdoptionReviewOwner.BuildCommandAsync` consumes the exact
confirmed owner-bound live choice review. Inventory-only reviews, substituted
proposals, foreign owners, reused reviews and stale sources fail. It repeats the
existing fresh local/complete shared/local/probe/local comparison sequence,
rebuilds every captured explicit choice under the same policy, and applies final
lease/generation/cancellation fences before returning any candidate bytes.
Local attribution is part of that exact source binding: Saved/Deleted/History
actor references, schedule actors and the committed action-attribution dictionary
all invalidate review when changed. Attribution timestamps bind exact offsets;
dictionary insertion order is irrelevant. Attribution records count against the
whole source-review budget and must pass the existing attribution validator.
The private draft fingerprint domain advances to `AdoptionDraftBinding|v2`;
earlier fingerprints cannot restore matching choice drafts. Existing draft files
are preserved and need fresh choices/review. The draft envelope version and wire
contracts do not change; local actors are not copied into the wire command.

A completed nonempty result contains an immutable candidate bound internally to
the exact retained Resume lease and externally to its selected profile, accepted
approval epoch, request UUID, catalog and stamp. These are comparison metadata,
not an HA actor assertion or durable/current authorization. The caller provides
the request UUID; the builder allocates neither server operation identity nor new
content IDs. All content IDs/names/messages come from the reviewed choices and
captured source. Existing category revisions come only from the reviewed active
shared categories; proposed-category references carry null revision. The builder
never overwrites content, adjusts choices, sorts by identity or splits a batch.

The canonical Prepare representation is compact ASCII JSON without BOM, trailing
newline or insignificant whitespace. Fields use these exact orders:

- Root: `version, kind, request, phase, proposal, token` (Prepare/null token only).
- Proposal: `stamp, catalog, command, categories, boards`.
- Stamp: `version, coordinator, history, collection, generation`.
- Catalog: `id, revision, sha256`.
- Category: `source, id, name`.
- Board: `source, id, name, category, category_revision, captured, message`.
- Message: `version, rows, columns, bits`, with all 132 logical names in row order.

Arrays retain captured source ordinal order. UUIDs and decimal strings use the
existing canonical syntax with invariant formatting. Quotes and backslashes in
names use `\"` and `\\`; printable ASCII otherwise remains literal, including
`+`, `<`, `>` and `&`. Every UTF-16 unit outside U+0020..U+007E is escaped as a
lowercase four-digit `\uXXXX` sequence, including both units of supplementary
scalars. No Unicode normalization, culture-sensitive conversion or short control
escapes are applied. Capture instants convert exactly to UTC and always use six
fractional digits: `yyyy-MM-ddTHH:mm:ss.ffffffZ`. Any sub-microsecond source
precision is rejected before constructing an original, without rounding.

The entire serialized command must pass the independent candidate admission
shape/budgets. A nonempty plan at exhausted generation also fails. Completed
empty plans have `IsNoOp: true` and no command, require no request identity, and
reserve or dispatch no adoption operation. Failed/busy/closed results contain no
command and are not no-ops. Cancellation can stop the waiter while the retained worker drains;
late results cannot expose a candidate. `Encode` returns defensive exact bytes;
re-encoding is never a replay or dispatch. Incidental diagnostics suppress private
names, messages and identity metadata.

The four `canonical-builder-*` cases in the shared corpus are exact output
examples covering mapped/proposed categories, UTC conversion, Unicode, quotes,
backslashes, ASCII punctuation and control escaping. Windows compares actual
review-bound output byte-for-byte and HA independently admits the same examples.
The builder itself performs no reservation or dispatch. The explicit backend
below requires fresh independent admission and the protected original checkpoint;
installed production activation remains subject to the delivery gates.

## Explicit protected original checkpoint (Windows candidate)

`SharedLibraryAdoptionCheckpoint.Create` captures the exact canonical Prepare
candidate and its independently selected profile and approval epoch. It creates
neither files nor operations. There is no restored live review, automatic exchange,
retry, reset, acknowledgment or queue. Construction-time evidence remains distinct
from current authorization, server durability and receipt persistence.

| State | Retained evidence | Only forward transition |
| --- | --- | --- |
| `prepared` | Original Prepare | `MarkPreparing` |
| `preparing` | Original Prepare, possibly dispatched | Correlated prepared response to `reserved` |
| `reserved` | Prepare and reservation/token | `MarkDispatched` constructs exact Execute evidence |
| `dispatched` | Prepare, reservation and possible Execute | Complete Execute receipt, or `BeginReconciliation` |
| `reconciling` | All prior evidence and one explicit original-outcome query | Complete receipt for that exact retained query |
| `committed` | All original evidence plus complete correlated receipt | Terminal; no reset, replacement original or execution |

Every immutable transition must be durably saved before any separately admitted
future exchange. Possible-Prepare and possible-Execute markers do not claim actual
delivery. A reserved original never reuses its Prepare request UUID for Execute;
lookup also uses a distinct nonempty UUID. Execute/lookup preserve the original
proposal bytes exactly and use only the originally admitted reservation token.
No newer snapshot, replacement proposal, current clock or fresh token substitutes
for original evidence. Lookup is non-executing. One retained lookup correlation
remains available as evidence; it cannot be silently replaced with a new query.
Pending, failed or mismatched replies leave the immutable original unresolved.
Unknown reservation after Prepare stays unresolved without inventing a lookup
token. No failed reply is interpreted as rollback or permission to resend.

Only a complete receipt admitted by the strict adoption response codec can
transition to `committed`: exact request/phase/token correlation, original
generation plus one, every original category/board ID in proposal order at
revision one and a separate valid commit instant. The raw admitted receipt bytes
are retained; current content cannot replace that original receipt. The in-memory
state means receipt confirmation only; success remains unreported until the
replacement checkpoint is durably saved by the retained exchange owner.
All public evidence copies are defensive and incidental diagnostics omit payloads.

Private checkpoint JSON version 1 has exactly
`version, profile, epoch, state, preparation, reservation, execution, query, receipt`.
Profile is exactly `{origin, coordinator, history, client}`; epoch is a positive
canonical decimal string bounded by signed 64-bit range. Evidence fields contain
canonical base64 of exact original UTF-8 bytes, or null when that phase has not
occurred. A phase's absent/present fields are reconstructed through the same
transition graph and compared to the complete stored shape; missing, extra,
partial, inconsistent, malformed UTF-8, duplicate-member, unknown-version,
noncanonical-base64 or misbound state fails closed. Individual evidence fields
remain bounded by the 262144-byte candidate wire limit. The whole plaintext is
bounded at 2097152 bytes and three JSON container levels. This private format is
neither an imported contract nor a new HA schema or capability.

`FileSharedLibraryAdoptionCheckpointStore` takes one explicit dedicated absolute
local operation directory, original expected profile and approval epoch. There is
no default path or production composition. It protects the complete envelope
with CurrentUser DPAPI and a separate hashed purpose string
`VestaHome|HomeAssistantAdoptionCheckpoint|v1`, distinct from choice drafts,
read caches, edit recovery and credentials. Ciphertext is bounded at plaintext
limit plus 65536 bytes. The store zeroes its temporary plaintext/ciphertext byte
buffers after use.

Construction and a genuinely absent first-use read create nothing. First save
requires a successful null read and a `prepared` original. Existing partial,
corrupt, missing, reparse-point, wrong-context/epoch or locked state never repairs
or reinitializes itself. The store retains exclusive ownership through admitted
work and disposal. Replacement requires the exact last read/saved object, the
exact last observed ciphertext digest and one complete legal forward successor;
forked originals, skipped phases, regression and same-state saves fail.

A same-directory encrypted temporary file is durably flushed before atomic rename.
That rename is the local commit boundary. An error after it cannot prove rollback;
failed writes invalidate save admission until explicit reread. Cancellation before
the boundary retains old evidence; cancellation afterward cannot imply that the
replacement was undone. Disposal drains actual worker/protection/file work before
releasing ownership. Encrypted crash orphans are never promoted automatically.
No file deletion, history eviction, receipt aging or reset API is introduced.

Isolated tests use synthetic data and owned temporary paths, including ten actual
child-process exits before/after initial save, possible Prepare, possible Execute,
lookup and reconciled-receipt replacement. Existing operation files survive as one
whole old or new checkpoint. An interrupted initial save remains partial and
unusable, rather than being promoted from an orphan. This proves local checkpoint
crash boundaries, not HA transaction crash safety or physical publication.

The explicit history/exchange composition below supplies placement, capacity and
independent original-outcome verification. The coherent bundle contract below
preserves the receipt participant; production capability activation remains gated. A matching
whole-directory rollback cannot be detected by this ordinary file alone. Reloaded
metadata never authorizes Resume, execution or replay, and does not complete any
of those production gates. The owner-deferred Linux harness remains deferred.

## Retained read-only recovery owner (Windows candidate)

`SharedLibraryAdoptionRecoveryOwner` takes lifetime ownership of one explicit
checkpoint store plus independently selected original profile and approval epoch.
Construction performs no I/O. `LoadAsync` explicitly reads and revalidates the
complete private envelope, even for a custom store implementation. All original
states, including committed, may be loaded without a Resume or network connection.
A missing first-use record remains absent. No load initializes, repairs, saves,
resumes, looks up, executes, acknowledges, resets or replays anything.

The owner retains an in-process continuity anchor after a successful nonempty
load. An explicit reload admits only identical original evidence or one exact
legal forward checkpoint transition. Missing, regressed or forked records cannot
replace that anchor, including after an intervening failed load or invalidation.
Failure clears visible evidence without discarding continuity knowledge. A new
owner after restart still cannot detect a coherent whole-store rollback; the
independent production continuity gate above remains mandatory.

An explicit `ReviewAsync` requires the exact currently loaded checkpoint object,
not an equivalent object from another owner, an old selection after reload or a
choice draft. Committed originals retain their receipt and do not enter unresolved
recovery review. The caller separately supplies an already accepted, current,
content-approved Resume and the independent catalog/read context. Its exact
origin/coordinator/history/client and approval epoch must match the original;
catalog ID/revision/hash must equal the original proposal's catalog. No source
snapshot, cached page or caller assertion can replace those bindings.

Review re-reads the protected checkpoint before downloading and again after the
complete current Library and final live stamp probe. Both reads must exactly
match the selected original's entire evidence, not merely request ID or state.
Changed, missing or unreadable evidence at either boundary fails without exposing
a partial comparison. The download uses the existing strict page/cache contracts,
one fixed stamp, fresh correlation IDs and whole page/byte/deadline limits; the
final probe is included in those limits. Installation/history/collection changes,
regressing generation, catalog changes, mixed pages and lost local lease currentness
all fail. A later complete shared generation is allowed for comparison.

The result is a distinct `SharedLibraryAdoptionRecoveryReview` containing the
unchanged original checkpoint and complete current shared snapshot. It is neither
an adoption choice review, committed receipt, rollback proof nor dispatch grant.
Presence or absence of proposed target IDs, matching current content and later
edits never settle the original operation. No local source reader is used: the
protected original bytes remain the evidence even when standalone content changed.
Review performs only Library reads, with no adoption-operation lookup or mutation.

One retained operation runs at a time; overlap returns Busy without queuing.
Each admitted operation replaces visible review state, and selection invalidation
fences in-flight work by owner generation. The `Review` property hides the live
snapshot immediately when its exact borrowed Resume retires; local `Current`
evidence may remain available offline until the next operation or invalidation.
Retained references are point-in-time data, not renewable permissions. No API
consumes the review as an execution or acknowledgment grant.

Caller cancellation and the whole-review deadline stop the wait and invalidate
delivery while noncooperative owned store work remains retained. Close fences
admission immediately, cancels/drains actual owner work and disposes the store
once. Store cleanup failure stays a payload-free failed shutdown outcome. The
application continues to own the borrowed Resume and drains its actual transport;
the recovery owner never disposes that connection. Original checkpoint files
are unchanged by load, review, invalidation and shutdown. No default production
path, runtime activation, new HA schema or capability is introduced.

## Approved execution policies (2026-10-26)

The owner approved append/source-capture, atomic whole-selection execution and
protected recovery policies. New user categories and boards follow existing user
records in reviewed source order; existing contents and revisions are not
rewritten. The established `Saved` system-category sentinel remains final: only
its internal position advances as user categories are appended before it. Other
existing category positions remain unchanged. Capture instants
remain those of the source; the adoption receipt records a separate commit time.
Any conflict or exhausted ordering/receipt capacity rejects the entire selection.
No overwrite, rename, partial application or automatic chunking is allowed.

Windows recovery belongs below the VestaHome application-data HomeAssistant
connection scope, separate from editable Library data. Loading never resends.
Restored evidence must be checked independently against HA; unknown outcomes
remain unconfirmed. Unresolved evidence is never evicted to admit new work.

## Delivery gates

The policy approval permits backend implementation, not deployment, live-device
access or capability advertisement. Production composition must use independent
original-outcome verification and the coherent participant bundle contract below.
The negotiated schema, numeric budgets, strict independent .NET/Python codecs,
shared positive/negative vectors, transaction crash tests and retained receipt
capacity policy must be implemented together before advertising the capability.
This candidate specifies behavior without extending existing imported pins or
activating installed production provider writes.

## Explicit candidate backend and recovery history

The candidate backend is now an explicit opt-in composition. Normal installed HA
setup supplies no adoption receipt participant and advertises no adoption
capability. A configured candidate route uses the same retained principal,
accepted content Resume, coherent read stamp, installation/history identity,
trusted registration/client/actor/approval binding, serialized Library worker and
one-use precommit fence as existing edits. The complete original proposal and
trusted context bind its receipt fingerprint; caller request IDs cannot change
the original reserved operation. Lookup never performs a creation.

HA uses a separate private version-one SQLite adoption-receipt participant in the
same directory as the catalog. Explicit initialization does not repair missing,
partial, corrupt or misbound stores. It requires disk-backed rollback journals
and EXTRA synchronization for every transaction participant, matching the
established attribution super-journal composition. Main Library schema six is
unchanged. Content, original result, generation and configured attribution all
commit through the same SQLite transaction. A failure before COMMIT rolls them
all back; lost delivery after COMMIT does not undo them. Actual isolated child
process exits test both boundaries.

The participant reserves at most 256 originals, each with a logical 8192-byte
complete-result allowance (2 MiB total payload capacity). It evicts neither
pending nor committed receipts. Exhaustion rejects Prepare before any creation;
an already reserved operation can still complete. This is a logical receipt
budget, not a promise that a disk cannot fill. Any storage failure rolls back or
remains uncertain; it never implies success. A participant high-water generation
rejects an older Library restored beside newer adoption receipts. A matching
rollback of all participants is not detectable by these ordinary files alone.

Names, target identities, catalog, reviewed destination category revisions,
collection and generation are checked inside the transaction. Immutable catalog
names/identities and retired identities remain reserved. New boards use lower
descending ranks than existing visible members, in source order. Empty
destinations receive a fresh bounded rank range. Exhausted rank space rejects
the whole selection rather than renumbering existing members. Capture spelling
is normalized to storage's canonical UTC format without changing the instant.
The complete revision-one receipt retains its original commit time even after
later edits or repeated original lookup.

Windows `SharedLibraryAdoptionExchangeOwner` consumes a newly constructed
reviewed command, saves prepared/preparing evidence before Prepare, saves the
reservation and dispatched evidence before Execute, and retains a complete
matching receipt before reporting success. Each phase is sent once. Reloaded
prepared/preparing/reserved originals cannot execute; dispatched/reconciling
originals admit only an explicit non-executing lookup. A pending or failed
lookup preserves evidence and may repeat only its exact retained lookup bytes.

`SharedLibraryAdoptionHistory` composes those owners below an explicit dedicated
root, hashes the independently chosen profile and approval epoch, exclusively
owns the directory, checks every protected original, and enforces a caller-owned
1..256 operation budget without eviction. Missing first-use reads create
nothing. Missing, foreign, forked, regressed, partial or over-budget evidence
fails closed. Every unresolved original blocks new work. A restored committed
original also blocks new work until explicitly verified with HA during the
current owner/Resume lifetime; failed verification withdraws that confirmation.
Unknown outcomes never become rollback claims or resend permission.

`ForApplicationData` selects `HomeAssistant/Adoption` under the caller's chosen
VestaHome data root, separate from editable Library files, but does not activate
it at application startup. Load/select/close do not connect or send. The history
owns stores and drains actual operations before releasing locks; Resume remains
application-owned. The generic transport validates only bounded, correlated
framing and has no Core dependency. Windows and Python independently validate
complete logical proposals and original receipts.

The Windows connection service retains explicitly created history and live review
owners under that selected application-data root. Offline inventory construction
and loading never Resume, negotiate, resend or create a missing first-use store.
Live review requires explicit compatible negotiation on the retained connection;
selection changes and re-negotiation invalidate earlier choice reviews. The
Gateway retains the exact immutable compatibility negotiation at adoption
admission and checks that same object again inside the owned transport gate,
immediately before dispatch. A completed replacement negotiation invalidates
that admission even on the same Resume lease; stale support cannot send an
adoption frame. Refusal never implicitly negotiates again or replays work. Before
credential replacement, explicit retirement or shutdown, the service fences new
admission, cancels and drains actual review/history work, and only then releases
Resume/pairing and credential storage. Pairing operations that can replace Resume
also drain borrowed Library owners first. Caller cancellation cannot abandon that
drain. Originals remain protected on disk; reopening them never confirms or
replays them. Choosing this placement at startup does not load or activate it.

Synthetic stdio interoperability exercises the actual candidate dispatcher,
review builder, protected history, HA transaction, lost reply, restart and
explicit original lookup/verification, while proving one Execute and one copy.
This is backend evidence; it is not installed HA, device or Linux validation.
Production activation still requires explicit host configuration, user-facing
confirmation/recovery wiring and the existing release gates.
No live access or November-deferred Linux attempt is authorized by this work.

## Coherent adoption backup and offline restore

The HA participant has the canonical private filename `adoption-receipts.sqlite3`
and companion `adoption-receipts.registered`. The receipt database schema remains
version one; this change does not migrate the main Library or Windows checkpoints.
The unshipped prototype's `adoption.sqlite3`/`adoption.registered` names are refused
by coherent backup rather than silently omitted or renamed.

Content bundle version three extends the existing version-one/two bundle owner.
It explicitly records participation for Library, History, Templates, schedules,
attribution and adoption receipts; present registration/profile/native-removal/
schedule-hold files are included too. A bundle containing adoption uses version
three. Valid legacy bundles without adoption remain readable and do not create
an empty receipt store during validation, restore or activation. Missing or extra
files, malformed registration, foreign/future schemas, unsafe journals and
noncanonical/mismatched seals fail the entire operation.

The configured or previously used adoption owner is retained by the Library
service. Its coherent backup requires the canonical participant even if both
database and registration disappear. An offline operator can declare the same
independent expectation with `backup --require-adoption`; that flag neither
discovers configuration nor initializes receipts. Source presence alone cannot
prove whether a wholly missing optional store existed in the past.

Backup acquires simultaneous DELETE-mode read transactions for every present
database before copying any participant and keeps them through native copies,
semantic admission and the final seal. Adoption Prepare also changes receipts
without advancing Library generation, so the receipt read lock is mandatory.
Concurrent receipt commits cannot pass between participant copies. Presence,
source modification stamps and non-database files are rechecked; completion is
written last with canonical version/participation, sizes and SHA-256 digests.

Read-only adoption admission attaches receipts to the admitted catalog and checks
one coherent snapshot: collection binding, Library generation, at most 256
contiguous originals, unique valid nonces, 32-byte fingerprints, bounded result
blobs, exact result fields, UTC commit times, unique revision-one creation lists,
existing category/item/retired-marker references and a high-water generation
equal to the greatest committed adoption result. Pending originals remain pending;
later content edits do not substitute for historical receipts. Validation does
not initialize, reserve, repair, evict or execute anything.

Restore remains an explicit stopped-host, closed-client operation into a new
directory. It validates the complete sealed source before creating output,
reserves a pending marker before copying, verifies the target against the original
seal and rechecks the source. Separate exact-bundle activation revalidates all
participants before renaming the pending marker. Partial targets stay blocked;
the old installation and immutable source bundle are preserved. Existing restored
schedule holds remain mandatory. Receipt fingerprints, tokens, original result
bytes, commit times and pending state travel unchanged; restore/activation never
resends adoption or publication. Windows recovery metadata stays in its separate
protected connection history and requires a fresh Resume and original lookup/
verification against the restored HA data.

Attribution retention includes adoption in its exact archive fingerprint and
holds its read lock while applying a metadata-only retention plan. A newly
reserved pending original invalidates the old plan/archive even when the Library
generation did not change. No adoption receipt is pruned by attribution retention.

Synthetic acceptance includes legacy compatibility, pending/committed/empty
participant round trips, later edits, attribution/profile preservation, missing
and mixed sealed participants, corrupt metadata/results, semantic older-Library/
newer-receipt rejection, concurrent receipt writes, cancellation/drain and actual
child exits during receipt copying, completion and activation. Windows/Python
stdio cases preserve one execution/copy after an explicit HA bundle restore and
independent original recovery, including a lost execution reply.

These hashes establish file-set integrity and coherent copying, not encryption,
authorization, provenance or protection against an administrator rewriting data
and its seal. A matching whole-set rollback, or intentionally resealed older
receipt history without independent continuity evidence, cannot be proven fresh
by these ordinary files alone. Unknown original outcomes remain unconfirmed and
block automatic retry. No installed HA, live device, deployment or deferred Linux
acceptance is implied by these synthetic storage checks.
