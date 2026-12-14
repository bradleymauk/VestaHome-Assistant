# HA-owned board settings

HA-003 / SPEC-006 provides a combined board editor with explicit Save/Cancel,
native names/Areas/automatic reads, Black/White appearance and one startup
default. HA owns these settings when a paired client reads or changes them.
The parent SETTINGS_SYNC_INVENTORY.md defines shared and local scope.
Repository Issues track remaining work and installed acceptance.

## Persistence and identity

Physical names cannot claim `Playground`, ignoring case and surrounding
whitespace, during initial setup or combined Settings Save. The permanent
Playground boards retain their built-in names and can still change appearance
and room.
Existing data is not automatically renamed.

`domain/board_settings.py` owns immutable preference generations and exact-set
validation. Config-entry references are HA-local identities, not discovered
hardware serials or portable target IDs. The catalog projects those portable
IDs and approved presentation into WPF. HA retains the native registry
assignments. Board Settings schema 4 (optimized) keeps explicit appearance and
visibility in one target relation for both products and delivery types. The
virtual Note keeps its reserved portable identity. Its row binds Current and
Schedule revisions. Native settings intents and virtual Note favorite and
visibility outcomes use one digest-verified originals table. Exact original
lookup checks its actor, collection, operation, and reviewed revision.
The store retains up to 4,096 target settings originals and refuses a new
receipt atomically when capacity is exhausted.

## Paired virtual boards

