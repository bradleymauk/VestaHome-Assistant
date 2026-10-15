# Python foundation and boundaries

The product is VestaHome Assistant. The HA domain is `vestahome`, not
`vestaboard`, to avoid colliding with the existing community integration. There is
no prior manifest/config-entry identity to migrate. The first manual config flow
uses this domain. Sources checked 2026-10-15:

- https://developers.home-assistant.io/docs/creating_integration_file_structure/
- https://developers.home-assistant.io/docs/creating_integration_manifest/
- https://www.hacs.xyz/docs/publish/integration/
- https://github.com/natekspencer/ha-vestaboard

HACS requires one integration under custom_components with all runtime files
inside its directory. The proposed layout follows that boundary, but does not
claim readiness: initial manifest, config flow and read-only setup hooks now exist;
listener-driven refresh, reauthentication and connection editing exist; entities,
actions and brand assets do not.
The community integration was inspected as a structural reference only. No code
was copied, imported or executed; executable reuse still requires pinned source,
license/dependency review and recorded hashes under BACK-001.

## Ownership

- `custom_components/vestahome/domain/` owns UI/network-independent logical
  messages and portable serialization. It imports no Home Assistant APIs.
- Future HA config flow, coordinator, entities/actions and storage adapters own
  platform lifecycle and I/O. They must not ask users for native character codes.
- `contracts/` is an immutable subset of a reviewed VestaHome spec revision.
  Original source remains authoritative; a mismatch fails the offline check.
- `tools/import_contracts.py` explicitly imports committed blobs, authenticates
  all inputs before writing, and derives the runtime vocabulary from the logical
  message schema. Runtime does not open a neighboring repository or contract file.
- The domain message is immutable, defensively copied and always complete.
  Heart/Filled names remain valid in the portable vocabulary. Physical Flagship
  compatibility is a later provider boundary, not inferred from this serializer.

Portable parsing rejects duplicate/extra/missing/wrong-case properties, numeric
or padded logical values, non-integer metadata and wrong geometry. Failures have
a stable local validation code and safe text, never input payloads. The local
parser has a 128-Ki-character input guard as defense in depth, not a new shared
wire limit. This must be reconciled with consuming sync/transport budgets later.

Python foundation checks run without Home Assistant. The selected released HA
baseline is 2026.10.1 (Python >=3.14.2), verified through version-specific package
metadata on 2026-10-15. Exact CPython 3.14.8 and Ruff now own local/CI foundation
validation; older Python evidence is historical, not the current gate. See
DEPENDENCIES.md for artifact hashes, license/provenance and the future HA test-
harness pin. The full HA dependency graph is separately reviewed and locked for
Linux. Neither Windows nor standard-library tests alone prove HA compatibility.

## Evidence boundary

Shared invalid-message vectors prove rejection parity for their listed cases.
Success fixtures supply logical-message round trips only: loading their expected
cells does not prove Python text, VBML or template compilation. Those compilers,
native translation, polling/push, cancellation and actual HA tests remain separate.
Only read-only Local API transport exists; pairing, enablement and sync do not.

## HA-002 setup-input preparation

`domain/configuration.py` validates only an in-memory existing-key draft. It
accepts an explicit HTTP hostname/IPv4 origin, normalizes case/root slash and
outer spaces, and preserves the explicitly chosen port (it never silently adds
7000). Credentials in URLs, paths, queries/fragments, control characters, malformed
ports/hosts and IPv6 are rejected for the current Flagship/IPv4 slice. These are
application admission rules, not a claim that firmware supports no other network
configuration. No DNS, network scan, request, enablement, persistence or live
verification occurs. A lexical origin is not proof of a LAN address, safe network
destination, physical identity, finish or connectivity.

Keys are opaque printable ASCII without whitespace/control characters. No
speculative fixed-length/hex/UUID format is imposed. Origin/key character budgets
are local defensive guards, not official protocol limits. Draft repr/str and
validation exceptions redact values; callers must still never log fields, convert
drafts to diagnostic dictionaries or treat immutable objects as encrypted storage.
The helper does not decide platform persistence or token enablement.

Official auth/network documentation was rechecked 2026-10-15:
https://docs.vestaboard.com/docs/local-api/authentication/
https://docs.vestaboard.com/docs/local-api/networking/
Operational requests use the Local API key; enablement is a distinct explicit
operation. The authoritative shared spec remains VestaHome/spec/local-api.md.

## HA-002 manual setup and read-only boundary

The `vestahome` config flow accepts an explicit HTTP origin and existing Local API
key, displayed with HA's password selector. It does not ask for the historical
enablement token required by the Windows application policy, activate the API,
scan networks, send content or automatically retry. The owner must enable the
Local API separately. Before creating a config entry, setup requires a successful
bounded GET returning a complete supported Flagship logical message. Invalid input,
authentication, connection, response and Note-layout failures are distinct safe
errors. Cancellation propagates and leaves no entry. Origin is canonicalized;
duplicates are checked before and after awaited verification. Host aliases for
the same physical board cannot be deduplicated without a reliable hardware ID.
No hostname/IP/key is misrepresented as HA's stable unique device ID.

