# HA-003 interface design review

Status: dashboard card presentation approved by owner (2026-10-16). Workspace
ordering is Current board on top, editable Preview below, on desktop and mobile.
Revised desktop/mobile workspace layouts approved by owner (2026-10-16).
An initial package-owned frontend now implements these layouts; FRONTEND.md owns
its input rules, installation instructions and remaining validation gates.
The owner approved the two-surface direction and design-before-frontend gate.
Dashboard presentation and the revised board-first workspace are now approved.
Neither approval authorizes a new runtime dependency, installation or live-system test.

## First-release scope: direct board typing

Owner update (2026-10-18): HA Advanced Workbench is explicitly deferred.
Do not add separate Text/VBML/template-source/template-data/logical-JSON editors
to achieve literal Windows parity. Existing pure compilers and shared contracts
remain available; this is a presentation-scope deferral, not their removal.

Owner clarification, 2026-10-17: Playground must be available without a physical
board/key, as in WPF. It is a real virtual target with durable local Current,
independent editable Preview and explicit local Publish/Refresh; it must never
claim physical delivery. Physical-board onboarding still verifies a read. The
command row follows WPF placement: Clear/Library left, alignment/transitions/
Publish center, and schedules/history, save, configuration vertically on the
right. Features without an admitted implementation remain explicitly unavailable,
not fake successful controls. FRONTEND.md owns implementation boundaries.

The owner selected direct board typing as the only first-release composition UI.
There is no separate text box/editor, VBML editor or template editor. This decision
supersedes the editor/preview split and input-mode tabs in the earlier mockups.
Existing text/VBML/template compilers and shared tests remain intact for future
use; this is a UI scope decision, not a backend removal or protocol change.

- Workspace: read-only Current board first, then a prominently editable 6 by 22
  draft Preview below it; both visible by default on desktop and mobile. Keep
  target selection, transition selection and explicit
  Send. The editable board itself is the live draft preview; do not require an
  extra text-editor-to-preview step.
- Click/tap a cell to place the caret; typing edits that cell and advances the
  caret. Provide arrow navigation, Backspace/Delete, paste and undo/redo. On mobile,
  cell selection must summon the keyboard and keep the caret/active row visible.
  Editing must not depend on hover or exclude keyboard/screen-reader users.
- Draft changes never write to the Current board or publish implicitly. Refresh
  retains the draft. Explicit Send validates an immutable complete logical-message
  snapshot against the current target; target/draft changes cannot publish a stale
  snapshot. Board edits do not add recorded message attributes or expose keys.
- Unsupported input and paste overflow must fail visibly with no silent clipping
  or partial paste. Review precise caret/row-edge, multiline paste and IME behavior
  and add deterministic tests before implementing the editor; do not invent new
  glyph mappings or bypass the existing unsupported-character policy.
- Dashboard: retain the compact read-only observed-board card and access to the
  direct-board workspace. Do not introduce a quick-composition text box. Whether
  direct typing also belongs inline on the card remains a later layout decision.
- Desktop color painting, rectangular selection and transition controls are now
  approved follow-ups described below. Separate text/VBML/template editors remain
  outside this first-release interface; mobile control remains deferred.

The approved conversation mockups use this board-first ordering. Sources are
preserved in `design/ha-board-first-desktop.html` and `design/ha-board-first-mobile.html`.
They are disconnected review fragments, not runtime frontend resources.
Dashboard card approval covers the compact observed-board presentation, not the
historical quick-text editor. Compose opens the direct-board workspace. Layout
approval does not install frontend resources or authorize live-system tests.

## Requested editing follow-ups

The approved saved-content design is in [Library design](LIBRARY_DESIGN.md). It
defines workspace Save versus Library selection/preview/transfer, duplicate-name
overwrite review and recoverable deletion. The disconnected demo now prototypes
Save/Library dialogs using temporary memory only, not implemented storage or
permission to alter the hosted demo/HA installation. The installed HA workspace
does not offer these prototype buttons without an admitted durable backend.

