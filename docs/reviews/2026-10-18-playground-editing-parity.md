# Dated Playground editing comparison — 2026-10-18

This is a source/test diagnosis, not a new behavioral contract or a completed
parity milestone. TODO.md owns current priority. The comparison used WPF HEAD
300dea4 and the HA working tree whose static source identity is
worktree-25ab214c36d6. Existing owner edits were preserved. No WPF/native test,
installed HA integration test, real clipboard, key or board was used.

## Evidence and coverage

All 202 isolated HA frontend tests pass, with zero failures/skips. Nine synthetic
Node reproductions independently confirm the differences below in Backspace,
Delete, Enter, typed uppercase text, final-cell state, no-op redo loss, undo depth,
JSON formatting and errors. WPF expectations were read from existing source and
tests, not newly executed. Existing HA browser cases are authored evidence only
in this pass; several encode the differing behavior and must change with fixes.

The earlier arrow/single-bit paste fixes are present: non-Shift moves from the
original anchor, Shift extends from the active corner, independent row/column
clamps, single logical-name fill of a rectangle, active-corner JSON paste and
selection-aware undo. Their seven focused frontend regressions pass. This does
not prove native Firefox clipboard behavior or all editing parity.

## Findings, ordered by user impact

| Priority | Interaction | WPF expectation | Current HA difference |
| --- | --- | --- | --- |
| P1 | Backspace | Clears the current cell, then moves left, wrapping across rows. | Moves first and clears the previous cell. At row 2/column 1, WPF clears that cell; HA clears row 1/column 22 instead. |
| P1 | Delete | Clears current single cell and advances like Space; a range stays selected. Modified Delete/Backspace is not consumed by the editing path. | Single-cell Delete stays put; Ctrl/Alt-modified deletion is also consumed. Range blank-fill already matches. |
| P1 | Shift color shortcuts | Shift+R/O/Y/G/B/V/W/K paints Red/Orange/Yellow/Green/Blue/Violet/White/Black, including ranges. Shift+H is capability-dependent. | Input metadata contains characters but input handlers do not carry Shift color intent; Shift+R becomes letter R. Do not enable Heart on an unsupported target. |
| P1 | End-of-board typing | Last cell remains selected; exhausted typing is quietly consumed until selection moves. | Caret becomes sentinel 132. Further typing shows overflow; opening palette then applying a color fails with “Select a valid bit and color.” Logical-name paste still clamps through the selection path. |
| P1 | No-op edits and redo | PublishPreview records only changed board content. Deleting an already blank cell does not erase redo. | Single-cell erase and write always remember, increment revision and clear redo, even when content is unchanged. Copy/paste fill/block already avoids this. |
| P2 | Enter | Re-invokes current selection without advancing. | Jumps to next row; final row produces “No more rows.” |
| P2 | Cut | Ctrl+X copies the logical name/rectangle, then blanks selection only after successful clipboard write; undoable. | No cut handler or matching board command. Native editing of the hidden input is not board Cut. |
| P2 | Undo depth / shortcuts | Five board edits; Ctrl+Z Undo, Ctrl+Y Redo. Ctrl+Shift+Z still resolves to Undo in current WPF routing. | Fifty edits; Ctrl+Shift+Z means Redo. Keep board undo distinct from five Library-session deletion undos. |
| P2 | Clipboard document admission | JSON deserializer permits whitespace/reordered members and Web-default property casing while rejecting duplicate/unknown members. | Requires exact compact JSON serialization plus exact property names/order. WPF-produced normal compact blocks work, but equivalent reformatted blocks fail. Preserve strict bounds and duplicate rejection when aligning. |
| P2 | Error and feedback wording | Central AppText contains specific clipboard/fit errors and copy/paste/cut/undo statuses. Unsupported direct typed characters are quiet no-ops. | Hardcoded editor errors differ; unsupported typing displays an alert and success feedback is not equivalent. Details below. |
| P3 | Browser-only editing extras | No matching board Home/End/Ctrl+A or Escape-collapse handling in reviewed WPF control/command paths. Direct typed input accepts one character per event. | Adds Home/End, Ctrl+A, Escape selection collapse, multiline/plain-text paste and multi-character composition input. Preserve accepted external-text paste unless owner changes scope; do not remove it merely for parity. |
| P3 | Right-click palette | Same nine colors/Blank and three-column arrow navigation; Tab/Shift+Tab wrap choices; outside click dismisses ContextMenu. Keyboard-open starts at first color; mouse-open focuses current color. | Same values/range painting/arrows, but modal dialog always focuses current color and uses normal dialog Tab traversal including Cancel. No equivalent outside-click dismissal handler. Browser focus strategy needs explicit acceptance, not assumed native identity. |

