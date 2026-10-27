# Library behavior: first shared naming subset

## Protected original and edit actions

Color field is a permanent protected bundled board: omit edit/delete buttons and
context menus, reject direct deletion, and move it to Saved when its category is
deleted. Other bundled originals retain immutable names. Carousel Edit applies
only to saved boards and replacements and opens their name editor. Cancel before
save discards a Saved draft. Settings category editing likewise shows cancel
before a right-aligned save in fixed action slots so the count does not shift.
The individual `delete` and `overwrite` actions use lowercase in both products.
Bundled preview badges retain their normal size independently of preview scaling.

## Saved and Deleted empty presentation

The exact shared English empty messages are `no saved boards` and
`no deleted boards`, lowercase with no terminal punctuation. Both products pin
these literals with regression tests. Display the applicable message centered
horizontally and vertically inside the collection surface, in secondary text,
not beneath it. Show it only for a successfully loaded empty view; loading and
failure feedback must not imply the store is empty. This is presentation only,
not a storage, paging, recovery or synchronization change.

## Bulk deletion presentation

Board-only bulk-deletion actions use `Delete selected boards`, with
`Delete selected boards?` as their confirmation heading. Their explanatory
copy identifies the affected collection and retains irreversibility/recovery
semantics. Mixed template/board actions keep generic item wording so they do
not misrepresent templates as boards. Technical identifiers are unchanged.

## Library row metadata and category editing

Saved timestamps are indented ten presentation units from the name's left edge
(WPF DIPs / HA CSS pixels). Deleted's secondary line uses the actual deletion
date with the same indentation. Its category occupies the same separate column
as Saved. Legacy records without a known deletion time remain undated and sort
after dated records; never substitute a capture time. Saved sorts newest save
first; Deleted sorts most recently deleted first, independently of carousel
order. Equal dates use stable identity order. Archived user boards retain their category name
at deletion even if that category is subsequently renamed or removed. Metadata
list reads must not load board payloads just to render this line.

An explicit local catalog-format upgrade preserves Library identities, contents,
links, receipt state, ordering and Current, including undated legacy deletions.
It requires a verified pre-upgrade backup and never executes pending operations.
Rollback of that format change must refuse any later content, metadata or receipt
change rather than overwrite newer work. Startup never silently upgrades or resets.

Save Board and the inline Saved row share a category dropdown ending with an
orange divider and a centered `add` action styled like Add Board, with no idle
button outline. The action
is not a selectable category and restores the prior selection before opening
category creation. Save Board inputs are indented beneath their labels.
That action opens the existing category-creation modal, whose primary action is
`add`; other Add category launchers retain their contextual wording. Opening or
cancelling category creation retains the unsaved row name/category. A successful
category creation persists the category and selects it only in the draft; the
board does not move or rename until explicit row Save. Stale/conflicting row
changes must not be silently rebased or overwritten. Nothing is published.

`restore all bundled` belongs at the far left of the Library window footer;
selection-specific commands remain at the right. Library action-row trash
buttons use the shared icon width, independent of which tab owns them.

The Library's Graphics navigation and related visible references are now Boards,
preserving existing capitalization; technical preset/command identifiers stay
unchanged. Deleted bundled previews carry the same lower-left app badge as their
carousel thumbnails. Their row header also shows an app icon and `bundled` at the
right, whether collapsed or expanded. The far-left `restore all bundled` button
includes that app icon before its label. Manage window titles are `VestaHome
Schedule` and `VestaHome Assistant Schedule`. Library refresh uses the same
secondary action treatment and footer position (first action at right) as
Schedule and History; it is not a navigation tab. HA Saved selection and keyboard
focus enclose the whole row, while nested editors/actions retain their own input.
Add category uses a dotted drag affordance and dotted outline/filled drop target.

## Use in Playground shortcuts

In WPF and HA, left double-clicking an admitted Library carousel board or its
board preview invokes the existing `use in playground` action with the same
eligibility, current-target validation and draft-replacement safeguards. A Saved
board's visible inline preview supports the same shortcut. Deleted boards are
not eligible. Saved name/metadata double-click continues to open inline editing;
nested action buttons and editors keep their own input behavior. Single-click
selection and carousel dragging remain unchanged. HA may wait for the exact
first-click selection read to finish, but must discard the shortcut if its row,
session, view or generation becomes obsolete. Activation never publishes,
schedules, saves, restores or deletes Library content.