Owner feedback 2026-10-16 explicitly resumes these HA-003 desktop editor changes:
right-click color selection with an equivalent keyboard-accessible control and a
transition picker with graphics and explanatory descriptions comparable to the
Windows control, styled with HA themes rather than Windows shell resources.
This supersedes the earlier color-painting deferral for desktop editing. Owner
approved completing transition controls and multi-bit selection on 2026-10-16.
Desktop rectangular selection uses drag, Shift-click, Shift-arrows and Ctrl+A;
Escape collapses it. Selection-wide color/delete/single-character edits are one
undo action, with anchor/caret restored by history. Owner deferred iPhone/mobile control; touch
gestures and mobile interaction review are not active implementation requirements.
Keep transition descriptions distinct from claims about actual
physical timing/order. Repository Issues track implementation priority and status.

Owner subsequently requested alignment in the current desktop pass: the six
Windows-equivalent whole-draft alignment actions join copy, colors and transitions.
Command-bar functional parity is the desired follow-up direction, not pixel-identical
Windows styling. Classic/default omission, semantic step size/delay and a local
Stop-capable transition preview are now approved desktop scope. HA-owned scheduling
remains separate work. Mobile control remains deferred.

Owner requested a Grid-based command-bar alignment correction and scheduling UX
on 2026-10-16. This resumes the desktop scheduling presentation prototype only,
not schedule persistence/execution or Windows/HA synchronization. Reuse semantic
Alignment/Transitions/Publish sections with shared Grid rows and nested controls,
HA colors and Now/Schedule actions. The schedule review must capture an immutable
complete board/transition, show target/date/time/recurrence/time-zone context,
preserve captures during edits, and make Cancel/Escape and temporary status clear.
The demo must never imply an executing schedule or hide missing DST/quiet-hours
validation. Installed scheduling stays unavailable until its own backend gates.

Owner removed the auxiliary editor row: no Row/Column selectors, Type in selected
cell, Copy Preview or Undo/Redo buttons, and no visible position text. Board click
and keyboard navigation/editing remain; Home/End select board endpoints. Preserve
screen-reader position feedback without recreating the visible row elsewhere.

## Superseded review material

The four views below are retained historical design evidence. Their text editor,
input-mode tabs, quick-composition text area and separate Preview button are not
the current first-release plan. Do not implement them from this prototype.

`design/ha-interface-review.html` preserves the interactive review fragment shown
in the development conversation. It is design evidence only, outside the HACS
runtime package. The conversation renderer supplies its variant carousel, icons
and optional design controls. It is not a standalone HA panel or dashboard card,
does not register frontend resources, and must not be loaded into a real HA
installation. No third-party frontend code or dependency is added to the product.

Four views share the same content/state vocabulary:

1. Desktop workspace: HA navigation and board selection above an editor/preview
   split. Compose is on the left; unsent Preview and separate Current board are
   on the right. Explicit Send preview is in the lower action row.
2. Mobile workspace: board selection and Preview first, a collapsible Current
   board, then editor and send action in normal scrolling document flow. No
   floating desktop windows or fixed-height editor/keyboard trap.
3. Dashboard card: board identity, last-read health, observed board, Refresh and
   Compose. The card must remain useful without opening the full workspace.
4. Mobile dashboard: the same compact card, with wrapping labels and touch-sized
   actions rather than a scaled-down desktop screen.

The dashboard demo expands an in-card editor so its controls can be inspected
locally. The production recommendation remains Compose opening the full workspace
with that board selected. Quick composition inside the card is an optional design
alternative, not an approved extra feature or navigation implementation.

## Design ownership and visual language

- Follow HA navigation, light/dark appearance and theme support. Use blue HA
  accents for primary actions, selection and focus; do not copy the Windows
  dark/orange window shell, tray, toast stack or floating pop-out behavior.
- Preserve VestaHome names, board proportions and familiar composition terminology.
  Physical Black/White board finish is independent of the application theme.
- Board choice belongs in workspace chrome. Multi-board examples are fictional
  separately configured entries, not synchronized groups or automatic discovery.
- Current board always means the last complete observed read, never the draft,
  preview, requested target or acknowledgement. Retain and visibly mark stale
  current content on failure. A last-successful-read indicator is not a live ping.
