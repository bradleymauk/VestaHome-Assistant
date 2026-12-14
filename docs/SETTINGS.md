# HA Settings sections and ownership

The exact `/vestahome#settings/vestahome` route opens Settings at VestaHome after
workspace hydration. The displayed desktop link omits the fragment. Navigation
does not pair, approve or initialize storage. VestaHome reads computer status
before gateway status and fences completion to the same live connection/view.
A failed computer read hides the old summary instead of claiming no pending
request. Role-bound computer reads share the connected host worker gate.

All page headings share the 6-pixel title/subtitle margin, reduced from 12 pixels.
Home Assistant uses the same fixed primary-text subtitle as VestaHome, then a
divider and the existing 25-pixel content inset. Action refresh only replaces the
scrolling form content, never the fixed subtitle. Parent
spec/home-assistant-publish-actions.md owns the script-only per-board card/popup.
Each physical or virtual target has a card with an indented script/content
row and right-aligned attach/replace action. The linked name and state align at
the same left edge. The searchable native popup browses scripts only;
attach, replace and explicit removal reuse the existing baseline/registry save.
Cancel, search and entity inspection never invoke services. State is distinct
from availability: scripts show Ready/Running, not Enabled/Disabled.
Older catalogs show State unavailable. The name opens native HA entity details;
the current Settings modal closes before handing off the entity-info event.

Scheduling now contains the role-bound Shared Quiet Hours weekly editor, explicit
shared time zone and reviewed enabled/period values. Only Admin/controller edits
are admitted; every approved role may read. The page uses the normal settings
header, independently scrolling body and footer feedback/actions. An uncertain
save blocks new writes and offers original-result lookup without retransmission.
Opening/refreshing never creates settings or changes local board preferences.
Connected Schedule shows conflict/approved badges, including generic private
placeholders, and a separate captured-board popup for blocked-time approval.
Cancel and changed policy/connection send nothing. The old approval checkbox is
hidden; server role checks and durable exact-definition approval remain authoritative.

Vestaboards uses normal board setup and editing. The separate Shared board
settings expander and enable/refresh actions are retired. Confirmed native results
feed the existing guarded shared metadata owner without copying credentials or
replaying native saves. Location is a shared display label; native HA Area,
monitoring and subscriptions remain local. Quiet Hours and other profiles survive
the update. Unknown results use original lookup and block further changes until
settled; closing or replacing the connection withdraws stale review authority.
Additional-board registration after initialization and installed acceptance remain
outside this existing-profile editing slice.

HA-003 / SPEC-006 uses WPF navigation, heading placement, body indentation and
reviewed wording. Role-based VestaHome settings show the grouped Users overview
and on-demand computer details. Shared Library is inherent: there is no Library
setup wizard, membership toggle or per-computer Publishing/Scheduling switch.
Auto-approve new computers defaults off and requires a normal administrator browser.
Revoked or restored computers require fresh approval even when auto-approval is on.

The Users overview offers Automatically approve new computers. Toggling it opens
a separate enable/disable confirmation and leaves the displayed choice unchanged
until the server confirms it. New pairings receive User in a separate ownership
group; existing roles, linked groups and Quiet Hours approvals are unchanged.
The granting administrator and normal browser token must remain valid. A lost
reply blocks other management changes and offers check original result on the
same connection; missing results never cause a resend. The private grant identity
is never displayed or returned in computer status. Restore review leaves consent
off. The role-based operations follow the parent's
spec/connected-identity-integration-v2.md; legacy execution-policy controls below
remain separate and are not a fallback for role mode.

Application displays the fixed, uneditable VestaHome Assistant identity and badge;
HA never prompts for a personal name. Known authors use a filled initial and
unknown authors a tinted V without a tooltip. Legacy attribution stays retained.

## Computer management and recovery (BACK-054 / BACK-055)

Field captions use the shared `setting-name` (SettingName) presentation style
and primary white text, including board setup, checkboxes and Color/Bit captions.
Help and secondary status text remain muted. Physical setup expands within the
viewport to 900px × 720px rather than compressing its fields; smaller windows
retain overflow access. Inputs/selects align with the Degree option's right edge,
and the plug-zap button has clearance above it.
Address caption rows reserve the full 36px button height and center the 20px SVG,
so neither the button nor the glyph is clipped in Create or Edit. The loopback
review server's optional `--physical-board` adds fictional physical metadata to
the normal product editor. Review Synthetic Vestaboard for URL/plug/Board ID;
Synthetic Playground deliberately has no physical address or credentials.