## Naming scope

HA-003 adopts this bounded naming subset for the user-saved Library design.
It is not the content-sync protocol, a SQL schema, a bundled-catalog manifest or
evidence of implemented Windows/HA synchronization. Existing Windows behavior is
the compatibility baseline; neither runtime may silently substitute locale rules.

## Naming version 1

`library-naming-v1.json` freezes the trim code points, 80 UTF-16-unit name limit
and one-scalar ordinal-uppercase mappings. A pair contains Unicode scalar values,
not Vestaboard API codes. Well-formed Unicode names are trimmed at both ends;
interior spaces/spelling remain. The resulting name must contain 1–80 UTF-16 code
units. Supplementary characters occupy two units. No NFC/NFKC normalization,
accent folding, locale casing or multi-character expansion occurs.

For comparison, replace each scalar using the frozen mapping or itself and compare
the resulting Unicode strings exactly. Trim-only names fail validation. Empty
names, unpaired surrogate code units and non-string public inputs are rejected
before mutation. Request/resource limits are separate from this name-length rule.
The comparison key is derived/versioned metadata, never the display name.

The mappings were enumerated from invariant Rune uppercase candidates admitted by
StringComparison.OrdinalIgnoreCase, excluding pairs that comparer does not accept.
The .NET contract consumer verifies all Unicode scalars against the actual pinned
runtime, and checks frozen trim points against Char.IsWhiteSpace. A runtime change
that changes this baseline must fail review, not silently rewrite the table.
Python must not substitute str.casefold/upper or SQLite NOCASE for these mappings.

`test-vectors/library-naming-v1.json` contains independently authored expected
normalization, UTF-16 boundaries and comparison outcomes. It includes Turkish I,
long s, sharp s, Greek sigma, Deseret, precomposed/decomposed accents and whitespace
that is deliberately not trimmed. Consumers use the expectations directly.

## Library namespace and mutation requirements

Library presentation uses lowercase `edit` and the protected bundled label
`Color Field`. HA board context menus offer only `edit` and `delete` for saved
boards/replacements. Bundled originals offer only `delete`, and protected Color
Field has no context menu. Board menus omit Move to new category and Item up/down;
category organization remains separate. Carousel name editing opens a name-only
popup for the selected saved board or replacement; bundled originals cannot be
renamed. Saved row metadata editing remains inline. Save validates the existing
namespace and changes only the name, retaining the captured date and board
contents. Cancel/Escape discards the draft; Enter saves it.

Display dates use `MMMM d, yyyy at h:mm tt` (for example, October 25, 2026 at
2:51 PM), in the existing local display zone. History dates use Saved's 10px
indentation beneath their row title. WPF History starts at Library's default
window width; expanding or focusing a row must not shift its icon or title.
Published History row titles show the board name without `Published to `;
existing stored generated labels remain intact. Observed titles retain their
source wording.
Selecting one History entry expands its read-only board preview beneath the
row, using Saved's preview sizing and active board appearance. Multiple
selection or clearing selection collapses the preview; selecting an entry
does not load the Playground or publish it. HA History omits the selection
instruction, preview caption and selection-count caption. Selected and focused
HA board rows enclose their action buttons within the whole-row treatment;
scrollable lists reserve balanced horizontal space for the scrollbar.
Deleted uses the Saved row's name, indented date and category placement. Its
second line is `deleted: ` followed by the local deletion date/time (empty when
no deletion timestamp is known). Category, bundled origin and action controls
are vertically centered. The bundled icon/label ends 35 DIPs before the trash
action in WPF and 25 CSS pixels before it in HA. Saved and Settings category editors give cancel a contrasting surface
and visible border, with sufficient action width to show its complete label.
WPF category dropdown add rows use the board dropdown's orange divider,
centered orange link text and transparent idle surface. The add action is a
footer outside the scrollable category items.

Category name editors save on Enter; Settings category rows also enter edit mode
on double-click. A rejected duplicate keeps the draft open and gives its name
field a red border and red focus treatment. Save Board and Add Library category
use the same field error treatment. Typing clears the stale field error. HA
Saved editors omit visible Name/Category headers while retaining accessible names.

