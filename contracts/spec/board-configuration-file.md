# Portable board configuration file (BACK-079)

User-selected `.vestahome` files are private plaintext configuration backups,
not settings stores, Library exports or synchronization/permission grants.
Both products export UTF-8 without BOM, CRLF and a final newline. Import also
accepts LF, rejects malformed UTF-8/BOM and bounds the whole file to 16,384 bytes.
No file contents, credentials or private file paths enter diagnostic messages.
Both repositories ignore `*.vestahome`; fixtures contain synthetic data only.

WPF presents import failures in a modal on the product chooser, with a lowercase `close`
action and Escape dismissal returning focus to import. Cancelling the file picker
shows no error. Local API key and emailed-token inputs are both masked password
fields; explicit copy and configuration-backup actions retain their existing
behavior. No key is revealed in a validation message, tooltip or modal.

The first five lines are the heading `Vestaboard API key backup`, a warning
starting `PRIVATE: `, `Format: vestahome.board-configuration`, `Version: 1`,
then an empty line. Exactly ten `Label: value` lines follow, in this order:

1. Name
2. Board ID
3. Location
4. Product
5. Color
6. API
7. Endpoint
8. Enablement Token
9. Local API Key
10. Bit (`Heart` or `Degree`)

This is the fresh, unreleased version-one format. Board ID and Bit are required.
Earlier development formats are not supported; no migration or inferred identity
is provided. Board ID follows board-identity.md and Bit retains the selection.

The stable Format discriminator and explicit Version are dispatch keys. File
extensions are chooser filters, never evidence that contents are trusted.
Reject missing/duplicate/reordered/extra fields, unknown versions/format IDs,
multiline values, control characters and unknown product/provider combinations.
Version 1 supports `Product: Flagship`, `Color: Black` or `White`, and `API: Local`.
Names/locations are nonblank trimmed labels up to 100 characters; Playground is
not a valid imported physical-board name. Both credentials are nonblank printable
ASCII, at most 512 characters. The endpoint follows local-api-address-input.md.
Validate every field before network access. A legacy unversioned `.txt` backup
must be resaved in the new format; never guess its schema or silently migrate it.

Product and API remain explicit so a future Note/Note Array or Cloud schema can
define its own fields and capability checks without guessing from hostname/key
shape. Version-one consumers reject those products/providers today. No speculative
Cloud credential fields or local configuration GUID is stored. The manually
copied manufacturer Board ID is included independently of the local GUID.
Import allocates a fresh local identity and cannot overwrite an existing board.

## Explicit import and save

The initial product selector offers a lower-left icon plus `import configuration`
and a single-file chooser filtered to `.vestahome`. Cancellation has no effects.
Read/validate off the Windows UI thread or from the explicitly selected browser
file; HA sends the bounded contents to its native configuration flow. Data stays
transient until ordinary final verification and registration.

Block either a case- and hyphen-insensitive trimmed Board ID collision or a
case-insensitive trimmed name collision
independently, and continue blocking an equivalent normalized endpoint.
Bare hostnames and their HTTP/7000 form compare equal; HTTP's implicit
port 80 and explicit port 80 compare equal. DNS aliases and different IP/hostname
strings are not physical identity evidence and are not silently merged.
Recheck collisions after reachability and at final registration, including changes
made while authentication is open. No replacement or overwrite is offered.
Import feedback distinguishes an existing Board ID, name or endpoint from an
invalid file or connection failure.

Require the existing bounded DNS/TCP check before opening prefilled Authenticate
Local API directly in existing-key mode. Populate name, location, appearance,
endpoint, emailed token and Local API key; do not enable the API or save anything
automatically. Final `validate and save` still performs an authenticated read.
Failed or obsolete imports never populate another setup session. Navigation/close
clears imported credentials and invalidates pending file/network results.

HA maps Location to an existing Area by case-insensitive name and selects that
room in the authentication screen's shared Area picker. The picker preserves HA
floor/room order, configured icons and indented rooms under non-selectable floors.
An unmatched or ambiguous location needs an explicit selection of a current room
or No room before verification. HA validates the selected room or the explicit No room
acknowledgment before saving. Leaving an unresolved picker blank does not acknowledge it.
Import never creates an Area. The initial product chooser keeps titlebar dismissal
and omits its footer cancel; import configuration uses one aligned icon/text button.

## Board deletion

Deleting a physical Vestaboard removes its local schedule entries, including
active, paused and missed work. Other targets are unchanged. Do not recreate
jobs from a late completion. Windows drains in-flight work and rejects removal
while Assistant owns affected schedules, physical delivery evidence is pending,
or a Rotation is active or uncertain. A pending intent retains the protected
binding while SQLite commits the profile, selection, attribution and occurrence
changes together. On restart, verify the target and store identity, then keep
the original binding if the profile remains or finish the admitted removal if
the commit is proven. Never retry delivery during removal or repair.

HA uses its native entry-removal callback and the retained schedule worker.
Native HA removes the config entry before calling that hook. Its cleanup
includes uncertain entries and retained claims. Storage failures
surface through their existing error boundaries and do not initialize/reset a
corrupt store. Published content History remains a separate data owner.
After a confirmed HA deletion, refresh the target list once and move an active
deleted target to the next available physical board, or Playground Assistant as
fallback. Unconfirmed deletion is not repeated automatically. Completed settings
receipts accept changed registry membership while retaining recovery checks for
surviving settings and all incomplete saves.
