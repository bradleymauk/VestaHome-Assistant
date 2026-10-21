# Non-AI WPF / HA desktop parity audit — 2026-10-19

This is a source and isolated product-UI audit, not a claim of installed HA or
native WPF acceptance. TODO.md owns work priority and execution evidence. The
comparison uses the current Windows checkout and HA working tree; existing
uncommitted work in either checkout is not a released baseline. Older review
tables describe their dated states and must not be read as current missing work.

AI remains deferred until WPF AI is finished. Advanced Workbench/source/data
editors remain deferred. Mobile/iPhone is optional, bottom backlog. None is a
prerequisite for the approved desktop Library/Playground acceptance.

## Owner-requested follow-through

The later combined HA-003 pass implemented the audited tooltip/help inventory,
Playground guide and logical keyboard map; shared Template/History row hover;
flat typed Deleted Template rows and rendered History bit badges. The actual
product UI and disposable production services now drive local review for History
and standalone scheduling too. SCHEDULING.md owns new durable scheduling and its
clock/quiet-hours/claim boundaries. HISTORY_DESIGN.md owns the explicit schema-three
upgrade and WPF-style active observed capture (owner requested on 2026-10-19).
The earlier BRAD decision below is therefore resolved, not still awaiting approval.
Parent BACK-062 owns the requested WPF parameter-field backlog item.

The tables below preserve the initial audit, not a second current backlog. Their
help, presentation, guide, observed-capture and standalone-scheduling gaps are
superseded by this follow-through. Native drag/focus/layout, installed/auth/browser,
board options, coherent backup/rollback and physical proof remain separate gates.
TODO.md alone owns current priority, test results and delivery status.

## What is implemented, not still missing

- Playground typing, logical clipboard/selection behavior, alignment, color
  picker, 25-entry undo/redo and shared editing-vector consumers.
- Graphic-first transition picker, named transitions, equal-width large-stepper
  controls and separate simulated transition preview.
- Product Graphics catalog, color controls, stable/resizable Library layout,
  adjustable category rail, add/edit/category organization commands.
- Saved row metadata, inline edit, soft deletion, explicit Playground transfer,
  bounded extended selection and original-request recovery.
- Deleted per-row and exact mixed board/template recovery, Cancel-first purge,
  and now one reviewed Restore all bundled across both fixed registries.
- Four starter Templates, explicit preview/transfer and durable lifecycle metadata.
- Publish History capture, preview/undoable transfer, extended selection and
  confirmed single/bulk deletion. It is not an unimplemented placeholder.

All of these still need their appropriate installed/native/physical evidence;
implemented and accepted are different columns, not interchangeable labels.

## Remaining UX work and evidence

| Area | Remaining difference or acceptance work |
| --- | --- |
| Deleted presentation | HA still renders a separate named Templates block, whereas WPF has typed flat Deleted rows. Shared selection and atomic actions do not eliminate this visual difference. |
| History presentation | HA uses a text initial badge and an explicit selected-board preview; WPF uses its rendered bit badge and shared Library row hover preview. Match reusable row/badge/hover behavior and verify focus rather than adding a second History model. |
| Template preview | HA exposes Heading/Message parameters and a Preview action; WPF's current Library tab presents fixed starter boards. This is the approved HA extension, not a missing WPF parameter editor. WPF also applies its shared row preview tooltip to Templates. |
| Graphics and list navigation | Native drag success remains unproved. Reorder/move/new-category command and handler tests do not prove a delivered browser drop. Verify carousel geometry, scrolling and focus through real interactions. |
| Keyboard and selection | HA modified-key ranges/type-ahead/batch selection are page-bounded. WPF extended ListBox selection is not defined by HA metadata pages. Mixed template rows have their own key handler; full boundary navigation, focus return, IME and spoken-output acceptance is still open. Do not silently expand hidden/off-page destructive targets. |
| Board/command rendering | Logical order and values have shared tests; CSS bit detail, seam/hinge/shading, animation pacing, icon/spacing/disabled visuals and command bounds are not pixel/native certified against WPF. Keep physical finish independent of app theme. |
| Help | WPF has a Playground guide entry/window. HA has inline instructions and errors, not an equivalent guide entry. A shared help-content/shortcut inventory remains work. |
| Cross-browser shell | Local rendered checks do not close installed HA theme, Firefox/Chromium, zoom, resizing, native Enter/Escape, focus restoration, clipboard and screen-reader acceptance. |

## Tooltip audit: concrete mismatches

The generated shared-label allowlist is not a complete shared tooltip catalog.
Matching visible labels does not establish matching help text or disabled help.

