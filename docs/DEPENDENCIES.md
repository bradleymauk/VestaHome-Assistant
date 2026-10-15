# Reviewed foundation toolchain

Reviewed 2026-10-15. Versions are owned by toolchain.json, .python-version and
requirements-dev.lock; upgrades are reviewed changes, never floating installs.

## Installed developer tools

- CPython 3.14.8, standard GIL build, PSF license. Windows bootstrap downloads
  the official PythonCore x64 ZIP, verifies its SHA-256 against the pinned official
  release-manifest observation, then extracts it under ignored artifacts/tooling.
  Original distribution licenses remain there. No installer, PATH, registry,
  system/site Python or global packages are modified. ensurepip uses bundled pip.
- Ruff 0.17.1, MIT, zero runtime dependencies. Only reviewed Windows x64 and
  Linux x64 wheel hashes are allowed. No source distributions, build hooks or
  implicit dependency resolution. PyPI listed no vulnerability records for this
  release at review time; this is an observation, not an ongoing audit guarantee.
- Foundation tests use standard-library unittest. No test-framework dependency
  graph is needed for this slice.
- PyYAML 6.0.3, MIT, zero runtime dependencies, added after hosted CI exposed a
  workflow syntax error not covered by string checks. Only hash-pinned CPython
  3.14 Windows/Linux x64 wheels are accepted. BaseLoader parses workflow structure
  without arbitrary object construction or YAML 1.1 boolean coercion of `on`.
  PyPI listed no vulnerability records at review time. This parser validates YAML
  syntax/structure, not the complete GitHub Actions expression/action schema.

Sources:

- https://www.python.org/ftp/python/3.14.8/windows-3.14.8.json
- https://docs.python.org/3/license.html
- https://pypi.org/pypi/ruff/0.17.1/json
- https://github.com/astral-sh/ruff/blob/0.17.1/LICENSE
- https://pypi.org/pypi/PyYAML/6.0.3/json

## Selected HA baseline, not yet installed

Home Assistant 2026.10.1 declares Python >=3.14.2 and Apache-2.0.
pytest-homeassistant-custom-component 0.13.372 pins that exact HA release.
Their full transitive platform/test graph is **not** approved, installed or locked
in this foundation requirements file. Before HA-002 imports are added, review
licenses/compatibility, resolve a hash-locked Linux test environment and add actual
HA lifecycle/config-flow tests. Windows domain checks do not establish HA support
on Windows. Do not install HA into the private Windows foundation runtime.

- https://pypi.org/pypi/homeassistant/2026.10.1/json
- https://pypi.org/pypi/pytest-homeassistant-custom-component/0.13.372/json

## Validation boundary

CI selects exact Python from .python-version, installs only hash-locked wheels,
then runs the same offline gate as local development on Windows and Linux x64.
GitHub actions are immutable revision pins; workflow permissions are read-only,
timeouts bounded and superseded runs cancelled. The dependency bootstrap needs
public distribution network access; the validation/test stage blocks socket
operations. This is defense in depth, not a security sandbox for arbitrary code.
No HACS publication or release certification is implied. Workflow execution remains
unverified until an authorized commit/push triggers hosted CI.
