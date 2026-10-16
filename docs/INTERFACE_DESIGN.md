# HA-003 interface design review

Status: proposed layouts awaiting owner review, not implemented product UI.
The owner approved the two-surface direction and design-before-frontend gate.
Approval of that direction is not approval of these detailed layouts or a new
runtime dependency, installation or live-system test.

## Review material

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
- Preview is visibly unsent. Editing source/alignment or changing target requires
  Preview again before Send. Refresh retains the draft; changing target must not
  silently discard it. Exact cross-board draft persistence is not decided here.
- Text, VBML and template modes reuse the Python compilers. Do not implement a
  second browser-side protocol/formatting oracle. Color/visual editing and richer
  template data controls need a subsequent design slice; they are not shown or
  declared complete by these initial layouts.

## Outcomes and safe actions

| Situation | Proposed presentation | Existing backend boundary |
| --- | --- | --- |
| Last read succeeded | Observed content, latest-read status and Refresh | Coordinator owns the complete logical message |
| Draft changed | Previous preview marked; Send disabled until re-preview | UI must bind validation to target and draft generation |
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

BRAD: review the four layouts and whether dashboard Compose should open the full
workspace (recommended) or also offer quick composition. Detailed layout remains
pending; do not infer approval from the earlier two-surface agreement.

After review, HA-003 proceeds in this order:

1. Expose validated Send actions through the existing coordinator; keep fake-only
   tests and current-versus-acknowledged outcome distinctions.
2. Decide the authenticated, bounded frontend data/command boundary and packaging
   of the dashboard card/workspace. Do not expose private board content as ordinary
   recorded state attributes or credentials to the browser. Do not bypass HA auth.
3. Implement current display, composition, Preview and explicit Send using shared
   behavior; test stale previews, target changes, unavailable state, cancellation,
   uncertain delivery, cleanup and keyboard/touch operation.
4. Add visual/color editing and richer composition controls in reviewed slices.
   Matching observable behavior is the parity goal, not copying every desktop view.
5. HA-001 installation checks, then separately authorized disposable-HA testing.

Library/content sync, shared scheduling, search, AI, Windows gateway extraction,
OnAir migration and public distribution remain deferred/separate backlog work.
