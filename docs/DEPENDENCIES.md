# Reviewed foundation toolchain

Reviewed 2026-10-15. Versions are owned by toolchain.json, .python-version and
requirements/requirements-dev.lock; upgrades are reviewed changes, never floating installs.

## Runtime inventory for the proposed beta

The [integration manifest](../custom_components/vestahome/manifest.json)
declares no extra pip requirements. The integration still imports the following
packages from its host. The versions below identify the
[isolated Linux test environment](../requirements/requirements-ha-linux.lock).
They do not establish the minimum supported HA release.

| Host package | Test pin | Where it is used |
| --- | --- | --- |
| Home Assistant | 2026.10.1 | Config entries, registries, entities, actions, events, WebSockets and frontend registration |
| aiohttp | 3.14.4 | Board communication and HTTP handlers |
| probatio | 0.13.0 | Setup and request validation |
| cryptography | 50.0.1 | Guided pairing and TLS |

The integration also uses the Python standard library, including SQLite.
The [browser module metadata](../custom_components/vestahome/frontend/package.json)
declares no npm dependencies. The [workspace loader](../custom_components/vestahome/frontend/workspace-loader.js)
loads the revisioned modules from the HA host.

The [development bundle builder](../tools/build_release_bundle.py) selects
committed files under `custom_components/vestahome/` after validation of that
exact commit. Repository documents, contracts, test environments, tools and
dependency locks are outside that selection. Local additions do not enter it
until committed. Check the actual release archive separately.

Check the [registered entry points](../custom_components/vestahome/frontend_setup.py)
as well as the file list. The Library loads the Advanced editor and its VBML
samples. The development bundle also includes `template-client.js` and
`template-panel.js`, although the current Library does not open a Saved
Templates tab.