| Control | WPF evidence | HA evidence / gap |
| --- | --- | --- |
| Clear | AppText.ClearPlaygroundTooltip: “Clear the playground board.” | index.js creates Clear without that title/help. |
| Library | AppText.OpenLibraryTooltip: “Open the board library.” | LibraryPanel.connect uses “Open permanent Library”. |
| Preview transition | AppText.PreviewTransitionTooltip | HA renders the button label without the matching tooltip. |
| Step size / delay | AppText.TransitionStepSizeTooltip / TransitionIntervalTooltip | HA step-size lacks the full explanation; delay has a shorter local device-default/simulation title. Preserve a simulation caveat without dropping the common explanation. |
| Graphic actions/navigation | DeleteGraphicTooltip / ApplyGraphicTooltip / PreviousGraphics / NextGraphics | Several HA action titles use short labels or “Previous/Next thumbnails”; action help is not comprehensively imported. |
| Saved actions | DeleteSavedMessages / LoadSavedMessageTooltip | HA row titles use “Delete” / “use in playground”; names are accessible but help copy is not identical. |
| Templates transfer | UseTemplateTooltip is already generated | TemplatePanel.loadButton.title still uses local conditional text instead of the shared common help. Required recovery/unavailable-state explanations must remain truthful. |
| History / template rows | Theme.Library.xaml LibraryPreviewRowStyle attaches a board tooltip | HA has fenced board hover for Saved/Deleted only, not equivalent History/template row hover. |
| Disabled controls | WPF explicitly uses ToolTipService.ShowOnDisabled | Native HTML title on a disabled button is not an equivalent keyboard/help contract. Add accessible descriptions or a focusable explanatory wrapper where needed; native tooltip chrome alone is not the acceptance target. |

Next tooltip work should use authenticated committed WPF strings and a reviewed
literal-only importer extension, not hand-edit shared-labels.js. App-specific
failure, permission, storage-reconciliation and simulated-preview messages remain
local and must not claim a capability that HA does not have.

## Functional gaps, separate from visual polish

- Real scheduling remains absent in HA: durable schedules, date/time/recurrence,
  edit/reschedule/cancel, execution/restart/missed-occurrence handling and the
  corresponding management surface. The retired schedule demo is not product
  implementation. WPF has PlaygroundPublishView/ScheduleListView and runtime
  schedule ownership; do not conflate their strings with HA capability.
- Board setup/options are not a WPF-equivalent feature set. HA currently has
  manual existing-key setup, read verification, reconfigure/reauth and a fixed
  polling interval. WPF exposes discovery and monitoring/subscription preferences
  and Quiet Hours settings/override. Decide the HA-native equivalents; simply
  linking Settings to HA's integration page does not implement those controls.
- Coherent Library/Templates/History backup/restore, current isolated HA runtime
  execution, restart/upgrade/recovery acceptance and release packaging are still
  gates. They are not additional dialog styling work.
- Physical read/publish/transition behavior still needs a separately authorized
  board test. An acknowledged send is not observed delivery. No amount of local
  synthetic UX evidence closes that distinction.
- HA-native automation actions and HACS/release readiness remain separate HA
  delivery work. Current integration registration exposes authenticated commands
  plus Connection/Refresh entities; there is no ordinary Send service registered.
  This is not a request to add a second send path during UI parity cleanup.

## Differences that should remain platform-specific

- HA runs on the server and is controlled by authenticated browsers. Native tray,
  Windows startup, desktop toast/window chrome and DPAPI/settings paths do not
  belong in the HA browser. Use HA lifecycle/configuration/security facilities.
- Browser clipboard permissions and HTTP restrictions require explicit manual-copy
  fallback in some cases; WPF can use the native clipboard. Editing semantics
  should still match where browser access is permitted.
- HA theme variables and its shell should remain respected; an orange Windows
  theme is not a reason to ignore a selected HA theme. Board Black/White is a
  separate physical appearance in both.
- Native browser date/time/input and tooltip chrome can differ. Their visual
  rendering is platform-owned; action meaning, accessible help and error behavior
  can and should be aligned. This does not excuse ordinary command-row drift.
- WebSocket disconnect/reconnect, expired/admin permissions and uncertain SQL
  results require honest additional HA status/recovery controls. Do not remove
  them for cosmetic parity or replay a physical send automatically.

## Intentional choices, not unavoidable platform differences

- HA History is confirmed Publish History only; WPF also records separately
  labelled observed-board changes. HISTORY_DESIGN.md explicitly preserves the HA
  boundary. BRAD: changing HA to capture passive observations needs a separate
  product decision; it is not an incidental tooltip/parity correction.
- HA fixed bounded pages and current-page destructive selection are engineering
  choices, not a browser impossibility. Keep those limits explicit until a safe
  alternative is deliberately specified and implemented.
- HA's extra starter parameter fields were owner-approved. They are not required
  by HA, nor evidence that WPF's fixed starter gallery is broken.
- Sidebar width is currently browser-origin/profile-local; WPF stores an app
  preference. Content databases are independent, not synchronized. Cross-app
  content sync is separate future work, not an assumed parity feature.

## Principal source anchors

Windows: Views/PlaygroundView.xaml, PlaygroundPublishView.xaml,
PlaygroundAlignmentView.xaml, GraphicsLibraryView.xaml, SavedLibraryView.xaml,
DeletedLibraryView.xaml, TemplatesLibraryView.xaml, ManageView.xaml,
ScheduleListView.xaml, LocalBoardDetailsView.xaml, QuietHoursSettingsView.xaml;
Resources/Theme.Library.xaml and Resources/Text/AppText*.cs;
Services/Messages/LibraryAssetActionCoordinator.cs;
ViewModels/PlaygroundViewModel.cs (RecordObservedMessage).

HA: frontend/index.js, library-panel.js, template-panel.js, history-panel.js,
styles.js and shared-labels.js; tools/import_contracts.py LABEL_NAMES;
config_flow.py, coordinator.py, const.py and __init__.py;
HISTORY_DESIGN.md and MIXED_LIBRARY_RECOVERY.md. No real credentials, production
application data or running WPF windows were accessed by this audit.
