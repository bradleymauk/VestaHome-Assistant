# VestaHome Assistant contributor instructions

For a requested cross-product architecture audit, maintainers with access
should start with `docs/MASTER_ARCHITECTURE_AUDIT.md` in the VestaHome parent
checkout. Follow its `docs/CONSOLIDATION_DIRECTIVE.md` for implementation.
Keep internal review evidence and planning in private tracking.
Standalone Assistant contributions follow the instructions here.

Read README.md, docs/DEVELOPMENT.md, docs/ARCHITECTURE.md, and TODO.md before changes.
Repository GitHub Issues own live work/backlog status; TODO.md is an index and
historical evidence archive. Use the one private VestaHome Development Project
as a cross-product view; preserve existing BACK/ENG/HA IDs. Resolve the
repository root with git rev-parse --show-toplevel. Do not commit or push unless
explicitly authorized. Preserve user changes.

- This is independent Python, never a .NET DLL consumer.
- HA frontend use is desktop-only. Do not implement phone/mobile-specific UX or
  run phone/mobile reviews, emulation or viewport tests. Validate desktop window
  resizing and desktop zoom only; the owner must explicitly reopen mobile scope.
- VestaHome/spec is authoritative; contracts/locks/contracts.lock.json pins imported evidence.
  Never edit imported contracts or generated logical values manually.
- Public consumers use logical values, never native character codes.
- Flagship is exactly 6 by 22. Reject overflow, malformed messages, unknown
  values and duplicate JSON members; never silently truncate.
- Keep domain logic independent of Home Assistant and network/persistence code.
- Keep credentials and private messages out of logs, repr and errors.
- Test with fakes/synthetic input only. Do not access real HA, devices, credentials,
  production configuration or logs without explicit integration-test permission.
- DPAPI-backed Windows tests/suites must never run, even with synthetic data.
  Use injected disposable protectors and the explicitly DPAPI-free interop path;
  never bypass this standing prohibition through scripts, direct executables or CI.
- Never access, search for, decrypt or use a locally stored Home Assistant key.
  For separately authorized live work, use only a key the owner explicitly
  supplies for that task; permission for live testing does not waive this rule.
- Use apply_patch for edits; LF, UTF-8 without BOM, four-space Python indentation.
- Preview tooling must use the product's actual UI components. Synthetic seams
  belong only at transport/data boundaries; do not create parallel Library rows,
  dialogs, business models or preview-only feature availability. Local review
  data must remain isolated from HA, physical boards and production data paths.
- Run docs/DEVELOPMENT.md's offline checks after changes. Do not imply those checks prove
  HA runtime integration, packaging, deployment or device parity.
- Use exact .python-version and requirements/requirements-dev.lock through the documented
  bootstrap/gate. Do not bypass lint, formatting, warning or no-skip gates.
- Do not install dependencies or copy community implementation code without a
  reviewed license/provenance and pinned dependency plan.
- BACK/RMAP/HA/SPEC IDs come from VestaHome's backlog; do not renumber them here.
