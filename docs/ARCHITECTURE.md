# Python foundation and boundaries

The product is VestaHome Assistant. The proposed HA domain is `vestahome`, not
`vestaboard`, to avoid colliding with the existing community integration. There is
no manifest/config-entry identity to migrate yet. Domain is frozen only when the
config-flow slice is reviewed. Sources checked 2026-10-15:

- https://developers.home-assistant.io/docs/creating_integration_file_structure/
- https://developers.home-assistant.io/docs/creating_integration_manifest/
- https://www.hacs.xyz/docs/publish/integration/
- https://github.com/natekspencer/ha-vestaboard

HACS requires one integration under custom_components with all runtime files
inside its directory. The proposed layout follows that boundary, but does not
claim installability: no manifest, config flow, setup hooks or brand assets yet.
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
harness pin. The full HA dependency graph must be reviewed and locked on Linux
before adding platform imports; neither Windows nor standard-library tests alone
prove HA runtime compatibility.

## Evidence boundary

Shared invalid-message vectors prove rejection parity for their listed cases.
Success fixtures supply logical-message round trips only: loading their expected
cells does not prove Python text, VBML or template compilation. Those compilers,
native translation, polling/push, cancellation and actual HA tests remain separate.
No network/client/pairing/token or sync implementation exists in this slice.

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
No final config-flow fields, token enablement workflow or at-rest HA credential/
backup guarantee is implemented or decided by this helper.

Official auth/network documentation was rechecked 2026-10-15:
https://docs.vestaboard.com/docs/local-api/authentication/
https://docs.vestaboard.com/docs/local-api/networking/
Operational requests use the Local API key; enablement is a distinct explicit
operation. The authoritative shared spec remains VestaHome/spec/local-api.md.
