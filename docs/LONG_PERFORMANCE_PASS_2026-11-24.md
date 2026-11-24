# Library paint and lifecycle qualification

BACK-150 / BACK-158, 2026-11-24. Library-owned boards retain their 132 current cells
and update glyph/color/selection/accessible text. External clears build fresh
cells; badge ownership remains current. Main and other editors keep their default
replacement lifecycle. No authority, revision or message decisions are cached.

The production renderer probe, using a disposable synthetic DOM and ten warm
samples, measured 64/128/200 changed paints. Cell creation fell from
8,448/16,896/26,400 to zero beyond the initial 132; medians fell from
29.494/63.827/111.370 ms to 1.048/2.452/3.940 ms. These exclude browser layout,
network and server latency. Run tools/library_board_paint_probe.mjs with pinned Node.

Regression coverage reproduces duplicate subscription readiness, late closed
stream callbacks, held disconnected native metadata owners, retired picker
handlers, fresh native selection keys and missing known target metadata. Repair
coalesces repeated updates, is bounded to three read-only attempts per scope and
distinct observed state, and rechecks foreground/original/session/selection before
adoption. No publication or original is replayed. An exact native mapping is
mandatory; ambiguity fails closed. This reproduces one metadata-gap route to the
earlier unavailable preview, not a conclusive attribution of that live incident.

All 1,626 frontend and 2,368 Python foundation tests pass with zero failures or
skips. Source/toolchain, Ruff, format and contracts pass. After the backend gate,
only final frontend guards/docs changed and complete frontend/source gates reran.
No WPF control, either AI-tab change, DPAPI test or private key access occurred.

Six modules deployed over Samba with a verified old baseline and separate
code-only backup. All 469 tracked runtime files match. HA restarted; public
revision 2146133bb9cafedd4c3e61d4 serves the expected target-preview bytes.

The reviewed 127/069/084 rotations were moved out/back through the production
queue, three accepted at depth three each way. Source/destination counts returned
125/0 via 122/3. Each burst retained thirteen policy reads and three prepare,
execute and receipt checks. Queue times were 691.8/606.5 ms; preview DOM
25.0/9.4 ms; row reconciliation 13.9/2.9 ms. These nested spans overlap.
No general queue improvement is claimed against the prior small live sample.
No named reset/reload/fallback or console error appeared in the measured windows;
generic reads are not thereby ruled out. Live replies were not discarded here;
recovery and partial-completion evidence is the isolated gate.

The normal URL passed Saved four-record keyboard selection, single-row reselection
with restored row actions, and Deleted three-record selection with bulk restore
visible. No destructive row action was invoked. Diagnostic controls reduce the
available list area, so normal layout checks use the flags-free URL.

A 306-second flags-free quiet check retained the selected category, all 132
target-preview cells and connected indicator with no console errors. Library was
closed and HA left in its normal workspace. This bounded check does not establish
an indefinite soak or conclusively attribute the older live incident.

Opening before HA native startup finished required a read-only Reconnect once
startup completed. Automatic initial-discovery recovery is a BACK-158 follow-up,
separate from repair of a previously known current target. Authority, exact
revision/receipt verification, original recovery and full refresh fallback remain.
