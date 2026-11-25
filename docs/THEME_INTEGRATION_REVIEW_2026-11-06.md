# BACK-125: HA primary accent review

## 2026-11-24 completion follow-through

The current qualification supersedes the older pending implementation notes
below. Installed profile controls verified a custom purple primary, HA Light
mode with fixed-dark VestaHome surfaces, and restoration of the original Dark
profile (#ff8000 primary, #0080ff accent). Window stayed #111315 and Card
#1b1e21. HA's own contrast adjustment changed the selected purple to #9f8ae3;
VestaHome followed that actual inherited primary, not the originally typed hex.

The remaining color-form gap is repaired centrally in text-theme.js. Named/HSL
values resolve through the browser's color parser using one removed hidden
probe, only for a changed unparsed accent. Ordinary hex/rgb values need no probe.
Invalid, translucent, context-dependent or unsupported colors use the same opaque
#18bcf2 fallback for the actual accent fill and contrast calculations. No theme
engine, private HA import, dependency, host-surface inheritance or physical-bit
recoloring was introduced. Refresh coalescing and detach cancellation remain.

The full offline frontend gate passes 1,693 tests. New native browser cases use
HA's real authenticated set_theme service for named/HSL/invalid/transparent
themes. Both engines pass all 12 theme cases each, including desktop profiles,
reload/reset, draft/focus and board-finish independence. The probe lives inside
the actual shadow tree; an unslotted light-DOM version was rejected by these
tests and never deployed. All 24 final-source CI jobs pass at c62d322.

The one runtime module was backed up over Samba and deployed; all 485 installed
runtime hashes match qualification. HA restarted through the Codex browser,
reconnected and exposed the new inline accent token with the original primary
and dark surfaces. The consolidated parent report is
docs/validation/HA_LIFECYCLE_QUALIFICATION_2026-11-24.md. Earlier pending notes
below are historical; this review and its approved implementation are complete.

Reviewed 2026-11-06. Owner scope: follow HA's primary accent color only. Keep
VestaHome's dark surfaces, text palette and dark native controls. Do not implement
a light theme or inherit host surfaces. Local commits only; no push or deployment.

## Existing implementation and evidence

text-theme.js maps inherited --primary-color to --vh-accent-color. Its coalesced
animation-frame refresh derives readable accent text/title and filled-button
foregrounds. The workspace hass setter schedules refresh; detach cancels pending
work. styles.js deliberately retains fixed Window/Card/Inset/Action surfaces and
color-scheme:dark. No new host-theme engine is needed for the approved scope.

Actual product components were probed at 1280x1000 using isolated synthetic
profiles and transport. Blue, custom dark blue, custom purple and return changes
update accent text while preserving the draft, dark scheme and #111315 Window.
A synthetic host light profile likewise leaves VestaHome dark; this is required
behavior. Evidence: parent checkout artifacts/text-consistency/ha-back125-review.json
and screenshots. There were no JavaScript errors. These probes do not establish
installed HA profile switching; no owner profile or live data was changed.

The supplied screenshot measures Window #111315 and lower surrounding surface
#111111. Any seam correction must stay within the fixed dark palette: review
panel height/background coverage rather than inherit HA light surfaces.
The versioned [HA custom panel owner](https://raw.githubusercontent.com/home-assistant/frontend/20261028.4/src/panels/custom/ha-panel-custom.ts)
sets its own surrounding background to the host primary background. Read-only
inspection of the installed Firefox workspace reproduced the strip below the
content edge. The workspace now uses desktop viewport height rather than relying
on percentage resolution through its parent; main content still scrolls internally.
No parent/global CSS, host theme or dashboard-card sizing is changed. Installed
verification of the new sizing remains pending because this pass is commit-only.

## Verified HA boundary

[HA theme documentation](https://www.home-assistant.io/integrations/frontend/)
documents primary-color and accent-color as distinct variables. This integration
follows primary-color, the primary accent requested by the owner; it does not
switch to the separate accent-color variable.
[Core 2026.11.0's manifest](https://raw.githubusercontent.com/home-assistant/core/2026.11.0/homeassistant/components/frontend/manifest.json)
pins frontend 20261028.4. Its
[theme application owner](https://raw.githubusercontent.com/home-assistant/frontend/20261028.4/src/common/dom/apply_themes_on_element.ts)
applies profile variables and resets previous properties. Consume the resulting
inherited primary color; do not import private HA modules, parse profile
configuration or introduce a separate theme engine.

## Remaining bounded work

The review reproduced Card-only accent adjustment falling below 3:1 on Action
for blue/purple/gray examples. The correction checks the shared accent text/title
against all four fixed dark tiers and includes them in the refresh key. Exact
primary accent fills remain unchanged and use their own contrast foreground.
Focused regressions cover all tiers and action-only surface changes. Unsupported
CSS color forms and the blue fallback still require bounded compatibility review;
no dependencies or host theme engine were added.

Physical bit colors, board Black/White appearance, publisher identity accents,
privacy/sync meaning and artwork remain independent. Advanced's light source
canvas is intentional WPF parity. Preserve the shared semantic-text-theme
specification's brand exceptions and fixed VestaHome orange.

Installed profile switching, reconnect, missing/invalid primary color, contrast,
desktop resizing/zoom and the fixed-dark background seam remain open acceptance.
This checkpoint does not close those items or authorize a light theme.
