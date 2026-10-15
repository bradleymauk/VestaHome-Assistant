# VestaHome Assistant work status

Parent roadmap: VestaHome RMAP-006 / HA-001–003 / SPEC-006. This file tracks only
Python delivery; VestaHome TODO.md owns cross-product priority and decisions.

## Current checkpoint

Delivered foundation: 37e1cf7 on main; Windows handoff: 48bfba5. First hosted run
38800717081 failed before jobs started. A local YAML parser reproduced the
dependency command's unquoted `: ` syntax failure. Corrected to a folded block
scalar and added reviewed hash-locked PyYAML 6.0.3 plus a required parser and
regression case. This follow-up is part of the approved checkpoint validation;
no prior CI success or HA runtime parity is claimed.

Owner authorized commit/push of the reviewed foundation on 2026-10-15, followed
by continued HA-002 work. Earlier uncommitted/unauthorized statements below are
pass-time history, superseded for this checkpoint. Run the exact local gate,
deliver this foundation, and inspect its hosted Windows/Linux results before
claiming CI parity. Live HA/device/credential access remains unauthorized.

## First foundation slice

- [x] Separate private repository and independent local checkout.
- [x] Hash-pinned offline contract import and drift controls.
- [x] Immutable logical 6 by 22 message and strict portable JSON.
- [x] Consume shared portable rejection vectors and success-message fixtures.
- [x] Validate and record this slice before treating it as complete.

Evidence (2026-10-15): CPython 3.12.14 offline gate passed 13 tests, zero
warnings/errors/failures/skips. Includes all 18 shared negative-message cases,
the success fixtures' expected-cell round trips and every logical schema value.
The gate blocks socket operations; import reads authenticated committed Git blobs,
never uncommitted source or network content. Text policy covers LF/UTF-8/no trailing
whitespace and Python syntax. This is not a full linter/type-checker/coverage/HA
runtime/HACS/device pass. No dependencies were installed. Changes remain local and
uncommitted; no new commit/push was authorized for this slice.

Initial file creation hit an external-checkout directory permission boundary;
creating the owned test directory with approved access resolved it. Initial text
check caught the GitHub README's CRLF checkout; authored foundation files were
normalized to LF without changing hash-pinned contract bytes.

## Next slices, in order

1. HA-001 / ENG-001 delivery gate: foundation toolchain/CI is implemented locally;
   review/commit/push only when authorized, then inspect hosted Windows/Linux CI.
   Hosted execution has not run. Actual HACS/manifest metadata and brand assets
   belong with a working setup, not a claim of current installability.
2. HA-002: review/lock the selected HA/test-harness transitive Linux environment,
   then config flow with fake-only validation, endpoint/credential handling,
   bounded asynchronous Local API transport and coordinator lifecycle.
3. SPEC-006 / HA-003: text/error/warning, VBML/template and animation consumers
   of the same pinned vectors; preview and current state remain distinct.
4. HA-003: entities/actions and visualizer/composer; then separately authorized
   live HA/device testing. No physical board is currently available.

Windows gateway BACK-055 and cross-application sync BACK-054/056 are separate.
AI, search, OnAir migration and release distribution remain deferred.

## Toolchain foundation pass — 2026-10-15

- [x] Selected released HA 2026.10.1 and compatible test harness 0.13.372 as the
  future platform baseline, without installing either or claiming a full graph lock.
- [x] Exact CPython 3.14.8 and Ruff 0.17.1; reviewed licenses/distribution pins,
  official Windows archive SHA-256 and two binary Ruff wheel hashes. Private
  bootstrap completed under artifacts/tooling; no system Python/PATH/registry edits.
- [x] Required Ruff lint/format, exact runtime/tool versions, fatal warnings,
  contract/text integrity, nonempty/no-skip/no-expected-failure test gate.
- [x] Read-only, immutable-action Windows/Linux CI uses the same gate. This is
  source/contract evidence only until an authorized push produces a hosted run.
- [x] Seven automation contracts cover wrong versions, commands/timeout bounds,
  result admission, actual blocked socket/DNS attempts, workflow pins and locked
  dependency/bootstrap constraints. All 20 tests passed on pinned Windows Python,
  zero warnings/errors/failures/skips. An isolated source copy with its own empty
  Git metadata passed the same gate using the private interpreter; it had no
  neighboring spec checkout or imported Git history. This is not a cloned-commit
  or Linux runtime pass. Ruff import/format fixes were mechanical and left imported
  contract/generated-value bytes unchanged.
- [x] Bootstrap PowerShell syntax and a one-time pinned PSScriptAnalyzer 1.24.0
  selected-safety-rule check passed. That review reused the Windows checkout's
  verified development analyzer only; HA builds have no cross-checkout dependency.
  Persistent cross-platform PowerShell linting is not part of the current CI gate.

No HA imports/connections, real credentials/devices, dependency graph for HA,
manifest/config flow, native tests, deployment or publication were used. No new
commit/push authorization was given; both repositories' new work remains local.