At [candidate review](https://github.com/bradleymauk/VestaHome-Assistant/issues/7),
compare every selected path and hash with the final archive. Check host imports
against each tested HA version, inspect the frontend entry points and packaged
assets, and reconcile the [notices](LICENSE_AND_NOTICES.md). Record qualified
versions in [Compatibility](COMPATIBILITY.md) after installation testing.

## Installed developer tools

- The isolated Library database candidate uses CPython's bundled/standard-library
  sqlite3 only; no pip package or server is installed. The current Windows runtime
  reports SQLite 3.50.4. Linux/HA runtime evidence remains a separate gate; require
  SQLite with STRICT-table support rather than assuming matching native versions.
  Schema, transaction and backup policy belong in LIBRARY_DESIGN.md. Standard
  sqlite3 is optional in Python distributions: a missing module fails validation,
  never silently installs a substitute.

- CPython 3.14.8, standard GIL build, PSF license. Windows bootstrap downloads
  the official PythonCore x64 ZIP, verifies its SHA-256 against the pinned official
  release-manifest observation, then extracts it under ignored artifacts/tooling.
  Original distribution licenses remain there.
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
The reviewed 152-package test graph and exact Linux artifact lock are separate
from foundation requirements. See HA_TEST_ENVIRONMENT.md and ha-dependencies.json
for license/advisory observations, two explicit source-only exceptions and runtime
isolation. Windows domain checks do not establish HA support on Windows. Do not
install HA into the private Windows foundation runtime.

- https://pypi.org/pypi/homeassistant/2026.10.1/json
- https://pypi.org/pypi/pytest-homeassistant-custom-component/0.13.372/json

## Optional HA lock maintenance

uv 0.13.1 (MIT OR Apache-2.0, no Python runtime dependencies) is approved only
as a metadata resolver, through requirements/requirements-resolver.lock's exact Windows x64
wheel hash. PyPI listed no vulnerability records at review on 2026-10-15.
Resolve for Linux x64/CPython 3.14.8 explicitly, with public PyPI, disabled user
configuration, no managed Python downloads and no source builds. Resolution does
not authorize executing the HA graph; review the selected packages first. This
optional tool is not needed by normal CI or the installed integration.

The resolver's optional packaging 26.3 wheel-tag parser is Apache-2.0 OR BSD-2-Clause,
with no runtime dependencies, pinned to its exact pure-Python wheel hash.

Sources: https://pypi.org/pypi/uv/0.13.1/json
https://pypi.org/pypi/packaging/26.3/json

### Reviewed source-only test dependency exception

The binary-only candidate resolver rejected mock-open 1.4.0, a mandatory exact
dependency of the selected harness. Its sole published sdist is pinned SHA-256
`c3ecb6b8c32a5899a4f5bf4495083b598b520c698bba00e1ce2ace6e9c239100`.
The complete archive inventory, original MIT license, setup.py and setup.cfg were
inspected without executing them. Setup imports setuptools/sys, reads relative
.version/README and discovers src packages. No custom commands/build hooks or
runtime dependencies apply to Python 3.14 (the legacy mock dependency is <3.3 only).
For this exact test dependency only, permit source metadata/wheel preparation with
hash-constrained MIT setuptools 84.0.0. No blanket source-build fallback: all other
HA dependencies must still have usable wheels. Build requirements are hash-locked,
user resolver config/keyrings/proxy environment are excluded and Python downloads
disabled. This is a reviewed dependency exception, not an arbitrary-code sandbox.
Foundation installation remains binary-only with its original strict gate.

https://pypi.org/pypi/mock-open/1.4.0/json
https://pypi.org/pypi/setuptools/84.0.0/json

The next resolver obstruction was upstream HA Bluetooth's PyRIC 0.1.6.3, also
source-only. Pin SHA-256
`b539b01cafebd2406c00097f94525ea0f8ecd1dd92f7731f43eac0ef16c2ccc9`.
Its original LICENSE declares GPLv3-or-later with additional wording retained in
the archive; metadata says GPLv3. This is an upstream HA **test-environment**
dependency, not copied code, a product license conclusion or distribution approval.
Setup.py/setup.cfg and its imported pyric/__init__.py were inspected: standard
setuptools discovery; metadata/constants/exception definitions; an in-process errno
table update, but no device/network operations during that import. Runtime wireless
functions must never be invoked by these tests. Permit metadata/build of this exact
archive with the same pinned backend; no other source exception is approved.
https://pypi.org/pypi/PyRIC/0.1.6.3/json

## Validation boundary

### Optional disposable browser tooling (2026-10-16)

Playwright Python 1.64.0's exact Linux x64 wheel (Apache-2.0, bundled Node and
third-party notices retained) and pyee 14.0.0's pure wheel (original MIT license
inspected) are admitted by requirements/requirements-ha-browser.lock. Their public
version-specific PyPI metadata lists no advisories at review; this is a snapshot,
not a comprehensive vulnerability audit. Playwright requires pyee >=13,<15 and
greenlet >=3.1.1,<4; pyee requires typing-extensions. The existing reviewed base
pins greenlet 3.5.6 and typing-extensions 4.16.0 satisfy those edges. No graph
override, npm install, source build or Windows HA/browser installation is added.

The hash-verified driver wheel's browsers.json selects headless Chromium revision
1248/version 156.0.8078.4. The exact official Chrome-for-Testing headless archive
was streamed/hash-verified and its inventory and LICENSE.headless_shell inspected
without execution: Chromium BSD-style license plus retained third-party notices.
ha-browser-dependencies.json records URL, redirect, size and SHA-256. The bootstrap
checks hash/size before safe extraction and rejects existing install directories.
No automatically downloaded browser, arbitrary installed Chrome, or floating
browser channel is used. Only disposable developer test use is admitted; this is
not approval to redistribute Chromium, Node or their third-party assets in HACS.
No OS packages are automatically installed; missing runner libraries fail clearly.

Sources:
https://pypi.org/pypi/playwright/1.64.0/json
https://pypi.org/pypi/pyee/14.0.0/json
https://raw.githubusercontent.com/microsoft/playwright/v1.64.0/packages/playwright-core/src/server/registry/index.ts
https://playwright.dev/python/docs/browsers

### Additional disposable Firefox review (2026-10-16)

