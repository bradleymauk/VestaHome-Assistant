# BACK-125: HA primary accent review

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

Current accent adjustment targets Card only. Computed blue/purple/gray examples
meet 4.5:1 on Card but can fall below 3:1 on Action. Follow-through must inventory
actual accent-text/focus placements and check contrast on their actual fixed
dark surfaces. Retain the owner's primary hue for accents while distinguishing
contrast-adjusted text roles. Check unsupported CSS color forms and the blue
fallback with bounded parsing and no new dependencies.

Physical bit colors, board Black/White appearance, publisher identity accents,
privacy/sync meaning and artwork remain independent. Advanced's light source
canvas is intentional WPF parity. Preserve the shared semantic-text-theme
specification's brand exceptions and fixed VestaHome orange.

Installed profile switching, reconnect, missing/invalid primary color, contrast,
desktop resizing/zoom and the fixed-dark background seam remain open acceptance.
This checkpoint does not close those items or authorize a light theme.
