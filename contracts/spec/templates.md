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