### Message differences

| Scenario | WPF | HA |
| --- | --- | --- |
| Copied block does not fit | The copied selection does not fit from the selected position. | Not enough cells. Nothing changed. |
| Invalid selection JSON | The clipboard does not contain a recognized logical bit value. | Invalid selection. Nothing changed. |
| Unsupported direct typing | Ignored, no new error. | Unsupported character. Nothing changed. |
| Enter on last row | No movement/error. | No more rows. |
| Clipboard write unavailable | The Windows clipboard is currently unavailable. | Browser-specific manual-copy fallback; must not claim success on failure. Windows-specific wording should not be copied verbatim. |

The HA plaintext extension also means a supported string such as HELLO is typed
instead of rejected as a logical-value name. For mixed unsupported text it rejects
atomically. These are different operations, not messages that can simply be renamed.

Additional WPF parser discrepancy: Enum.TryParse plus Enum.IsDefined accepts
defined numeric enum strings as clipboard values, both standalone and inside
blocks (for example logical enum ordinal 1 is A). HA treats standalone 1 as text
and rejects numeric-string block cells. These are internal enum ordinals, not
protocol codes. Do not make ordinals part of the shared logical clipboard contract
merely to mimic this accidental acceptance; resolve name-only admission explicitly.

## Source/test map

WPF paths are relative to the sibling VestaHome repository, not HA dependencies:

- src/VestaHome.Controls/Board/VestaboardDisplay.xaml.cs: TryApplyEditingKey,
  TryApplyTextInput, TryMoveSelection, MoveToNextBit, TryHandleValuePickerKey.
- src/VestaHome.Wpf/ViewModels/PlaygroundViewModel.cs: TypeBit,
  TryResolveTypedBit, CutSelectedBits, PasteSelectedBit, PublishPreview, Clear.
- src/VestaHome.Wpf/Models/Workspace/BoardSelectionClipboard.cs: JSON admission.
- src/VestaHome.Wpf/Services/Playground/PlaygroundEditHistory.cs: capacity five.
- src/VestaHome.Wpf/Behaviors/VestaboardDisplayBinding.cs: Ctrl command routing.
- src/VestaHome.Wpf/Resources/Text/AppText.cs: clipboard/fit/status text.
- tests/VestaHome.Integration.Tests/Controls/VestaboardBitTests.cs:
  DeleteUsesTheSameBlankInputPathAsSpace,
  BackspaceClearsTheCurrentBitThenMovesLeftAndWrapsAcrossRows,
  TypedInputAdvancesAcrossRowsAndStopsAtTheLastBit,
  TypedInputTargetsTheFullSelectionWithoutAdvancing,
  EditableDisplayRoutesCutCopyPasteAndUndoKeyboardShortcuts.
- tests/VestaHome.Integration.Tests/Playground/PlaygroundViewModelTests.cs:
  ShiftLetterTypesColorShortcut, ShiftHTypesHeartOnCompatibleBoard,
  ShiftHTypesLetterHOnFlagshipBoard, UnsupportedTypedCharacterIsIgnored,
  rectangle clipboard/overflow and cut/undo cases.
- tests/VestaHome.Integration.Tests/Playground/PlaygroundEditHistoryTests.cs:
  bounded snapshots and selection restoration.

HA paths:

- custom_components/vestahome/frontend/editor.js: Draft operations/state/errors.
- custom_components/vestahome/frontend/index.js: key/input/copy/paste/palette.
- custom_components/vestahome/domain/presentation.py: glyph metadata.
- tests/frontend/editor-wpf-parity.test.mjs: seven fixed arrow/paste cases.
- tests/frontend/editor.test.mjs: ranges, alignment, clipboard, atomic text;
  tests alone do not assert WPF deletion/Enter/undo-depth expectations.
- tests/ha_browser/test_workspace.py: existing keyboard case explicitly expects
  Delete to stay put, Backspace to clear previous, Enter to advance, and
  Ctrl+Shift+Z to redo. Update these with parity changes, not just unit tests.

Clear and alignment have largely matching content effects, but Clear differs in
selection/undo details: WPF retains current selection and explicitly records its
clear snapshot even for an empty board; HA load resets selection to cell zero
and records only content changes. Alignment resets selection to zero in both.
This special Clear behavior must not be confused with the no-op erase defect.

No shared editing gesture/error vector currently establishes these comparisons
across both implementations. Next implementation should add that narrow contract
and test matrix while preserving accepted browser extras and atomic rejection.