Physical-board setup now requires the manufacturer Board ID copied from the
Vestaboard app (Settings → Current Vestaboard → ID below the name). Board ID and
Name are independently unique without case. Board ID remains immutable; the
native entry/entity IDs remain stable when editing Name or Local API address.
Create places Board ID before address in equal columns; Edit places Name beside
address, with the read-only Board ID at the lower left. Monitoring/subscription
share one row. Wi-Fi requires an IP address; `.local` is Ethernet-only per
owner-supplied Vestaboard support guidance (2026-10-28).

The plug action checks reachability. Saving a changed address performs a fresh
authenticated read with the current key and preserves old settings on failure.
That read does not prove the manually copied Board ID matches the hardware.
Fresh `.vestahome` Version 1 files require Board ID immediately after Name and
retain Bit; earlier development formats/stores have no migration requirement.
Version-two shared profiles require `board_id`; journals/recovery preserve it
with the internal identity. See the owning main-repository spec/board-identity.md
and spec/board-configuration-file.md. Installed stores are not reset by this work.

Normal integration setup uses the trusted configured HTTPS HA origin and manages
fresh gateway/checkpoint storage. Existing complete state is preserved; partial,
foreign or uncertain state is never reset. Recovery keeps original setup lookup,
explicit completion, installation inspection and checkpoint review. The separately
configured external-checkpoint mode remains supported. Opening Settings itself
never creates authority or resumes a computer.