The existing Playwright 1.64.0 release registry selects Firefox revision 1555,
version 157.0, with the Ubuntu 24.04 x64 archive. Its official CDN download was
inspected without extraction or execution on Windows: 116,377,639 bytes, SHA-256
`564f74fa3c46cb83c6252145cf1569c95236c8c404d6a5a80cc736cf32265f0c`.
The archive contains 54 entries, 324,481,842 expanded bytes and no symlinks.
application.ini identifies Firefox 157.0/build 20261002045259. This admits
only isolated CI test use, not copying implementation or browser/codec
redistribution in the HACS product. There is no Python/npm dependency change.

ha-browser-dependencies.json records exact source, artifact, redirect and license
locations. Both browsers must pass archive hash/size and safe-root/expansion/
duplicate-path validation before use. The original Chromium pin remains unchanged.
The Ubuntu Firefox library list in the pinned nativeDeps.ts was reviewed; only
runner-provided libraries are used. No apt/system package installation or fallback
browser download is admitted. Missing libraries must fail the isolated job.
Runtime version equality is checked before browser tests. No Linux/browser is
installed on the developer's Windows machine; the ignored review ZIP is inert.

Sources:
https://raw.githubusercontent.com/microsoft/playwright/v1.64.0/packages/playwright-core/browsers.json
https://raw.githubusercontent.com/microsoft/playwright/v1.64.0/packages/playwright-core/src/server/registry/index.ts
https://raw.githubusercontent.com/microsoft/playwright/v1.64.0/packages/playwright-core/src/server/registry/nativeDeps.ts
https://www.mozilla.org/MPL/2.0/

### Optional disposable HA frontend assets baseline (2026-10-16)

The official HA 2026.10.1 frontend manifest selects
`home-assistant-frontend==20260930.3`. Its public PyPI metadata declares
Apache-2.0, no Python dependencies and no listed vulnerability records at review.
`requirements/requirements-ha-frontend.lock` admits only the exact 110,733,872-byte pure-Python
wheel, SHA-256 `700acb1eda07b03cf104e037310575c4626ed4ba56868a80f56851d661bf1c1e`.
`ha-frontend-dependency.json` records provenance and review observations. The
sdist is not admitted.

The optional installer requires the existing reviewed Linux environment, checks
the base and supplementary review, and uses hash-required binary-only/no-deps
installation with no user config/keyring or managed Python downloads. It does not
install on Windows, touch a real HA install or start a server. The existing
152-package graph and socket-free gate remain unchanged; CI executes them before
this supplementary install. See HA_TEST_ENVIRONMENT.md for the separate HTTP gate.

Sources:
https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/frontend/manifest.json
https://pypi.org/pypi/home-assistant-frontend/20260930.3/json

### Dependency-free frontend tooling (2026-10-16)

Exact Node 24.19.0 is pinned in `.node-version` for JS syntax/built-in tests only.
No npm dependencies, framework, bundler, vendored third-party JS, lock resolver
or Node runtime is included in the HA product. The existing local Codex runtime already supplies that exact
release; no system installation or PATH change was made. CI uses official
actions/setup-node at immutable revision 249970729cb0ef3589644e2896645e5dc5ba9c38
(MIT) with automatic package-manager caching disabled, and reads `.node-version`.
Tool download is an explicit CI bootstrap; frontend tests make no network calls.
This extends validation tooling only, not manifest requirements or the reviewed
Python dependency graph. See FRONTEND.md for the permission/guard boundary.

Sources: https://github.com/nodejs/node/blob/v24.19.0/LICENSE
https://github.com/actions/setup-node/tree/249970729cb0ef3589644e2896645e5dc5ba9c38

CI selects exact Python from .python-version, installs only hash-locked wheels,
then runs the same offline gate as local development on Windows and Linux x64.
GitHub actions are immutable revision pins; workflow permissions are read-only,
timeouts bounded and superseded runs cancelled. The dependency bootstrap needs
public distribution network access; the validation/test stage blocks socket
operations. This is defense in depth, not a security sandbox for arbitrary code.
No HACS publication or release certification is implied. Workflow execution remains
unverified until an authorized commit/push triggers hosted CI.
