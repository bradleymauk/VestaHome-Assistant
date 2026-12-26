# Isolated Linux Home Assistant test environment

Actual connected-SQL calendar read coverage is in the offline
tests/test_connected_calendar_reads.py: real role/settings/mutation/SQLite/read
owners prove Note and Flagship privacy and attribution, late-binding refusal,
and independent corrupt-ledger isolation. The registered native calendar
service fixtures cover the separate Linux runtime. Combined native registration/SQL,
user permissions/HTTP and disabled/recreated target acceptance remain open.

Registered-calendar continuation: tests/ha/test_native_calendar_service.py has
four authored service-dispatch cases using the real registered HA entity,
connected authority and retained read/projection path. Only schedule snapshot
and target discovery are synthetic. These cover privacy/target/terminal rows,
registry rename, half-open ranges, actual-zone DST policy, oversized ranges and
read-only feature refusal. Source/lint/format checks are not Linux execution;
actual connected ScheduleStore SQL/permissions/HTTP/disabled/recreated entity
acceptance remain separate. Parent HA_CALENDAR_DOC_CONTRACTS report owns evidence.

The registry continuation in tests/ha/test_activity_sources.py adds four authored
physical/Playground cases for renamed-then-disabled Activity sources and refused
platform unload preserving the runtime owner/state. Pinned source checks pass;
these are NOT collected/executed on Windows. The parent HA_STOP_DEPLOYMENT_REGISTRY
report separates installed readiness from this remaining Linux qualification.