- The editable draft is visibly unsent and previews its edits immediately. Send
  must validate the active draft and target. Refresh retains the draft; changing target must not
  silently discard it. Exact cross-board draft persistence is not decided here.
- Future text/VBML/template surfaces must reuse the Python compilers, not add a
  second protocol/formatting oracle. They are not in the first-release UI. Direct
  cell typing is now first-release scope; color painting and richer composition
  controls remain later work. None is implemented by the retained prototype.

## Outcomes and safe actions

| Situation | Proposed presentation | Existing backend boundary |
| --- | --- | --- |
| Last read succeeded | Observed content, latest-read status and Refresh | Coordinator owns the complete logical message |
| Draft changed | Editable board immediately shows the unsent draft | Send validation must bind to target and draft generation |
| POST acknowledged | Acknowledged/checking notice; Current remains unchanged | One delayed readback, not proof of physical delivery |
| Readback matches | Observed board updated; verification matched | No automatic additional POST |
| Readback differs | Display actual observed content and explain difference | No overwrite/resend as recovery |
| Read failed | Stale observed content; Refresh remains usable | Last-good message retained; genuine errors change read health |
| Delivery uncertain | Persistent uncertainty and explicit Refresh path | No automatic retry; do not imply cancellation prevented delivery |

The prototype conservatively disables Send while offline, awaiting readback or
uncertain. These are review proposals, not newly enforced backend restrictions.
Final Send-action enablement, duplicate-admission handling and accessibility help
must be reviewed together before exposing a user-facing action. A deliberate
new send can supersede verification in the existing backend; the UI must not
present that as an automatic recovery action.

## Prototype limits and verification

- Synthetic local data only. No HA session, key, origin, persistence, network
  request, installed frontend, physical board or real publish is involved.
- Preview demonstrates basic ASCII lines/alignment. It intentionally does not
  reproduce full formatting, AutoReplace/Reject, wrapping or all glyph semantics.
  VBML/template tabs render supplied samples only; edited source is not compiled.
- Send/Refresh are explicitly disconnected demonstrations. Neither proves any
  request, rendering completion, elapsed mechanical timing or HA availability.
- Optional review controls explore Black/White finish, ready/read-failed/
  readback-pending/uncertain states and mobile Current expansion. They are design
  controls, not new product settings. Only those choices may be retained by the
  review host; edited message text is not sent back to the conversation as state.
- Browser review checked complete 132-cell grids, distinct current/preview,
  text preview, local dashboard composition, no horizontal product overflow at
  360/320-pixel viewport widths, and no console errors. The smallest screenshot
  capture was scaled by the browser surface; DOM bounds supplied the overflow
  evidence. These checks do not prove an implemented HA frontend or accessibility
  conformance. The future production UI needs dedicated browser/a11y tests.

## Implementation and approval gate

The owner approved dashboard cards and revised board-first desktop/mobile
workspace layouts. First-release direct typing remains approved; prior text-editor
layouts are superseded. Do not add a quick-composition text box. Layout approval
does not establish production input/accessibility behavior or authorize live tests.

After review, HA-003 proceeds in this order:

1. Layout approval and authenticated logical-message Send command complete.
   Keep fake-only tests and current-versus-acknowledged outcome distinctions.
2. Extend the authenticated, bounded frontend boundary for Current/status reads
   and subscriptions; decide packaging
   of the dashboard card/workspace. Do not expose private board content as ordinary
   recorded state attributes or credentials to the browser. Do not bypass HA auth.
3. Implement read-only Current, direct board typing/live draft preview and explicit Send using shared
   behavior; test stale previews, target changes, unavailable state, cancellation,
   uncertain delivery, cleanup and keyboard/touch operation.
4. Add color painting and text/VBML/template interfaces only in later reviewed slices.
   Matching observable behavior is the parity goal, not copying every desktop view.
5. HA-001 installation checks, then separately authorized disposable-HA testing.

Library/content sync, shared scheduling, search, AI, Windows gateway extraction,
OnAir migration and public distribution remain deferred/separate backlog work.
