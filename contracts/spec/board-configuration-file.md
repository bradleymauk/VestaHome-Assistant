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
starting `PRIVATE: `, `Format: vestahome.board-configuration`, `Version: 2`,
then an empty line. Exactly nine `Label: value` lines follow, in this order:

1. Name
2. Location
3. Product
4. Color
5. API
6. Endpoint
7. Enablement Token
8. Local API Key
9. Bit (`Heart` or `Degree`)

New exports use version 2 and retain the board's selected special bit. Importers
also accept version 1 with exactly the original eight fields; absent selection
defaults to Heart. Unknown versions and malformed/missing version-2 Bit fail.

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
Cloud credential fields, hardware identity or local configuration GUID is stored.
Import allocates a fresh local identity and cannot overwrite an existing board.

## Explicit import and save

The initial product selector offers a lower-left icon plus `import configuration`
and a single-file chooser filtered to `.vestahome`. Cancellation has no effects.
Read/validate off the Windows UI thread or from the explicitly selected browser
file; HA sends the bounded contents to its native configuration flow. Data stays
transient until ordinary final verification and registration.

Block a case-insensitive trimmed name collision or an equivalent normalized
endpoint. Bare hostnames and their HTTP/7000 form compare equal; HTTP's implicit
port 80 and explicit port 80 compare equal. DNS aliases and different IP/hostname
strings are not physical identity evidence and are not silently merged.
Recheck collisions after reachability and at final registration, including changes
made while authentication is open. No replacement or overwrite is offered.
WPF import feedback distinguishes an existing name from an existing endpoint,
instead of reporting either collision as an invalid file or connection failure.

Require the existing bounded DNS/TCP check before opening prefilled Authenticate
Local API directly in existing-key mode. Populate name, location, appearance,
endpoint, emailed token and Local API key; do not enable the API or save anything
automatically. Final `validate and save` still performs an authenticated read.
Failed or obsolete imports never populate another setup session. Navigation/close
clears imported credentials and invalidates pending file/network results.

HA maps Location to an existing Area by case-insensitive name. A location without
a matching Area remains visible as imported metadata; it does not create an Area.
The user can go back to Details to choose the intended HA Area before saving.

## Board deletion

Deleting a physical Vestaboard also removes all its schedule entries, including
active, paused, missed, uncertain and retained claims. Other targets are unchanged.
Do not recreate jobs from a late completion. WPF requires schedule persistence
before the settings-registry removal and rejects removal during an in-flight
scheduled publish. HA uses its native entry-removal callback and the retained
schedule worker; native HA removes the config entry before calling that hook.
These separate stores are not a cross-store atomic transaction. Storage failures
surface through their existing error boundaries and do not initialize/reset a
corrupt store. Published content History remains a separate data owner.
