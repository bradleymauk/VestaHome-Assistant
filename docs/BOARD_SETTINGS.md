# HA-owned board settings

HA-003 / SPEC-006 adds per-configured-board Black/White appearance and one startup
default with explicit Save/Cancel. This is local HA configuration authority, not
cross-application synchronization. Parent SETTINGS_SYNC_INVENTORY.md owns intended
shared/local scope; TODO.md owns status and remaining gates.

## Persistence and identity

`domain/board_settings.py` owns immutable preference generations and exact-set
validation. Config-entry references are HA-local identities, not discovered
hardware serials or the future portable sync identity. Virtual Playground
preferences remain local. Connected-board identity mapping and preferred-board
schema/vectors are required before BACK-054 can deliver these settings to WPF.

`board_settings_store.py` owns one private `vestahome-board-settings/settings.json`
document beneath HA's configured directory, separate from the Library directory,
schemas and four-store content backup. Include this separate configuration
directory in host backup/restore; content bundles alone do not contain it. No
credential, origin, message, board name, animation or polling preference enters
the document. There is no additional encryption claim.

First browsing creates nothing. The first explicit changed Save exclusively
creates the private directory, flushes an owned temporary file and replaces the
document atomically; POSIX also flushes the directory. Only a failed first save's
own still-empty staging directory may be removed. Existing malformed, future,
duplicate-member, oversized, missing-in-existing-directory, inaccessible or
reparse-backed data never becomes an empty/default store and is not repaired or
renamed. Changed-on-disk state is checked against the expected generation before
saving. This is a single-HA-process owner, not cross-process coordination or a
guarantee against privileged path replacement/power loss.

The private document admits at most 1,024 retained appearance records within a
256-KiB input bound. Settings metadata reuses the existing 256-configured-board
admission bound. These are explicit defensive bounds, not a Library capacity cap;
records are never silently truncated, purged or evicted.

The HA 2026.10.1 [storage helper source](https://raw.githubusercontent.com/home-assistant/core/2026.10.1/homeassistant/helpers/storage.py)
was reviewed on 2026-10-21. Its corruption/reset and write-error behavior does not
supply this feature's fail-closed confirmed-save contract. The original strict
document owner uses standard-library file operations, not copied HA helper code
or overridden private helper methods. All filesystem work runs on the executor.

## Admission and lifecycle

`BoardSettingsHost` owns one loop and one retained request with no waiting queue.
Cancelled callers do not cancel an admitted write or release the busy gate. A
failed/unconfirmed write blocks another Save until an explicit read validates
the actual stored state. A replacement may have committed despite an error;
neither the frontend nor backend automatically resends the draft. Shutdown closes
admission before waiting under one shared 60-second deadline; the retained owner
survives timeout/caller cancellation. No file or configuration is reset on unload.

The admin-only `vestahome/board_settings` command admits exactly `read` or `save`;
Save carries one bounded strict JSON string so duplicate fields can still be
rejected after HA framing. Lease, current user/admin, owner, shutdown and complete
configured-board membership are checked at dispatch. Replies recheck authority,
and disconnected clients receive no attempted private result. Errors are fixed,
redacted codes/text. No endpoint, key, network scan, provider, publish, schedule,
configuration reload or native polling option is changed by this command.

## Presentation

Boards precedes Application in the applicable Settings navigation. All configured
boards, including unloaded ones, have their own appearance field. Unassigned
fields use the previous browser finish as an explicitly saved first-use draft;
opening/cancelling never persists that fallback. A removed board's appearance and
startup-default reference are retained, not silently reassigned. An unavailable
default is displayed explicitly and may be retained or cleared.

Save atomically commits all visible appearance choices and the default. The active
target, draft, selection/history, animations settings and physical board remain
unchanged. Committed appearance is applied to the workspace's Current, Playground
and dependent Library/History previews. Other open views refresh metadata on
Reconnect/reload; no push or cross-app sync is claimed. Application preference
saves cannot overwrite a committed board appearance.

Startup default applies only when no explicit card/URL or current target exists;
an unavailable default never silently selects another board. It does not publish.
Unknown saves retain their draft, suppress success and block Save until explicit
Refresh; Refresh replaces the draft with authoritative settings. Closing Settings
or changing connection invalidates late replies. Saving remains visibly local to
HA, never falsely reporting WPF synchronization.

The loopback review uses these same domain/store/host/codec/UI owners over its
owned temporary directory and synthetic board metadata. It has no HA imports,
production paths or key discovery. Foundation tests cover admission/file faults/
cancellation; actual Linux HA/auth and browser cases remain separate acceptance.