The [standard HA backup hooks](https://contributors.home-assistant.io/core/integrations/backup/)
(reviewed 2026-10-27) arm a marker in the snapshot, drain gateway work and
pause/drain Library work; only the live copy is disarmed afterward. Restored or
interrupted snapshots block computer access pending explicit review. Review turns
auto-approval off and requires fresh approval for each computer; uncertain work
is never replayed. Filesystem/VM snapshots outside the hooks have no claimed restore
detection. The imported spec/home-assistant-computers.md owns the exact command,
permission and restore contract.

For an explicitly staged request, the panel shows action, client, protected
origin, coordinator/history and exact requested scopes/board IDs as text, never
HTML or navigable client-controlled links. Consent starts unchecked. Review
requires that explicit consent, captures a server-owned browser-bound decision,
and checks the returned installation/permissions against the displayed snapshot.
Approve is a separate action and requires that same browser's confirmation.
Another browser cannot borrow it. Reject affects only an uncommitted request.
There is no approval retry; an unknown outcome hides actions until manual status
refresh, and server uncertain/committing states offer no replay/reject action.
The panel does not claim that an uncertain ledger is repaired or rolled back.

The existing fixed Settings footer rehosts the original management controls;
Refresh stays far left and consent remains in the body. Navigation/close or HA
connection replacement suppresses late adoption and clears local consent. Server
reviews expire after their bounded staging lifetime; closing the panel does not
undo a committed decision. Normal browser identity, reviewer revocation and the
guarded commit protocol belong to ARCHITECTURE.md. No notification is emitted.

The checkpoint section offers explicit Inspect checkpoint, which retires current
admission/grants before reading existing metadata. Opening the page or Refresh
does not inspect, initialize or activate it. Hashes/identity/generations are shown
as text with the shared wrapping details style. Consent starts unchecked. Review
recovery or Review activation captures one browser-owned decision; Confirm is a
separate action. A prepared successor offers only recovery, not activation. An
unseeded record offers neither operation; no Seed, Migrate, Reset history or
Trust restored data action exists. Recovery never replays approvals or trusts an
ambiguous old hash. Inspect again is required before a subsequent activation.
Activation validates the checkpoint but never resumes client grants.

Controls reuse the fixed footer/44-pixel action family, with Refresh far left.
Only the current maintenance phase's actions are shown; inspection is hidden
during a live pairing review. At most two maintenance actions accompany Refresh.
Disabled actions explain their prerequisites. Busy admission is shared with the
pairing panel; closing/navigating/replacing the connection clears consent and
suppresses late UI adoption. Unknown outcomes clear the local confirmation and
require explicit inspection/review. Server confirmations are one-use and cannot
transfer to another browser. No background polling or HA notification is added.

Boards is a complete HA-owned editor, not a link out to native management.
Name, native HA Area, Black/White appearance, physical automatic reads and the
startup star share one explicit Save/Cancel and durable recovery journal. Add,
physical connection settings/Test/Delete have their own explicit native actions.
No HA notification channel or subscription-alert preference is created; cards
update silently. See [Boards ownership and recovery](BOARD_SETTINGS.md) for the
separate native owners, credential boundary and installed acceptance limits.

Right-hand pages except About use the same 44-pixel heading row and 12-pixel gap
below it, including Categories with its Add action. About starts directly with
its rendered board, without a duplicate heading or reserved heading space; its
navigation tab retains the accessible panel name. Headings have no browser-default
margins. Diagnostics content uses WPF's 50-pixel horizontal content inset; About
uses its 24-pixel inset. These values are owned centrally by Settings CSS and do
not alter the fixed outer dialog or reserved feedback/action footer. Changing
tabs resets the shared body scroller so another page never inherits its offset.
The redundant Settings-description paragraph is omitted. The footer reserves
one 44-pixel WPF action row, not the earlier oversized 132-pixel space; long
feedback and additional action controls scroll within that reserved geometry.

All dialog command footers now inherit one fixed 44-pixel action row, an
eight-pixel command gap, and fixed-height buttons without wrapping into another
row. Library retains its two-column feedback/actions placement with a 16-pixel
feedback gap and scrolls long feedback inside that height. Settings rehosts the
same section footer nodes in its fixed action area; it does not clone handlers
or create another Save owner. Manage keeps its feedback/actions outside the
rounded collection and does not add a second footer margin. Compact per-row
icons and intentional carousel dimensions are separate from command footers.
Overflow remains available at constrained widths rather than silently clipping
or increasing the action-row height. This source/test contract does not replace
owner visual confirmation or installed browser/theme checks.

About additionally uses WPF's decorative three-row/fifteen-column ABOUT header,
rendered by the existing board renderer at a centered width up to 320 pixels.
Its centered description and divider precede the details and links. This is a
decorative thumbnail, not a 132-bit device message or a physical-board read.

Refresh action labels and their matching icon tooltips/accessible names use
lowercase `refresh` throughout the HA frontend. Sentence capitalization in
feedback and instructions is unchanged.

## Categories

`application-category-settings.js` owns the Boards/Rotations section switch.
Exactly one is open; clicking its header opens the other. Section headers use
Accent text, 15px indentation, 5px separation and a horizontal divider. Cards
start another 15px inward, with their own right-aligned Primary Add action.
Both sections reuse `category-settings-panel.js` rows and inline edit controls;
counts share the right-aligned Secondary column. Switching sections or clicking
outside an idle edited row cancels its draft. Double-click and pencil open the
same inline editor, with Secondary Cancel and Primary Save. IME composition and
repeated Enter do not submit. Successful saves use transient button feedback;
routine reads/reorders and confirmed original outcomes add no success message.
Each section retains its own original footer controls after rehosting; Refresh
is first at the lower left, never moved into the section's header.

`category-settings-panel.js` presents the existing Library client, naming rules,
metadata pages, mutation receipts and permanent store. It does not create another
client, browser category cache, database, schema or backend command. All catalog
categories are included, not just the Saved projection. The panel automatically
reads 32-summary metadata batches into one continuous scrollable list, with no
First/More controls; no board payloads load. Only one coherent generation is
adopted after all batches finish, so loading cannot shift focused rows or drag
targets. Loading is announced and marked busy. Failed, stale or interrupted
Board reads preserve the previous list; explicit refresh retries without mutations.
The reorder request budget does not limit the displayed category count.
Settings and Library share catalog rules and the authorized mutation and
original-outcome paths. Each view owns its selection and read lifetime. Opening,
refreshing, or closing Settings leaves the Library's selection and editor draft
in place. Passive category reads do not take the Library's write lock.

Add uses a titled, label-free popup matching the WPF heading and action text.
Rename replaces the name in its existing row; Save/Enter explicitly commits and
Cancel/Escape discards only that unsaved edit. Category actions save individually,
as they do in Library; closing Settings does not undo already committed actions.
Normal row actions use equally sized compact icon buttons: a neutral pencil for
Edit and the shared red trash control for Delete. Tooltips and accessible names
include the action and category; editing retains explicit Save/Cancel wording.
Removal rereads the current revision and active count. Empty categories delete
without confirmation. Populated Boards use `category-delete-review.js` with an
Accent title, separate Primary help and stacked buttons inset 35px on each side:
Keep boards in Saved, Delete all boards, Cancel. Keep moves active boards to
Saved; Delete archives them. Existing deleted boards are unchanged.

For Boards, Up/Down and drag/drop use the existing complete coherent order reader and its
5,000-identity request budget, never a visible-page-only permutation. This is
not a Library capacity cap. Saved is protected from rename/removal/movement and
must remain last. Changes are visible to subsequent Library/Save-board reads.

`rotation-category-settings.js` adapts the same row owner to the existing v2
rotation commands. Settings shares Library's verified Rotation metadata and
category grouping, with its own closing proof of authority and generation.
Neither definitions nor board pixels are requested. The default
root is protected and omitted from manageable rows. Names show relative category
paths, while renaming preserves the exact parent and revision. Add creates a
top-level category. Removal uses fresh direct-item counts, the same modal and a
generation-bound write; rotations/subcategories move to the parent. Unknown
results retain the writer's original receipt and never adopt success or replay.
Rotation reads clear old rows before authority validation.

`rotation-category-order.js` owns the local rotation display permutation shared
by Settings, the Library rail and the draft's category picker. It stores only a
version and category identities under a collection-scoped browser-profile key;
no names, parentage, captures, credentials or publication receipts are stored.
All Rotations and the protected default category remain fixed. The shared
`category-order-gesture.js` insertion rule serves both Settings lists and the
Library rail; Alt+Up/Down also moves the focused custom category. Sorting never
selects a folder, loads a draft, reparents content or issues a mutation/publication.

Each reorder rereads a coherent metadata snapshot and checks collection,
authority revision, content generation and the current local-order revision.
The Library also verifies the exact source revision/parent and captured editor
epoch. Retired, foreign, collapsed or stale drags cannot change the preference.
Hover reads only drag types, with the scoped payload checked on drop. Escape,
section collapse, metadata retirement and drag end clear markers/previews.
Settings updates the loaded Library navigation and picker immediately, retaining
selection and draft values; reload restores the same identity order. Renames keep
positions, deleted identities are ignored and new categories append in the
default path order. Storage denial keeps the order for this session with explicit
attention text; routine successful sorting stays quiet. The preference admits
at most 20,000 unique UUIDs and bounded input text; this is not a Library display
or storage-capacity limit. Preference restoration never requests record payloads.

The panel shares Library admission and its one unresolved operation. Stale
generations/revisions fail without overwriting concurrent edits. Unknown outcomes
block fresh mutations. Check original outcome is read-only; Retry original action
is explicit and retains the original descriptor/token. There is no automatic
replay. A non-category pending operation must be resolved in Library. Closing,
changing sections or replacing the connection fences late UI adoption without
abandoning the shared client's retained operation. Nothing publishes a board.
Late callbacks also check the Library operation owner, so they cannot release
or adopt content into a newer Library operation after reset/reopen.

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
AppText.Diagnostics.cs and AppLinks.cs blobs at the exact committed revision
recorded in `contracts/locks/contracts.lock.json`, alongside their SHA-256 hashes. The reviewed
2026-11-26 promotion uses VestaHome 956904e156513fbb87f32863045411876be8cc81;
later documentation-only commits need not repin identical source bytes.
Only reviewed plain labels and literal official HTTPS/support links are
generated; C# is never executed. Windows log/autosave/update/channel behavior and
AI links are not imported as HA functionality. The generated settings-resources.js
also checks exact HA manifest URLs and version shape; generated drift fails the
offline gate. Changing those URLs requires deliberate review, not runtime input.

Application and Board settings retain their separate explicit Save/Cancel owners;
see FRONTEND.md and BOARD_SETTINGS.md. Cross-app delivery remains gated sync work.
Offline tests and disposable review do not replace installed HA/auth/browser,
computed layout, keyboard/focus, assistive technology, Green or physical acceptance.