Config entries store only the normalized origin and API key after validation.
This is standard HA-managed persistence, **not application-level encryption**.
HA configuration/backups and HTTP LAN traffic may expose the key; protect host,
backups and network. The initial form discloses these boundaries. Errors, logs,
form suggestions and entry titles never include keys or upstream bodies. The
saved origin is visible only in the connection-edit form; integration error text,
logs and entry titles do not expose it.
User-submitted input necessarily passes through HA's flow machinery; this is not
a promise that arbitrary HA debug logging/export tools cannot expose inputs.
Reauthentication/reconfiguration now verify changes before saving. Credential
diagnostics/export redaction still needs review before deployment; no diagnostic
export is provided here.

The transport uses a private HA-helper session over HA's shared IPv4 connector,
with environment proxies disabled, no cookies/default credential headers, no
redirects and no decompression. A request-scoped key is sent only to the entered
origin. Eight-second total timeout and a 16-KiB streamed-body budget are local
defensive policy, not documented firmware limits. 401/403 are authentication
failures; other non-200 statuses/encodings are protocol errors. No upstream text
is retained in errors. The private session is detached in finally, never closing
HA's shared connector. Read consumers receive only immutable logical messages.

`_protocol.py` uses a generated private mapping from an additional byte-identical
`spec/bit-values.json` import at the existing pinned source revision. Degree is
Flagship code 62; Heart/Filled are never admitted as Flagship Local API values.
Malformed/unknown layouts fail; a complete supported 3 by 15 read reports a Note
mismatch. Connection/layout verification does not prove serial identity or finish.

Entry load owns a BoardCoordinator and requires HA's first-refresh admission
before assigning `runtime_data`. Failed/cancelled setup shuts it down before
propagating the failure. Transient failures map to HA retry, authentication to HA
auth failure, other invalid configuration/response to terminal first-setup error.
No entity or publish service exists yet; those remain HA-003 slices, not implied
by a successful read.

## HA-002 refresh lifecycle

BoardCoordinator uses HA 2026.10.1 DataUpdateCoordinator for subscription-driven
polling, manual-refresh batching, first refresh, availability transitions and
unchanged-value suppression. The provisional interval is 30 minutes, matching
the conservative Windows monitoring default; this is application policy, not a
firmware rate guarantee. No polling timer runs without subscribers, while HA's
disable-polling preference suppresses automatic reads but not explicit requests.
There are no entities yet, so normal setup does its first read only. A user-facing
manual refresh action and interval options remain for the entity/options slices.

All reads return immutable logical messages and are serialized. Connection or
protocol failure retains last-good content with last_update_success false;
unchanged failures do not repeatedly notify, and recovery notifies availability
even if content is unchanged. Authentication failure uses HA's native auth-failure
path and stops automatic retries; the reauth form requires an explicit new key.
No private content, origin or key appears in coordinator names/error summaries.
Fixed-cadence polling has no extra application retry/backoff loop in this slice.

Shutdown closes read admission and cancels HA timer/debouncer work before
cancelling/draining the tracked read task. A post-await closure/cancellation check
rejects a late result even when a reader suppresses cancellation; closed
coordinators cannot notify listeners or reschedule timers. The session's existing
finally block detaches its private state; HA retains shared connector ownership.
Unload drops runtime ownership only after drain succeeds. Shutdown is idempotent.
The coordinator hook overrides are reviewed against the exact pinned HA release;
upstream lifecycle changes require rechecking these integration tests.

Additional references checked 2026-10-15:

- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/update_coordinator.py
- https://developers.home-assistant.io/docs/integration_fetching_data/

## HA-002 validated connection editing and reauthentication

Reconfigure edits the explicit origin and optionally replaces the key. Omitted or
empty key means keep the saved key; whitespace/control values fail validation.
Reauthentication uses the existing origin and requires an explicitly entered new
key. It never treats HA's initial saved-data callback as newly submitted input.
Users must use Reconfigure to change an address; no physical-identity guarantee
is inferred from successful authentication or a Flagship-shaped read.

Both paths use the same validation/read admission as initial setup, never
enablement, publish or automatic retry. Password fields have no stored-key default
or suggestion. Failure/cancellation does not update entry data or schedule reload.
The form's entry snapshot rejects stale edits if saved connection data changes
while it is open or during verification. Active flow and entry ownership are
rechecked after verification; a dismissed flow cannot save a late success.
Duplicate normalized addresses exclude only the entry being edited and are checked
before/after awaited verification. Host aliases remain an identity limitation.

After success, HA's native update/reload helper updates origin/key together while
preserving entry identity, user title, options and unrelated data. It schedules a
reload even for the same values, allowing an explicit reauth attempt to recover.
Old coordinator shutdown drains reads before the replacement coordinator loads.
A later reload failure leaves the newly verified configuration saved and HA marks
the entry unavailable/retry/auth failed; this is not a rollback transaction against
a remote board changing after verification. No write or irreversible remote action
occurs. Storage, backup and HTTP security limits above remain unchanged.

Release-specific edit APIs and aborted-flow behavior were checked against:

- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/config_entries.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/data_entry_flow.py

Release-specific API references rechecked 2026-10-15:

- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/components/generic/config_flow.py
- https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/aiohttp_client.py
- https://developers.home-assistant.io/docs/core/integration/config_flow/
- https://docs.vestaboard.com/docs/local-api/endpoints/
- https://docs.vestaboard.com/docs/charactercodes/