The paired target catalog presents Playground Assistant and Playground Assistant
Note as virtual boards. Settings and the Windows picker use that catalog for
identity, room, appearance, and visibility. Both products read their frames
separately. [Shared target activation and Current](ARCHITECTURE.md#shared-target-activation-and-current)
describes how HA serves those reads.

Paired administrators use the same visibility review, commit and original
lookup for both products. Hide pauses affected schedules and invalidates board
selection. Show leaves those schedules paused until an explicit Resume. The
virtual Flagship uses a native Board Settings save intent. The virtual Note
settles visibility, schedule pauses, and the original in one transaction.
Both adapters serialize through the Board
Management owner, which also owns browser workspace reads and virtual Note
preference edits. The HA Playground config entry provisions both service
devices with stable, separate device identifiers and the same registry path.

## Combined editor Save and recovery

Shared metadata edits and registrations verify the complete reviewed successor
snapshot, including untouched profiles, the preferred board, and Quiet Hours.
An original lookup checks that same proposal under the current authority for
the original client. A fresh read supplies the editor after recovery, since
the original snapshot can be older than current settings.

Board metadata and Quiet Hours use the same browser request admission and
server commit fence. The carrier checks the current actor on both sides of
the request. Original Quiet Hours review also checks the current policy before
settling the receipt or refreshing the editor.

The edit dialog's primary action is pinned as `save board` in WPF and HA. Native
physical setup presents API selection (Local enabled, Cloud unavailable), board
details and authentication as separate stages with `back` and `next`.
Details include explicit address/hostname discovery, name, Black/White previews,
native Area and automatic reads. Normal navigation is local; Discover submits
only the nonsecret draft to the native flow. Existing-key authentication requires
both the emailed token and existing key, verifies communication without enabling
the API again, and never retains the token. Token-only authentication performs one
explicit enablement POST, presents only its newly issued key for optional copy
or plaintext-file backup, and requires backup acknowledgement before verification
and Save. No stored key is returned. Failed verification retains the new key in
the transient flow and never repeats enablement. An uncertain enablement aborts
the flow and blocks further UI writes until explicit Refresh. Cancellation cannot
undo remote enablement; authentication help discloses that consequence.
Reconfiguration retains its blank-key/retain-stored-key behavior.

Authentication field/choice tooltips, lowercase `back`/`next`/`get local api key`/
`validate and save`, key
backup reminder and known validation failure copy match the reviewed WPF source
hashes in the offline label fixture. The reminder appears beneath the key when
both required fields are valid and disappears when credentials are cleared or the
user navigates back. It is independent of copy/export feedback. Known reachability
and authentication failures use WPF's validation failure copy; uncertain writes
retain their distinct recovery guidance. Platform-specific storage/enablement
help remains tooltip-only and never claims Windows protection for HA storage.
The physical setup form uses one 620px viewport-bounded height across its authentication
modes. Content scrolls inside that shell; showing the existing key or backup
reminder does not resize the window or move the footer.
API selection centers two bordered cards vertically within that shell. Both
labels share the same title track; Cloud API's unavailable note occupies a
separate second line with the corresponding Local API track reserved.

HA saves the verified connection, title and initial preference seeds in one native
config entry. After its first successful runtime read, idempotent initialization
projects Area and polling into HA's native owners before entities attach, then
removes only those initialization markers. A deleted Area prevents projection.
The immutable setup appearance is a fallback until an explicit journaled edit
overrides it; opening Settings never writes that fallback into the journal.
Subsequent edits continue to use the combined recoverable Save below. Paired
application writes appearance to the same SQLite owner and leaves the original
config-entry seed intact. Native Areas remain registry assignments. The shared
proposal retains its portable room label and original proof. There is
no notification subscription field or HA notification channel.

The owner selected one combined Save with a durable recovery journal on
2026-10-22, rather than separate saves for native names/polling, native Areas and
appearance/default metadata. The full editor uses the registered admin-only
`vestahome/board_management` command. Its version-2 snapshot includes bounded
native metadata, available native Areas, a current-state review token and any
pending recovery. The existing appearance/default-only command remains compatible
but shares the same admission gate and recovery journal; it cannot bypass a
pending combined Save.

`domain/board_save.py` defines strict bounded before/after images, containing
only config-entry references, names, virtual flags, device/Area references,
polling booleans and the existing appearance document. Unknown fields,
credentials, endpoint addresses, config-entry data/options and board content
are not admitted. Identity/device replacement and unrelated intermediate edits
are conflicts, not permission to overwrite another owner's changes.

`board_settings_store.py` owns the private `vestahome/board-settings/settings.sqlite3`
database. Board Settings schema 2 (optimized) stores typed preferences, native board
rows, the virtual Note target and its exact originals, and the bounded,
digest-checked native save intent. A coherent content backup includes this store.
HA registry and config entry data remain in native HA backups. Fresh Note
setup initializes its settings and binds Current and the Schedule partition
atomically. Settings browsing performs no writes. Durable prepare precedes
each native effect. A missing bound store, invalid store, or incompatible
format fails closed. Fresh setup uses the current formats directly.

`board_save_transaction.py` retains one operation across caller cancellation,
closes admission before shutdown drain, and supplies no waiting queue. Partial
native writes, uncertain metadata replacement and lost confirmation retain the
intent. Inspect is read-only. Only explicitly confirmed recovery can finish an
intent; startup never replays it. Every phase checks current authority and the
recorded old/new field fence. A new Save cannot bypass an incomplete receipt or
an unrelated native edit. The injected native adapter must perform the same
fence immediately before each synchronous native mutation and must never publish.

Native HA registry/config-entry updates schedule their own persistence; their
in-memory readback is not a filesystem durability fence. Consequently the
coordinator retains a **completed receipt** too. A restart can detect and
explicitly recover native values whose delayed writes were lost. A subsequent
Save replaces that receipt only after checking all owners still match its
completed generation. This is recoverable coordination across independent
owners, not a claim that HA's stores form one physical ACID transaction. The
native adapter applies names/polling through config entries and Areas through
the device registry. It fences native entry identity/modification generation and
rechecks permissions and old/new metadata before each effect. Polling changes
reload loaded entries, as HA's native option does.

Recovery is an explicit Cancel-first review: **Finish recorded Save** is enabled
only while all owners admit the recorded endpoints and Areas exist. **Keep current
settings** acknowledges the recorded intent without changing native settings or
rolling partial changes back. Both require the exact displayed current-state/
receipt token. Concurrent changes require another refresh/review. A completed
receipt mismatch after an external native edit/add/remove also requires this
acknowledgement; nothing silently overwrites those changes. Malformed journals
stay unavailable, not an invitation to clear or repair files. Add/remove and
connection setup retain their own explicit confirmations rather than being
silently included in settings Save.

Reviewed HA 2026.10.1 native ownership sources on 2026-10-22:
[config entries](https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/config_entries.py),
[device registry](https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/device_registry.py),
and [native configuration commands](https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/config/config_entries.py).
These sources establish adapter design inputs, not installed-runtime acceptance.

Settings writes compare the exact expected state inside the SQLite writer
transaction and update only changed Board rows. A Hide attaches the prepared
settings database to the Schedule writer. The hidden state, cleared startup
favorite and affected Schedule pauses then commit together. HA-owned native
metadata and its delayed persistence remain outside this transaction. An
interrupted native Save still requires explicit recovery of the retained intent.
The connected admission read uses the target and state index to load only
active affected occurrences. At commit it rechecks their revisions and the
administrator lease. Retrying a confirmed pause leaves the Schedule generation
and its stored row manifest alone.

The database admits at most 1,024 retained appearance records. Settings requests
retain the existing 256-KiB input bound and 256-configured-board
admission bound. These are explicit defensive bounds, not a Library capacity cap;
records are never silently truncated, purged or evicted.

The HA 2026.10.1 [storage helper source](https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/storage.py)
was reviewed on 2026-10-21. Its corruption/reset and write-error behavior does not
supply this feature's fail-closed confirmed-save contract. The original strict
document owner uses standard-library file operations, not copied HA helper code
or overridden private helper methods. All filesystem work runs on the executor.

## Admission and lifecycle

`BoardSettingsHost` owns one loop and one retained request with no waiting queue.
Cancelled callers do not cancel an admitted write or release the busy gate. A
failed/unconfirmed write blocks another Save until an explicit read validates
the actual stored state. A replacement may have committed despite an error;
neither the frontend nor backend automatically resends the draft. Shutdown closes
admission before waiting under one shared 60-second deadline; the retained owner
survives timeout/caller cancellation. No file or configuration is reset on unload.

The administrator-only `vestahome/board_management` command serves the editor,
workspace refresh, and startup star. Mutations carry bounded strict JSON so
duplicate fields are rejected after HA framing. The retained host checks the
lease, current administrator, owner, and shutdown state before write and reply.
Startup reads and edits use the same retained Board Management owner. The
fresh SQLite database uses schema 1. The version-2 settings image remains the
request and recovery representation. Explicit Save writes the actor and operation
into the retained intent when the request carries them. Unsupported on-disk
formats are preserved for an operator rather than imported automatically.
The startup star submits `set_startup` with the reviewed baseline, settings
revision, and selected target. The shared journal records only the changed
startup preference and preserves native rows, visibility, and stored appearances.
Checking an uncertain star operation reads the current settings and leaves a
pending journal available for explicit Board Settings recovery.

## Presentation

The card list presents Playground and physical boards with
the same identity/appearance-preview/divider layout. Edit opens the existing
name, native Area and appearance draft inline, plus physical automatic reads;
cancelling it restores that board's admitted values.
Physical and Virtual tabs filter this list for both products. Switching tabs
preserves pending Settings edits.
Any visible, available Board can be the startup default, including Playground
Assistant Note. The Settings star changes the draft. Explicit Save commits
the complete generation through the combined journal. Hiding the virtual Note
retires that startup selection together with the visibility change. Showing it
again or restarting HA leaves the default cleared until an administrator
chooses it again. Startup uses the shared preference and verifies a selected
virtual Note is still visible before opening it.

A confirmed Settings read or Save updates both products in the same picker.
If the active Board is retired, selection considers the available Note and
Flagship targets. Choosing the virtual Note requires a fresh visible read.
The decorative blank thumbnail does not represent an observed board read.

The owner selected **native Home Assistant Areas** for Location on 2026-10-22,
not a VestaHome-only room-label store. Playground registers a native virtual
device during entry setup so its Area can be assigned. An older/unloaded board
without a device shows Area editing as unavailable rather than inventing one.

Add and physical Connection settings run the existing native HA configuration
flow in a separate dialog. Admission, validation, verification, credential
persistence and reconfigure remain owned by HA and the existing config flow.
Only an explicitly entered key is submitted; stored keys are never echoed or
copied into the page/journal. Reconfigure accepts a blank key to retain the
existing key. Dirty metadata must be saved or cancelled first. Closing clears
the key field and aborts the active owned flow; late results cannot reopen a
dismissed dialog. Unknown outcomes never auto-retry.

Physical Delete has a Cancel-first confirmation and uses native admin config-entry
removal. It removes the integration entry/entities, not hardware or Library/History
content; appearance/default references remain explicit. Playground Delete is not
offered. Connection Test invokes the existing debounced read, never publish or
discovery, and does not take over the observed Current stream.

The owner selected **no HA notifications** on 2026-10-22. There is no notification
subscription checkbox or alert channel. Cards silently consume observed-board
streams. After a native reload closes a stream, each card can reattach its cached
subscription with at most five backoff attempts (1/2/4/8/15 seconds), then offers
manual Reconnect. Disconnect/replacement invalidates pending attempts.
Reattachment never repeats a send or issues a device refresh. Physical automatic
reads remain listener-driven at 30 minutes; explicit refresh/readback still work
when polling is disabled. Playground has no polling.

Boards precedes Application in the applicable Settings navigation. All configured
boards, including unloaded ones, have their own appearance field. Unassigned
fields use the previous browser finish as an explicitly saved first-use draft;
opening/cancelling never persists that fallback. A removed board's appearance and
startup-default reference are retained, not silently reassigned. An unavailable
default is displayed explicitly and may be retained or cleared.

Save recoverably commits the complete visible metadata draft. The active
target, draft, selection/history, animations settings and physical board remain
unchanged. Committed appearance is applied to the workspace's Current, Playground
and dependent Library/History previews. Other open views refresh settings metadata
on Reconnect/reload; no metadata push or cross-app sync is claimed. Application preference
saves cannot overwrite a committed board appearance.

Startup default applies when no explicit card/URL or current target exists.
If the requested board is unavailable, the workspace reports that state. Setting
the default does not publish.
Unknown saves retain their draft, suppress success and block Save until explicit
Refresh; Refresh replaces the draft with authoritative settings. Closing Settings
or changing connection invalidates late replies. Saving remains visibly local to
HA, never falsely reporting WPF synchronization.

Physical Add accepts the mobile app's bare Local API hostname (or IPv4 address)
and offers lower-left `import configuration` on the initial selector. The filtered
`.vestahome` file uses the parent spec/board-configuration-file.md Format/Version
contract. Strict bounded parsing and duplicate name/normalized-endpoint checks
precede reachability; success opens prefilled existing-key authentication, with
an explicit final authenticated read/Save. Files/credentials remain transient.
Import maps Location to an existing Area by name; unmatched imported locations
are shown without inventing an HA Area. Note/Cloud and old unversioned files are
explicitly unsupported, rather than inferred from their keys or addresses.

Deleting an entry invokes the native removal callback and deletes every schedule
state for that target via the retained worker. Missed/uncertain entries are not
retained. Late completion cannot recreate a deleted job; other targets and content
History are unchanged. HA removes the entry before its callback, so registry and
schedule cleanup are not an atomic transaction; failed storage is never reset.

Physical Add accepts the mobile app's bare Local API hostname (or IPv4 address)
and adds HTTP port 7000 when no port was entered. Explicit HTTP URLs preserve
their port semantics. Before authentication, Next submits a credential-free
`check_address` to the native flow: bounded IPv4 DNS plus one TCP connect from
the HA server, no API request or identity claim. Details stay open on failure.
Submitted detail controls lock until the reply; closed/replaced flows cannot
advance. Every return to Details requires a fresh check. Ordinary read verification
still gates registration. The parent `spec/local-api-address-input.md` owns the
cross-platform input and admission rules; no imported contract pin changes.

The loopback review uses these same domain/store/host/codec/UI owners over its
owned temporary directory and synthetic board metadata. It has no HA imports,
production paths or key discovery. Foundation/frontend tests cover admission/file
faults, cancellation, partial writes, reviewed recovery, native actions and silent
reattachment. The synthetic transport cannot verify a physical connection or
claim physical setup success. Actual Linux HA/auth and installed browser cases
remain separate acceptance, not substituted by this review.

## Native action attribution (BACK-078)

Native creation/reconfiguration stores an original actor/action/operation receipt
in server-owned entry options, from the authenticated administrator HTTP context.
Submitted flow context or form data cannot nominate a user. Legacy and contextless
operations remain unknown. Setup/reload idempotently projects a saved receipt;
reconfigure projects the preceding receipt before replacing it and repeats
entry/flow/endpoint admission after that await. No new board I/O is introduced.

Full-editor/legacy-settings saves capture the admitted WebSocket user in their
retained task. The board-save journal records that actor and a random operation
ID before native effects. Internal operations without attribution store empty
actor and operation fields.
Changed native/appearance/preferred settings project together into private SQLite
before the journal completes. Projection failure leaves explicit recovery with
the original actor. Recovery by another administrator never transfers authorship.
Native HA writes remain debounced; readback is not a native durability fence.

After a confirmed native Save, frontend shared-profile synchronization first
recovers any pending original and reads the current policy/settings proof. If
that proof says shared settings are uninitialized, no shared profile exists to
update: the native Save remains confirmed and no activation, registration,
shared-settings initialization or profile write is sent. Shared initialization
remains an explicit action. Once initialized, physical Note and Flagship setup
and edits use the same reviewed registration, profile update, and original
lookup. Automatic registration targets only the hardware and product from the
confirmed native operation. Unavailable or invalid proofs still fail.

Removal captures its requesting admin, retains native-removals.json before actor
projection and always attempts all-state schedule cleanup, even if metadata fails.
Startup retries retained removal metadata and cleanup without recreating an entry
or publishing. Receipts are bounded at 1024 and never silently evicted. A crash
before this hook's first durable receipt, or failure of that first write, can
leave a native deletion unattributed: HA already removed its entry before the
hook and does not roll that deletion back on callback error. This boundary is
explicit; it is not a filesystem transaction across HA and our stores.

Version-two content bundles retain actor data, names and native removal receipts;
whole-HA backup remains necessary for registry state and this editor's journal.
See [CONTENT_BACKUP.md](CONTENT_BACKUP.md) and the parent spec/user-attribution.md.
HA 2026.10.1 request/lifecycle APIs were checked 2026-10-26:

- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/http.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/config_entries.py
