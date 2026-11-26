# Flagship special bit (WPF-014)

Each Flagship board, including Playground, stores a Heart/Degree selection.
New and legacy configurations without a selection default to Heart. Do not infer
the setting from a hostname, observed message or manufacture date.

Color and Bit selectors share a row, with 75%/25% column allocation. Both option
groups have aligned labels and equal preview heights. Bit offers rendered Heart
and Degree choices. Explain that boards shipped after Spring 2026 receive Heart
instead of Degree. Persist the choice with the board, not the Library message.

Both logical aliases remain valid portable values. They encode to the same
private physical slot; reads retain canonical Degree. Changing configuration
never rewrites layouts, History or scheduled messages. Render either alias as the
selected physical glyph everywhere: live board, Playground, guide, thumbnails,
graphic previews, detached displays and intermediate animation frames. Heart is
red (#C83034) on either finish; Degree keeps the normal glyph color. An explicit
Bit option preview always shows its own variant rather than the active board's.

WPF tooltips cross a separate presentation tree. Their preview inherits the
active selection from the placement target, including ordinary Border/Grid row
containers, and updates when that selection changes. Shared tooltip styling
must preserve this bridge without attached-property binding errors.

Shift+H types logical Heart on Heart-configured Flagship. Degree-configured
Flagship retains letter H. Asterisk/degree input remains logical Degree and uses
the configured glyph. Guide shortcuts reflect the current selection.
Heart appears once in the guide's first column with Shift + H. When configured
for Degree, the first column omits Heart and the third retains Degree with *.
The Playground context menu contains the eight colors and, only when configured
for Heart, a red Heart option. Blank is absent; Delete/Backspace still clear bits.

Windows settings store the selection with physical, pending and Playground
profiles. HA stores it in native config-entry options; ordinary combined-save
before/after journaling covers cancel, save and interrupted recovery. Missing
legacy journal fields mean Heart. Private .vestahome exports use version 2;
version 1 remains readable with Heart as the default (board-configuration-file.md).

Protocol source reviewed 2026-10-27: official VBML documentation lists heart
emoji and degree as aliases for the same position:
https://docs.vestaboard.com/docs/vbml/introduction/ . Spring 2026 wording and red
presentation are owner requirements; this change makes no new device-age claim
from network discovery. Filled remains unsupported by the Local API.
