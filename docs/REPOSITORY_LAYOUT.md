# Repository layout and isolated validation lanes

ENG-009 / BACK-040 owns development validation. GitHub Issues retain live task
status; this document describes paths, not a competing backlog.

| Path | Owner and purpose |
| --- | --- |
| `custom_components/vestahome/` | Deployable integration; runtime files remain unchanged by this cleanup. |
| `.github/` | GitHub automation and repository configuration. |
| `contracts/` | Authenticated imported specification/text evidence; never hand-edit generated imports. |
| `contracts/locks/` | Original contract lock files, with unchanged revisions and hashes. |
| `requirements/` | Original dependency inputs and hash-locked installer requirements, unchanged byte for byte. |
| `tests/test_*.py` | Offline foundation suite; existing unittest IDs and stable shard membership are retained. |
| `tests/frontend/` | Dependency-free Node suite and disposable frontend fixtures. |
| `tests/ha/` | Socket-denied, disposable native HA integration suite, Linux only. |
| `tests/ha_frontend/` | Disposable real-HA HTTP/frontend fixtures with their existing loopback restrictions. |
| `tests/ha_browser/` | Browser suite reusing the isolated HTTP installation; private Linux network namespace required. |
| `tests/pytest-ha*.ini` | Separate native/HTTP/browser configurations, with explicit repository pytest root. |
| `tools/` | Existing bootstrap, import, profiling, validation, and code-artifact entry points. |
| `docs/` | User/developer documentation and dated evidence. |

Root toolchain/configuration files stay where their tools discover them, including
`.python-version`, `.node-version`, `toolchain.json`, `pyproject.toml`, and
`pyrightconfig.json`. Root README and GitHub community files remain discoverable.
Do not relocate the integration into a conventional Python `src/` directory.

The foundation runner remains `python -B -W error tools/validate.py`; the frontend
runner remains `python -B -W error tools/validate_frontend.py`. Neither recursively
admits the native HA/browser suites. The Node permission arguments, denied-network
preload, and warning/no-skip checks are unchanged. The native runners explicitly
select their moved suite/config and retain the repository root, existing socket
policies, temporary-directory fences, and required-result checks. Use only the
pinned runtimes and reviewed bootstrap commands in [the developer guide](DEVELOPMENT.md).

The December 9 cleanup updates workflow paths locally but does not run CI,
commit, push, publish, deploy, or restart HA. It does not change product behavior,
authority checks, receipt verification, or recovery. Existing product edits are
preserved. Lock files are moved rather than regenerated; dependency review hashes
continue to authenticate the same bytes. Dated documents have relocated paths
updated without claiming their older test/deployment results qualify this tree.

The initial cleanup checkout predated the separately published reader pages.
The subsequent December 9 local reconciliation preserves the now-present
reader pages and current developer content, moves the guide to
[docs/DEVELOPMENT.md](DEVELOPMENT.md), fixes its relative links, and updates
the overview, documentation index, contributor instructions, and ownership
references. Commands still run from the repository root. No remote files or
Git state were changed by this documentation reconciliation.

## Local cleanup evidence — 2026-12-09

- Moved 262 development files and updated their callers, fixture imports,
  working-root calculations, isolation preloads, commands, and documentation.
  Root regular files reduced from 28 to 11. Only verified-empty old directories
  were removed; generated/user data was not recursively deleted.
- All seven contract locks, seven dependency inputs/locks, and three pytest
  configurations remain byte-identical. Dependency review hashes still pass.
  No specification vector, imported/generated contract, or runtime file was
  edited by this cleanup. Concurrent product edits remain preserved.
- Complete pinned offline foundation: 2,796 tests passed in 400.120 seconds.
  Pre/post discovery IDs match exactly, preserving stable shard membership.
- Complete pinned frontend: 2,286 tests passed, with zero failures,
  cancellations, skips, or todo cases. Denied-network preload and Node
  filesystem permission arguments are retained at their moved paths.
- Ruff lint and format checks passed. Whitespace checks passed. Moved frontend
  relative imports resolve, native fixture namespaces resolve within this repo,
  and a fresh disposable adoption import writes/verifies its unchanged pin.
- Additional cached strict type check failed: 16 errors in
  `custom_components/vestahome/domain/publication.py:25–39`, in
  `PublicationOutcome.from_receipt`. That file, `pyrightconfig.json`, and the
  type-check runner match the pre-cleanup snapshot. This separate product-code
  finding was reported to the main chat, not suppressed or fixed in this scope.
- Native HA/HTTP/browser suites were not executed: their approved Linux
  environment is unavailable in this Windows pass. Static imports/configuration
  checks do not establish native or installed acceptance. No CI was started.

Machine-readable preservation and path evidence, logs, and the before/after
inventory are in the side-chat artifact folder named `assistant-folder-cleanup`.
This is local development-layout evidence, not release qualification or a new
live backlog owner. No commits, pushes, publication, deployment, or HA restart
were performed. Brad authorized the main-chat handoff for integration awareness.
