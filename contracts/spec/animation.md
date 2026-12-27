# Animation Contract

`transitions-v1.json` owns the ordered transition names, descriptions, logical
strategy names and existing API strategy strings for both presentations. WPF
embeds this catalog; HA imports a reviewed hash-bound copy and generates its
picker metadata and backend strategy vocabulary. Classic has null strategy/API
code and sends no overrides. This metadata does not redefine provider animation
ordering, API behavior or acknowledgement semantics. Collapsed transition
selectors expose the selected description as their tooltip.

Single-Note and Flagship selectors use the supported strategies for their
product, including in the virtual Playground and Rotation editor. Note offers
Classic, Wave, and Drift. Wave and Drift use the Local API transition object
with a 3 × 15 matrix and at most 15 columns per step. Publish Now and Schedule
capture the selected settings, and physical Rotations capture them per
occurrence. The [Vestaboard product guide](https://help.vestaboard.com/transitions)
identifies Curtain as Flagship-only. The Local API documents a shared per-message
object with a Flagship example. Offline tests verify the Note request shape and
admission. Physical Note playback and tuning need a device check. The Note Array
has no array-wide Local API transition contract.

Existing strategy strings and the Wave/Drift/Curtain aliases were rechecked
against the official [Local API endpoints documentation](https://docs.vestaboard.com/docs/local-api/endpoints/)
on 2026-11-05. The catalog adds no strategy or timing parameter.

Clear and Copy Live are unavailable during an active Playground transition
preview. Completing/stopping the preview restores their ordinary admission;
blocked actions cannot stop the preview or mutate its retained draft.

## Shared preview evidence

`test-vectors/animation-v1.json` freezes cumulative logical activation groups,
the reviewed preview flap order, finish aliases and exact timeline delays in
100-nanosecond ticks. Group recipes start Blank and target A everywhere; timeline
recipes start A everywhere and override the listed zero-based cells. Random
ordering is deliberately not frozen: each cell activates once, prior activations
remain, and cumulative changed counts match. Consumers assert all 132 cells.
These are preview tests, not native-code payloads or measured motor timings.

The Python planner locally bounds target groups to 132 and total flap changes to
33,792, rejecting excess work without returning partial frames. These defensive
budgets are not firmware limits. The in-memory Python player validates before
supersession, invalidates late waits, starts from the last rendered state and
drains owned tasks on close. It is not yet attached to an HA entity/service.
Heart and Degree share one physical slot; the board-specific selection in
`special-bit.md` controls its rendered glyph, including intermediate frames.
Physical-provider validation still rejects unsupported Filled values.

Local API strategy names were rechecked against the endpoint source below on
2026-10-15. No board was contacted; physical timing/direction remain unverified.

Status: Local API transition request contract and published app-name mappings
verified on 2026-09-28. The Flagship's published 64-character Bit presentation
order was reviewed on 2026-10-03 and drives preview flap sequencing; physical
timing and direction remain pending live-device verification.

- Core owns logical transition sequencing independently of UI technology.
- Presentation layers own visual animation.
- Physical ordering must be verified and must not be inferred solely from native API numeric codes.
- Animation is asynchronous and cancellable.
- A newer target supersedes an obsolete target and transitions from the current rendered state.
- Timing is configurable with a realistic default.
- Transition-group offsets are minimum start times, not permission for two
  rotations of the same Bit to overlap. A Bit that appears in multiple target
  frames completes its earlier forward rotation before beginning the next one.
  Different Bits remain independent and may advance in parallel.
- WPF and Home Assistant should produce behaviorally equivalent logical transitions.

The Local API accepts the published strategies `column`, `reverse-column`,
`edges-to-center`, `row`, `diagonal`, and `random`, with optional non-negative
`step_interval_ms` and positive `step_size`. Official documentation maps
`column` to the app's **Wave** transition, `reverse-column` to **Drift**, and
`edges-to-center` to **Curtain**. The WPF app presents those friendly names
while preserving the provider enum and payload. The remaining strategies use
plain descriptive labels. Documentation is sufficient for request composition
but does not replace live-device verification of physical timing and ordering.

The official Local API documentation does not publish numeric upper bounds for
`step_interval_ms` or `step_size`. Product controls therefore use semantic
bounds rather than claiming protocol limits: row count for `row`, diagonal-step
count for `diagonal`, bit count for `random`, and column count for the remaining
sequenced strategies. A zero interval is represented as the device default and
is omitted from the request. Classic and Cloud API transitions do not expose
these Local API tuning controls; the Cloud API instead supports the published
`gentle` and `fast` speed values.

Source: <https://docs.vestaboard.com/docs/local-api/endpoints/>, retrieved
2026-09-28.

For Flagship preview, an activated Bit advances forward through the published
64-flap presentation order: A–Z; `! @ # $ & ; ( ) - + = : ' " % , . ?`;
degree and slash; 1–0; then Black, White, Red, Orange, Yellow, Green, Blue, and
Violet. Blank uses the finish-matching Black or White physical flap; Filled
uses the contrasting flap. Multiple activated Bits animate independently and
may overlap. Core combines group offsets and per-Bit availability into one
cumulative logical timeline. Preview and virtual publication render that same
plan; presentation remains responsible for cancellable waits and visual state.
The 18 ms visual flap interval is a UI simulation choice, not a claim about
motor speed. A live Flagship comparison remains required before classifying
physical timing or rotation direction as hardware-verified.

Physical-order source: <https://www.vestaboard.com/guide>, retrieved
2026-10-03. Character identity cross-check:
<https://docs.vestaboard.com/docs/charactercodes/>, retrieved 2026-10-03.
