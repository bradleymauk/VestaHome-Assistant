# Playground editing contract

WPF and HA desktop editors use the same editing rules for Flagship (6 x 22)
and Note (3 x 15). Each selection has an anchor and an active corner.
Protocol codes and durable Library and Publish History retention are separate.

- Keep at most 25 changed-board undo and redo snapshots with their selection.
  No-op edits preserve redo; a real new edit clears redo. Ctrl+Z undoes;
  Ctrl+Y and Ctrl+Shift+Z redo. Library deletion recovery remains separately bounded.
- With the editable board focused, Ctrl+A selects all 132 or 45 bits without changing
  board content or undo history. Text fields retain normal text selection and
  read-only displays do not select for editing. HA also accepts Command+A.
- Delete blanks current then advances; Backspace blanks current then moves left,
  wrapping across rows. A selected rectangle is blanked without collapsing it.
  Modified Delete/Backspace must not mutate the board.
- Enter collapses to column one of the next row from the active corner. On the
  last row it leaves content/selection unchanged quietly, without wrapping.
- Plain Escape collapses a multi-bit selection to its original start anchor,
  including reverse drags and Shift extensions. The next typed bit starts there;
  content and undo history are unchanged. An open palette dismisses first and
  retains the range. Single/no selection, read-only displays, modified Escape
  and IME processing retain their existing host/editor behavior.
- Supported direct typing advances across rows. On Note and Flagship, after
  typing the last bit keep it selected and quietly ignore additional single
  keystrokes and forward Delete. Backspace clears that last bit in place,
  even after extra keystrokes. The next character replaces it. Further
  Backspace uses the ordinary current-bit rule above. Undo restores the
  previous board and end-of-board typing state. Never wrap to the first bit.
  Unsupported direct characters are quiet no-ops. External text paste is atomic
  and reports unsupported input/overflow rather than truncating it.
- Shift+R/O/Y/G/B/V/W/K fills Red/Orange/Yellow/Green/Blue/Violet/White/Black;
  a single bit advances, a range retains selection. Heart requires target support;
  Shift+H is ordinary H on Degree-configured Flagship and Heart on the default
  Heart-configured Flagship. See `special-bit.md`. CapsLock alone does not select colors.
- Copy one bit as its logical name; paste a trimmed case-insensitive logical name
  across the selection. Copy ranges as version/rows/columns/bits JSON; paste at the
  active corner, reject overflow atomically, then select the pasted rectangle.
  JSON whitespace, member order and property-name casing do not change meaning.
  Reject duplicate members (including case aliases), unknown members, unknown bit
  names and internal numeric enum ordinals. Block bit names are case-sensitive.
- Cut writes the copied data before blanking selection; failed clipboard writes
  leave content and undo untouched. Browser clipboard access has a browser-specific
  recoverable fallback; it must not falsely report success or cut without copying.
- Clear preserves selection and records only content/draft changes. The
  alignment selector defaults to `board` and uses the same selected and
  unselected text treatment as `now` / `schedule`. Board alignment resets
  selection to the first bit. The `row` mode moves the whole
  occupied span of each selected row independently, or uses the active row for
  a single focused cell. It preserves internal blanks and the selection,
  disables vertical alignment, and records all changed rows as one undo step.
  Neither operation publishes.
- Palette mouse-open focuses the current color (Red fallback); keyboard-open
  starts at Red. Arrow/Tab navigation wraps its three-column choices. Escape or
  outside click dismisses without applying; dismissal restores editor focus.

Clipboard errors use equivalent central wording: invalid data is “The clipboard
does not contain a recognized logical bit value.” Selection overflow is “The copied
selection does not fit from the selected position.” OS-specific clipboard guidance
may differ. HA retains accepted external multiline text paste and desktop browser
Home/End navigation as an explicit extension.

Shared synthetic cases are in test-vectors/playground-editing-v1.json. HA may
stage a byte-identical test-only candidate before an authorized source commit;
that is not a pinned imported/runtime contract or verified browser acceptance.
