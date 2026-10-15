# Template Contract

v1 supports variable substitution such as `{{variable}}` and simple conditionals. Templates must not permit arbitrary executable code.

Consumers provide template data. Core must not retrieve weather, calendars, Home Assistant entities, or other external data.

Template output flows through the normal text/VBML formatting and validation pipeline and ultimately produces a logical `VestaboardMessage`.

The WPF unified library may offer built-in, board-sized starter templates. A
starter template is stored and previewed as logical content, remains editable
after insertion, performs no external retrieval, and never sends by itself.
Parameterized template authoring and template data remain advanced-editor
functionality; the starter gallery does not weaken the renderer contract below.
Built-in starter templates may be hidden from the WPF gallery and restored from
its application-local Deleted section. Restoration applies only to assets still
shipped by the running application build; it does not retain arbitrary deleted
user content or retrieve templates from a remote service.

## Implemented safe syntax

- `{{name}}` substitutes a caller-supplied string and fails when the value is
  missing.
- `{{#if name}}truthy text{{else}}false text{{/if}}` selects one branch.
- The `else` branch is optional.
- A value is false when missing, null, empty, whitespace, `false`
  case-insensitively, or `0`; other values are true.
- Nested conditionals and arbitrary expressions are rejected. Template input
  cannot execute code, access objects, or retrieve external data.

## Deterministic safety and rejection

All source syntax is validated, including unselected conditional branches.
Orphan/repeated else markers, orphan closing markers, unmatched delimiters,
invalid names/expressions and nested blocks produce `template_syntax`. Missing
variables in a selected branch produce `template_variable_missing`; unselected
branches need no supplied values. Inserted values are output only and are never
rescanned as template source. Dot-containing variable names are literal dictionary
keys, not property access. Whitespace uses Unicode White_Space semantics; ASCII
file/group/record/unit separators U+001C–U+001F are not whitespace. False/0 tests
do not trim nonempty values before comparing.

Both implementations bound input, total data and output at 128 Ki characters
and data at 4096 values as defensive application limits, not firmware constraints.
Windows counts UTF-16 units and Python counts string characters for these local
budgets; these limits are not a cross-platform serialized-size guarantee.
Stable local limit codes are template_input, template_data and template_limit.
No partial rendering is returned after a failure. Error strings omit input/data.
Shared rejection cases live in `test-vectors/composition-invalid-v1.json`.