The decision in [#16](https://github.com/bradleymauk/VestaHome-Assistant/issues/16)
keeps production in HA Core with the existing integration installation,
updates, authorization, SQLite ownership and backup lifecycle. Keep the
worker as a fault-injection fixture. Reconsider only for repeatable Core-wide
stalls or a hard containment requirement. Require a supported supervisor and
rollback, bounded authenticated communication, permission rechecks, single
ownership of claims and receipts, and zero-resend recovery before any cutover.

BACK-145's tests/ha_frontend/test_worker_isolation.py uses this same real HA
HTTP/WebSocket fixture with a test-only async adapter waiting on an isolated
synthetic child. A separate thread owns client/deadline clocks. Non-yielding,
locked-store and pre/post-claim exits must leave HA responsive; claims remain
absent or exactly uncertain as appropriate. Child paths require the owned
artifacts/ha-frontend-tests root and explicit disposable marker; child networking
is denied. Windows offline tests prove path rejection and single-original recovery,
not native HA isolation. No production worker/service or permission change is made.
Qualification 45644840191 at source e5edafd passes all 24 jobs: 319 native HA
tests and 11 actual HTTP tests, including the four worker faults. This establishes
the disposable adapter proof, not production containment, packaged supervision or
installed-device failure isolation.

HA frontend validation is desktop-only. Browser cases use desktop widths 1280
and 800, retaining every interaction/assertion and engine partition. Do not add
phone/mobile viewport tests or emulation without the owner's explicit resumption.
Browser modules collect all failures within their existing job and per-test
deadlines rather than stopping at the first assertion. No cases are skipped and
the existing no-skip runner still determines success.

HA-002 uses the released HA and harness pins from toolchain.json on exact
CPython .python-version, Linux x64. It does not access the user's running HA,
configuration, credentials, devices or network. GitHub's disposable Ubuntu runner
is the execution environment; WSL was not installed or changed.

The Windows foundation transport controls in test_guided_gateway_observation,
test_guided_gateway_stream and test_guided_gateway_frames use synthetic peers,
SSL-operation seams, memory BIOs and controlled cancellation barriers only.
They cover same-socket observation/ACK routing, terminal bypass, bounded command
admission, quiet idle input, TLS output ordering, single raw receive ownership,
complete frame serialization and actual close drainage. Socket audit denial and
fatal-warning/no-skip rules remain enabled. They do not use real certificates,
native TLS negotiation, HA authentication, installed pinned routing or physical
devices; those acceptance boundaries remain separate from offline results.

## Installed owner HA access

Use the HA API, the authorized Samba configuration share, or the Codex in-app
browser for owner-instance work. Firefox is excluded from owner-instance
deployment and verification. Keep the repository's existing restriction on
stored HA credentials. The browser route uses an authorized administrator
session, and the API route requires a key explicitly supplied for that task.
If those live routes cannot establish administrator readiness, preserve the
installed component while the owner restores an authorized route.

Every owner-instance HA deployment includes a VestaHome Assistant debug logging
check after installation and any required restart. In the Codex in-app browser,
open the VestaHome Assistant integration and enable debug logging if needed.
Verify the integration shows **Debug logging enabled**, record that result with
the deployment evidence, and leave logging enabled. If the live route is
unavailable, record the logging check as pending.

## Reproducible setup and execution

BACK-148's tests/ha/test_board_room_lifecycle.py uses the real device/entity/Area
registries and HA's target resolver with diagnostic entities explicitly included.
Physical entity platforms and Playground's native Activity source are product
fixtures; synthetic future registry entities also test device linkage. The cases
assign/move/clear device rooms,
rename a room and preserve entity-level overrides. They require the supported
Linux harness below. The Windows foundation packet
tests/test_board_room_lifecycle.py checks the actual NativeBoards adapter over
disposable registry boundaries, including stale/deleted room and device guards;
it does not execute HA's entity inheritance engine. Repository Issues track execution.

`tests/ha/test_activity_sources.py` checks real physical/Playground Activity sensor
registration, native device target expansion, owner entity renames and the raw
event association. It requires the same isolated Linux harness; Windows foundation
tests cover the adapter and lifecycle boundaries, not native Recorder execution.

`tests/ha/test_native_features.py` includes status/calendar registration, native
administrator/service/script admission, response variables, causal suppression,
lost-reply original lookup and Activity-independent device triggers. The additional
2026-11-26 fixtures cover Quiet Hours/conflict refusal, cancellation context cleanup,
entry unload during source admission, trigger target/kind filtering and detachment,
and native calendar late-result/privacy boundaries. They execute in the required
Linux lane, never in the Windows foundation gate. Calendar method fixtures retain
their synthetic projection seam; separate registered-calendar cases compose real
service/entity permissions, privacy/DST/range rejection and disposable SQL reads.
The 8591f84 main candidate passed all 364 native and 11 separate HTTP cases in
Validation 45861874193, including Stop foreign/uncertain/rollback/cancellation
and registry lifecycle cases. A further real automation regression attaches the
device trigger through HA's automation component, checks target/type filtering,
recording-off execution and causal parent, then detaches it on turn-off. Its exact
current Linux result remains required; lint or source presence is not execution.
These isolated results do not establish final installed or physical acceptance.
The parent BACK-139 owns the remaining native
packet and installed Playground checklist; see its requirement mapping in
docs/requirements/native-home-assistant.md. Reuse this isolated Linux environment,
never the owner's live HA, credentials or physical boards, for those native tests.

`tests/ha/test_native_stop.py` includes eleven native service cases: active stop, no run,
retained terminal, uncertain, foreign ownership, viewer refusal and precommit HA
administrator demotion, lost postcommit replies, late admin demotion and single/
repeated cancellation of the actual service task while a committed reply is held.
Target discovery is synthetic; connected authority,
SQLite transactions, RotationRuns, ConnectedRotationHost, HA services/auth and
CommitFence are actual owners. Fixtures use only the admitted temporary HA config
root, seed immutable blank definitions through validated run commands, and never
start provider dispatch. Worker barriers always release/drain before cleanup.
These cases are authored/lint checked, NOT executed on Windows. They do not
qualify production target discovery or native postclaim/lost-Stop-reply outcomes. The
separate offline regression reproduces/fixes terminal Stop reporting stopped
instead of idle; it cannot establish this native service composition.
Additional offline SQL fault tests reproduce late authority/result errors and
early gate release on cancellation, then require uncertain outcomes and retained
pre/postclaim drainage. Offline proofs are distinct from this native execution.

`tests/ha/test_publish_actions.py` includes script-only registry/rename/selection
checks and a native Script integration case whose held sequence outlives the
accepted `script.turn_on` call while retaining action-origin context. Foundation
tests use synthetic service boundaries; they do not substitute for this Linux
case or installed acceptance. No migration scan or live script execution is
required for the owner's unassigned configuration.

The Playground native fixture uses a synthetic `script.turn_on` service, asserts
publication acknowledgment before start and checks the nested `variables`
identity payload. Refresh must not invoke it again. This fixture correction was
source/lint checked on Windows; execution still requires the supported Linux
harness below and is not part of the passing offline foundation count.

On a fresh Linux x64 checkout with the pinned Python:

```sh
python -m pip --isolated --disable-pip-version-check --no-cache-dir install --require-hashes --only-binary=:all: --no-deps -r requirements/requirements-resolver.lock
python -B -W error tools/bootstrap_ha.py
artifacts/ha-env/bin/python -B -W error tools/run_ha_tests.py
```

The installer refuses Windows, a wrong runtime/tool version, changed review/hash
records, advisories in the reviewed snapshot, or an existing environment directory.
It creates a fresh unseeded private venv, installs exact artifact hashes and checks
dependency compatibility. It never starts a server or accepts setup input.
Build subprocesses get a minimal environment and private HOME/cache. No global
environment, registry, system Python or HA settings are changed. CI permissions
remain read-only; installation and test steps have bounded deadlines.

## Native device routing and calendar selection

Use the bootstrapped Linux environment above for a focused offline run.

```sh
artifacts/ha-env/bin/python -B -W error tools/run_ha_tests.py --native-targets
```

The selection requires the sibling trigger and registry naming cases by exact
pytest node ID. It also runs the registered calendar service and room lifecycle
modules. It retains the full runner's pinned environment, network denial,
disposable storage, fatal warnings and no-skip checks.

- With both Playground Activity feeds disabled, each synthetic publication or
  Rotation start must reach only the matching target and event callback, both
  before and after entry reload. Retained Activity must trigger no automation.
- Rename each virtual device and each simulated physical product with assigned
  rooms. Verify identities and rooms survive, the primary entry title respects
  aliases and the explicit Note calendar override survives reload.

The Windows foundation gate checks that the selectors resolve to authored
tests. Record the Linux run separately. This selection covers neither installed
clients nor physical devices and does not replace the full native suite.

## Native attribution lifecycle selection (BACK-078)

After the existing reviewed Linux environment has been bootstrapped, run:

```sh
artifacts/ha-env/bin/python -B -W error tools/run_ha_tests.py --native-attribution
```

This selects only tests/ha/test_native_attribution.py; the default command still
runs all tests/ha. The selector does not install anything, accept paths or forward
pytest flags. Exact Linux/Python/dependency admission, fatal warnings, no-skip
results, private temporary directories, denied external sockets/DNS and denied
file logging are unchanged. No new dependency or runtime pin is introduced.

The eleven authored cases use actual HA 2026.10.1 users, flow/config-entry
managers, reload/removal callbacks, device registry, admin command dispatch and
the HA executor over temporary product stores. Provider reads return synthetic
logical boards; publication, enablement and reachability probes are tripwires.
Coverage includes physical/virtual create, absent/nonadmin/forged flow actors,
serialized entry receipts, reload and Library-worker reopening, reconfigure/reauth,
post-registry removal plus future-schedule cleanup, failed metadata projection,
original-actor recovery by another administrator and corrupt-store reload refusal.

Trusted HTTP request context and memory WebSocket clients are synthetic transport
boundaries. This does not exercise real HTTP authentication/login, a whole HA
process/config-store restart, a browser or an installed owner deployment. Reopening
the private worker is not evidence of HA native persistence across power loss.
Execution requires the supported Linux host; Windows source/policy/foundation
checks must never be reported as these eleven HA cases passing. No WSL, system
packages, live HA instance or credential provisioning is authorized by selection.

Native fixture API review, 2026-10-26:

- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/auth/__init__.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/config_entries.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/http.py

## Focused GitHub Actions dispatch

The existing validation.yml workflow accepts the boolean manual input
`native_attribution=true`. This selects the same pinned Ubuntu/Python/HA
bootstrap and the eleven-case runner above, and omits the unrelated foundation,
frontend, HTTP and browser lanes for that manual run. Default push/PR/manual
validation retains all existing gates. The focused result is not a full CI pass.
Permissions remain contents:read; Actions and dependency/artifact pins are unchanged.
The concurrency key separates focused and ordinary runs of the same ref.

The selected ref must already contain the committed harness and workflow input.
The workflow itself already exists on the default branch, so a published isolated
validation branch can be selected without changing main. Publishing local commits
requires the repository owner's explicit push authorization; neither preparing
this input nor committing it publishes source or starts a runner.

```sh
gh workflow run validation.yml --repo bradleymauk/VestaHome-Assistant --ref codex/back078-native-attribution -f native_attribution=true
```

Use that command only after the named ref exists and run authorization is current.
The Ubuntu runner installs the existing reviewed test graph; it does not touch the
developer laptop's OS or any configured Home Assistant instance.

## Dependency admission

requirements/requirements-ha.in defines exact HA/harness and source-exception versions.
The optional pinned uv resolver produces an ignored candidate for explicit review;
it does not rewrite the installed environment. tools/review_ha_lock.py verifies
candidate hashes against version-specific public PyPI metadata, selects only
CPython 3.14/Linux-compatible artifacts and records license declarations/advisory
observations in ha-dependencies.json. requirements/requirements-ha-linux.lock admits one exact
artifact per package, with its complete reviewed graph. The snapshot contains
license declarations for all 152 packages and no PyPI advisory records at retrieval
on 2026-10-15. Metadata is not a comprehensive security audit or legal opinion.

Two mandatory upstream test-environment dependencies are source-only: mock-open
1.4.0 and PyRIC 0.1.6.3. Original licenses, source/build metadata and imported setup
code were inspected; exact source hashes and the single constrained build backend
are documented in DEPENDENCIES.md. All other packages remain binary-only. The
foundation gate/install policy was not relaxed. No source is copied into product
code; this test graph is not a runtime redistribution/package license approval.
GPL/LGPL/MPL/Artistic declarations among upstream HA dependencies remain recorded,
not relabeled as permissive or erased. Future redistribution needs its own review.

uv's required build-dependency-hash feature is experimental in the pinned version;
its warning remains visible. This is not a warning-free tool-bootstrap claim.
The application tests themselves use fatal warnings, strict configuration/markers
and no skipped/expected-failure tests. No dependency override or assertion is used
to bypass an incompatible graph.

HA 2026.10.1's HomeAssistantApplication subclass produces the known aiohttp
DeprecationWarning during harness import. The runner and pytest configuration
exempt only its exact message, DeprecationWarning category and http.server module;
the runtime guard rejects other HA versions until this exception is re-reviewed.
A local regression proves unrelated warnings remain fatal. This upstream-only
exception does not suppress warnings in VestaHome code.
The next measured import failure is backoff 2.2.1's use of
asyncio.iscoroutinefunction on Python 3.14. Its exact removal-warning message and
backoff._decorator/_async modules receive the same category-scoped exception; a backoff
version change requires re-review. No broad Python/asyncio deprecation filter is
used. Both exceptions are covered by the unrelated-warning failure regression.
The pinned wheel was inspected after the next trace reached _async: every use of
this deprecated API in that release is confined to these two modules. No other
backoff/Python module is included by the filter.

## Separate disposable browser gate

The required browser fixture runs the same cases under exact reviewed Chromium
and Firefox binaries. Every case owns a fresh context and synthetic HA installation;
neither engine is an optional/skipped lane. Existing dependency pins and namespace/
origin policies are shared. Firefox's Ubuntu archive and embedded notices are
reviewed in DEPENDENCIES.md; system libraries are not installed automatically.
This two-engine matrix is not Safari/WebKit, native mobile IME or screen-reader
speech evidence. TODO.md records actual passing runs rather than authored scope.

Browser output names each case and stops on the first failure with a short
traceback. This prevents repeated failing waits from exhausting the job before
diagnostics print. A successful run still requires every collected case; fatal
warnings, no-skip checks, the 90-second per-case limit and job limit are unchanged.

After the unchanged socket-free and HTTP gates, tools/bootstrap_ha_browser.py
installs the supplementary reviewed driver wheels and verifies/extracts the
matching browser archive. This explicit download stage is network-enabled; tests
are not. CI then creates a new Linux network namespace, enables only its loopback
interface, drops back to the unprivileged runner account and starts
tools/run_ha_browser_tests.py with a minimal environment/private HOME. The runner
refuses root or any network interface other than lo. Python's owned-listener audit
remains enabled, but cannot alone constrain Node/Chromium children; the namespace
removes their LAN/Internet access. Browser HTTP/WS routing additionally rejects
anything outside the exact disposable HA origin. No developer-machine networking,
WSL, production HA/profile/configuration or locally stored key is accessed.

Playwright communicates over pipes and launches only the reviewed headless
executable. Each test gets a nonpersistent context/profile and synthetic auth in
HA's in-memory __tokenCache, not a real login or saved-token read. Browser/context,
driver and HA transports are closed by their respective fixture owners. The same
single installation fixture serves both HTTP and browser suites. The previously
documented upstream closed-heartbeat disposal applies only to captured already-
closed test connections after transport drain; no production dependency is patched.

The shared fixture loads the real persistent_notification, labs and brands core
components used by HA shell startup, rather than stubbing their WebSocket commands.
It promotes only its synthetic memory-backed HTTP configuration trial before
navigation, so HA's pending-configuration dialog does not obstruct normal clicks.
The dashboard case explicitly creates a named storage dashboard and module resource
through authenticated HA commands; it never edits a user's dashboard.

The shared installation fixture admits an optional module-scoped synthetic theme
dictionary (empty by default). Theme-selection browser cases supply only their
own named light/dark palettes through actual HA frontend config validation, then
invoke authenticated `frontend.set_theme` and inspect `frontend/get_themes` and
rendered colors. No installed user theme, local profile or HA key is read.
The existing single HA/browser cleanup owners and network policies are unchanged.
Profile cases interact with the installed HA picker/radio controls and let HA
persist only the synthetic user's theme preference in disposable storage/context.
They never open a developer browser profile or read a locally stored HA key.
Theme service schema and update-event behavior were reviewed against the pinned
HA 2026.10.1 source on 2026-10-16:
https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/frontend/__init__.py
Profile selectors and preference handling were reviewed at frontend 20260930.3:
https://raw.githubusercontent.com/home-assistant/frontend/20260930.3/src/panels/profile/ha-pick-theme-row.ts
https://raw.githubusercontent.com/home-assistant/frontend/20260930.3/src/components/ha-theme-settings.ts
https://raw.githubusercontent.com/home-assistant/frontend/20260930.3/src/components/ha-theme-picker.ts
https://raw.githubusercontent.com/home-assistant/frontend/20260930.3/src/state/themes-mixin.ts
Profile navigation waits for observed local and server theme-preference agreement;
the real HA UI saves asynchronously. Synthetic paste constructs real ClipboardEvent
objects with both Chromium's DataTransfer and Gecko's dataType/data initializer
fields, asserting the received event payload before dispatch. The actual native
clipboard is never opened. Gecko's constructor behavior was reviewed here and
is additionally required by the pinned Firefox runtime assertions:
https://raw.githubusercontent.com/mozilla/gecko-dev/master/dom/events/ClipboardEvent.cpp

Chromium's own sandbox is explicitly disabled for this disposable trusted-code
CI harness; namespace plus origin routing are not a general filesystem/OS sandbox
for malicious pages. No traces, HAR, saved profiles or real content are collected.
The first browser gate covers actual installed HA/workspace and dashboard custom
elements, desktop/390px bounds, direct typing, undo/redo, explicit fake send with
unchanged observed Current, and Compose navigation. This is Chromium automation,
not native mobile keyboard/IME, screen-reader, multi-browser or hardware evidence.

## Runtime test isolation

Frontend registration tests use HA's actual HTTP application/router, CORS setup
and panel registry without binding or starting a server. Synthetic requests
resolve package module paths and denied paths in memory; the actual get_panels
command verifies administrator visibility. This is registration/handler evidence,
not full HA frontend installation or browser transport evidence. The reviewed
base runtime dependency graph does not include HA's frontend asset package. The
supplementary HTTP gate below admits that separately reviewed wheel. The separate
browser runner above adds reviewed driver/browser pins and isolation, not an
exception to the original runner's network guard. Never retrieve locally stored or
encrypted HA keys; live work needs separate authorization and an owner-supplied
key for that task.

## Separate disposable HTTP/frontend gate

After the original socket-free gate passes, the optional reviewed asset install
and separate gate run on the same disposable Linux runner:

```sh
python -B -W error tools/bootstrap_ha_frontend.py
artifacts/ha-env/bin/python -B -W error tools/run_ha_frontend_tests.py
```

This separate process loads actual HA frontend dependencies and serves HA's
installed assets plus VestaHome's package modules over real HTTP/WebSocket.
Tests use a unique config directory beneath `artifacts/ha-frontend-tests`,
memory-backed HA storage, generated synthetic-user authentication and fake board
reads. Source-IP discovery is replaced with numeric loopback; there is no LAN
probe, production configuration, real key or device access. Because HA's public
config rejects port zero, a test-only server factory substitutes zero after schema validation and
asserts numeric loopback/no Supervisor socket. The actual HA server still binds,
serves and shuts down normally; the audit rejects any nonzero bind, including a
fallback to HA's default port. No reserve/close/rebind race is introduced. No
browser executable is installed or launched by this gate. Serving HTML/modules is not proof of JS
execution, screen rendering, HACS installation, real IME or physical delivery.

Its independent audit policy admits IPv4 TCP creation, binding only numeric
127.0.0.1 port zero, and connections only to ports actually bound by a socket
owned by this process. It rejects pre-existing loopback services (including HA),
LAN/Internet/IPv6, hostname DNS, datagrams and Unix service connections.
Python 3.14 asyncio `writelines` path uses `sendmsg` for TCP scatter/gather, not
just datagrams. Addressless `sendmsg` is admitted only on connected IPv4 TCP
streams whose numeric loopback endpoint is a currently owned listener. Other
sendmsg/addressed/ancillary-service traffic remains denied. The child-process
policy regression exercises both directions of real TCP scatter/gather on Linux;
the raw HTTP probe additionally verifies actual status bytes reach the client.
The asyncio Unix self-pipe remains allowed. This is regression-tested defense in
depth for reviewed tests, not an OS sandbox. The original `run_ha_tests.py`
deny-all-network policy is not changed. Shared result admission still rejects
empty/skipped/expected-failure runs and file logging, with fatal warnings except
the exact reviewed upstream exceptions. HA shutdown and fixture cleanup must
release the server/tasks; no lingering-resource allowance is added.
The HTTP-only test directory overrides the upstream harness's automatic
`disable_http_server` fixture so real HA bind/start/stop execute under that audit.
The original suite retains both its upstream server stub and deny-all policy.

Actual HTTP initialization in HA 2026.10.1 writes the legacy `app["hass"]` alias
alongside its AppKey. With aiohttp 3.14.4 this emits NotAppKeyWarning. Only the
exact two-line AppKey recommendation, that category, and `http.server` module
are exempted in this separate gate's runner/pytest config. The base socket-free
gate is unchanged. A foundation regression proves unrelated warnings and the
same warning in product code remain fatal; baseline upgrades require re-review.
Actual requests additionally reach HA's string Request-key compatibility writes
in `http.auth`/`http.const`. Only their exact two-line RequestKey recommendation
and NotAppKeyWarning category are exempted in this gate; source was reviewed at
the same pins and the regression also covers these messages. Rejected-auth tests
replace only HA's `http.ban.gethostbyaddr` label lookup with a synthetic result;
authentication still executes, and real reverse DNS remains forbidden.

### Pinned upstream closed-heartbeat defect

aiohttp 3.14.4's `_on_data_received`/`_flush_heartbeat_reset` do not check whether
the WebSocket is closed before scheduling a new heartbeat. A late close-frame
callback after HA rejects authentication can therefore rearm a timer after
`_set_closed` already cancelled it. A required isolated regression reproduces
this without HA or sockets and disposes its own response. The invalid-auth wire
test captures only its actual server response, requires it to be closed, verifies
any heartbeat handle belongs to that exact response, then invokes its heartbeat
disposer after server shutdown and transport drain, when no late close frame can
rearm it again. No arbitrary loop handle/task is cancelled, no open-socket
allowance is added, and the strict remaining-timer gate remains enabled. The production
integration does not patch aiohttp. This narrowly documented test cleanup does
not certify unmodified upstream lifecycle behavior; baseline upgrade/fix review
must precede a claim that this upstream defect is resolved.

Source reviewed at the exact baseline:
https://raw.githubusercontent.com/aio-libs/aiohttp/v3.14.4/aiohttp/web_ws.py

Re-review on 2026-10-16: latest released aiohttp 3.14.5 has the identical
`web_ws.py` Git blob `50e944d31e0f70ff7b3c5661b2dd57cd67742663` as 3.14.4.
The release comparison contains no server WebSocket source change. Unreleased
master commit `a53d03aa8054eb7cebce91d3a3c406a97e241e43` also lacks a closed-state
guard in the data/reset callbacks. This is source evidence, not execution of a
candidate release. HA 2026.10.1 itself pins `aiohttp==3.14.4`; overriding it with
3.14.5 would violate the reviewed graph without fixing this defect. Retain the
current lock and narrow fixture disposal; do not monkey-patch HA/aiohttp or
disable heartbeats in production as a workaround.

Required characterization checks distinguish the late-data defect from normal
close cancellation of both an existing timer and queued reset. They also cover
disabled-heartbeat behavior, exact response-owned callback identity and repeated
disposal. They use no sockets or elapsed-time threshold; yielding one event-loop
turn executes the queued callback. This is passing-baseline characterization, not
a regression asserting the desired fixed behavior: when reviewing a real fix,
replace the late-data expectation with no rearmed handle, remove fixture disposal
only after the invalid-auth wire test passes without it, then rerun strict HTTP,
HA lifecycle and both browser suites. Keep dependency/license/hash/HA compatibility
review separate from test admission; none is waived by a patch-version label.

Official review evidence:
https://github.com/aio-libs/aiohttp/releases/tag/v3.14.5
https://github.com/aio-libs/aiohttp/compare/v3.14.4...v3.14.5
https://github.com/aio-libs/aiohttp/blob/a53d03aa8054eb7cebce91d3a3c406a97e241e43/aiohttp/web_ws.py
https://github.com/home-assistant/core/blob/2026.10.1/pyproject.toml

Python TCP scatter/gather source reviewed at the exact runtime:
https://raw.githubusercontent.com/python/cpython/v3.14.8/Lib/asyncio/selector_events.py
https://raw.githubusercontent.com/python/cpython/v3.14.8/Modules/socketmodule.c

The runner verifies all installed versions before importing HA/pytest. Every test
uses the harness's temporary config fixture and memory-backed storage; application
file logging is blocked before creation (pytest's null-device sink is allowed).
Internet socket creation, DNS, bind/connect/send operations and external Unix
service access are denied. A private Unix socketpair for asyncio's self-pipe is
the sole creation exception. These controls are regression-tested defense in
depth for reviewed test code, not an OS security sandbox for arbitrary packages.

The first actual HA checks cover version admission, temporary config ownership,
memory-backed storage, event-handler detachment, network denial and logging denial.
They establish fixture health, not physical-device behavior or deployment.
The next HA-002 tests exercise the actual HA flow manager with synthetic validators,
fake HTTP streams/statuses, deadline/cancellation and private-session release,
entry load/error/unload, duplicate and concurrent endpoint admission, failed setup
and retry. Happy-path flow tests stub entry setup separately; entry-hook tests
exercise read/load/unload directly. No test starts a server, opens an external
socket or supplies real keys. Repository Issues track execution. Authoring a
test is not evidence of a hosted Linux pass. Pairing, sync, entities, ongoing
reauthentication and deployment still need subsequent implementation. Coordinator
tests now use real HA entry setup/unload and deterministic harness timer advancement,
not wall-clock waits or a real server. They cover listener-driven polling, disabled
polling with manual reads, batching, stale/recovery/unchanged notifications, safe
auth/protocol/connection failures, active-read drain and cancellation-resistant late
responses. Entry setup cancellation is a real task cancellation, not just an
exception injected into an otherwise uncancelled parent task. TODO.md distinguishes
authored/local coverage from hosted execution evidence.

Connection-edit tests use the actual HA reconfigure/reauth flow manager, synthetic
keys and fake read verification. They cover password-field redaction, normalized
data updates without duplicate entries, optional key retention, required reauth
key, failed/cancelled/abandoned verification, before/after duplicate checks,
concurrent edits and real entry reload with old-coordinator shutdown. Reload
scheduling assertions and an actual isolated reload test are separate; no live
network or production persistence is involved.

## Native integration delivery qualification — 2026-11-26

Candidate 1a61cf4 passes 363 native Linux cases and 11 separate HTTP cases in
GitHub Validation run 45860732772. This includes registered calendar service over
real disposable schedule SQL, privacy/digest refusal, real user demotion, Stop
pre/postclaim faults and cancellation, unload/reload and retired metadata reads.
Fixture discovery/seed seams remain explicit; this does not establish installed
hardware, all manual flows or public release acceptance.

Calendar's HTTP dependency registers actual native services/routes in the
socket-denied HA lane. Only HomeAssistantHTTP._async_create_server is replaced
with a synthetic server; no socket allowance, fake calendar platform or real HA
connection is introduced. The separate HTTP lane retains actual private-loopback
transport. Native pytest uses the same two exact pinned HA 2026.10.1 aiohttp
AppKey/RequestKey compatibility warning scopes already reviewed for that lane;
product warnings and all other warnings remain fatal. The environment lock still
requires re-review on any baseline upgrade. Existing subscriber capacity and
History tests remain unchanged: passive metadata does not count as a content view.