`library-identities-v1.json` admits only the protected Saved category identity
from the existing candidate registry. It does not adopt the other catalog IDs,
sync revisions, collection epochs or protocol envelopes. New user categories and
saved items use nonempty canonical lowercase UUIDs independent of their names.

Active saved-board names share one namespace across all categories for each
device family. A category move cannot evade a name collision. Configured physical
board names have a separate owner and do not participate. New/renamed categories
share a collection-wide namespace, including protected Saved and admitted catalog
categories. Stable identities, not display names, own record/category references.

Duplicate Save requires explicit preview and confirmation of the existing ID and
revision; it never picks an arbitrary match. Overwrite retains the target identity,
category and order while atomically retaining the prior complete payload as a new
recoverable Deleted record. Rename rejects collisions. Recovery preserves the
restored ID and allocates an unused bounded ` (restored N)` suffix when necessary,
without overwriting the newer item or splitting a Unicode character.

`test-vectors/library-recovery-v1.json` admits recovery-name allocation independently
of storage and transport. Each name/expected value is an ordered array of
`[text, repetitionCount]` parts, concatenated without separators. Each occupied
entry uses the same notation. This keeps UTF-16 boundary cases countable without
deriving expected names from implementation. Compare against active names across
categories for the same device family, and select the first available positive
suffix; gaps are reused. Shorten the base by Unicode scalar boundary, not by
grapheme cluster; preserve complete scalars even when the result uses 79 rather
than all 80 units. A free original name is trimmed but receives no suffix.
Allocation must be rechecked atomically by the eventual persistent command owner.
These cases do not establish durable transaction or catalog-replacement parity.

`library-lifecycle.md` admits the user-only category/recovery/local-order reference
semantics and identifies the current HA-only trace consumer. It does not claim
complete Windows category parity or freeze transport/storage fields.

The exact lifecycle/command schema, catalog replacement links and identity registry
are still separate admission work. This naming subset does not adopt or extend
the unfinished content-sync schemas. No Library operation may read/send a device,
execute a template or publish as a side effect.

## Confirmation and field-feedback presentation

Carousel rename is headed `edit board` in both products, independently of the
physical Vestaboard settings editor. Name collisions use the current WPF owner
copy, pinned in HA's local presentation labels; imported/generated contract
snapshots are unchanged. HA Add Library category and carousel rename put the
error directly beneath the name field and before the action footer, mark that
field invalid, and return focus to its red error treatment. Typing clears the
stale error. Error brushes include a fallback when the HA theme omits its error
color. Validation never implies that a mutation succeeded.

Saved bulk deletion uses `Move the {count} selected saved boards to Deleted?`.
Permanent Deleted-board deletion uses `Delete the {count} selected board(s)?`,
with ordinary singular/plural grammar. Both show the exact selected board names
as bullets without a saved-board suffix. WPF summaries bind to the staged
selection, retain it while the current selection changes, and clear on cancel
or completion. Existing original protection, recovery and mutation guards remain.

History deletion is headed `Delete history?` and says `This permanently removes
the selected publishes from history` in both products. Schedule/Deleted
confirmations retain their own heading and description. HA confirmations use
the shared right-aligned cancel/delete footer and ordinary destructive text
button treatment. No deletion or scheduling semantics change.

HA carousel context actions use plain lowercase edit/delete text, without the
filled red trash-button treatment. Extra item-page controls are hidden in the
carousel; its own thumbnail navigation and keyboard paging remain. A completed
move/order no longer adds the redundant status sentence. Saved/Deleted/History/
Schedule focus and selection enclose complete rows, including action buttons;
inner summary hover/focus must not leave a second outline around metadata only.
HA collection rows share divider and padding treatment across Saved, Deleted,
History and Schedule. Hover tooltips show only the board, retaining an accessible
name. Paragraphs preserve WPF help-copy line breaks. Clicking outside an idle
inline Saved/category edit cancels its draft without persisting or consuming the
destination action; admitted/unresolved work and nested category dialogs retain
ownership. Settings Vestaboards retain local selection and whole-card focus.
Settings category edits highlight the whole row, report name errors with red
field focus and retain keyed rows through confirmed reorder refreshes. Motion
respects reduced-motion preferences; no optimistic mutation or replay is added.
WPF category dropdowns use pixel scrolling to avoid a trailing whole-item gap.
Category action groups retain count alignment and use shared action spacing.
