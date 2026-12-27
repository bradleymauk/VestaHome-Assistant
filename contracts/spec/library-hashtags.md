# Board and rotation hashtags

Owner-approved scope (2026-10-31): complete the non-UX foundation before the first
release so release 2 needs only presentation, interaction and accessibility work.
BACK-105 owns the feature, BACK-122 the backend foundation, and
BACK-118/120/121 its rotation/storage, connected and recovery acceptance consumers.
This document defines required behavior. Repository Issues track implementation and
the distinction between offline backend proof and installed release acceptance.

## Confirmed metadata contract

- Hashtags are explicit metadata, never extracted from board text, VBML, names,
  prompts or categories. They do not change the 132 logical bit values.
- Saved boards and saved rotations have their own tag sets under their normal
  content ownership. A rotation does not inherit, union or rewrite the tags of
  its member boards. A board's tag edit cannot mutate a rotation or active run.
- Do not create catalog or linked-user tag overlays. An independently saved copy
  is a saved board and can have its own tags; it does not change the original.
- Tag editing follows the existing edit/overwrite permission for its saved board
  or rotation, including its confirmation requirement. User edits are own-group;
  an Owner who may overwrite another group's public content may also edit its
  hashtags, as may an Admin. Reuse the content policy rather than maintain a
  separate tag role matrix. Existing private-content read/discovery restrictions
  still apply; tag editing never grants access to peer-private content. This
  supersedes the earlier Admin-only peer-tag rule (owner change 2026-10-31).
- Each item has at most **5** distinct tags, each **1–64 characters** after input
  normalization. Matching is case-insensitive. Trim outer whitespace and an
  optional leading `#`; allow letters, numbers, hyphens and underscores. Reject
  empty tags, internal whitespace, other punctuation and over-limit input;
  never silently truncate. Duplicate normalized keys count once.
- Store authoritative tag metadata with the item, not only in a
  search index. Preserve a display spelling separately from the normalized key
  when needed. Version one trims only the 25 frozen Unicode White_Space scalars,
  removes at most one leading hash and applies NFC. Allowed normalized display
  scalars are Unicode 16.0 categories L/N plus ASCII hyphen and underscore; marks
  not composed into a letter are rejected. Count normalized Unicode scalars,
  not UTF-16 code units or UTF-8 bytes. Identity uses the frozen Unicode 16 full
  non-Turkic fold (C/F, not T) followed by NFC. Deduplicate by key, retain the
  first display spelling and sort by UTF-16 ordinal key. Compatibility forms
  such as fullwidth letters are not NFKC-collapsed into ASCII.
  hashtag-characters-v1.json and hashtag-casefold-v1.json freeze the derived
  tables; test-vectors/library-hashtags-v1.json has independently authored cases.
  Tables were generated offline from pinned CPython 3.14.8/Unicode 16.0.0 and
  follow the [official Unicode 16 case-fold definition](https://www.unicode.org/Public/16.0.0/ucd/CaseFolding.txt).
  UNICODE-LICENSE.txt carries the applicable Unicode License V3 notice. Runtime
  consumers use the frozen data rather than culture or SQLite collation defaults.

## Database design for tag sets

Each independently saved Board and Rotation can store zero through five
distinct hashtags. Use the same admission rules for Flagship and Note and
for content created against physical or virtual targets. Keep the normalized
key and display spelling with the saved record. Replace the set and its
lookup entries in one transaction under the record's expected revision.
Enforce uniqueness per record and normalized key. Fresh HA and WPF SQLite
schemas require an array of at most five tags in saved Board and Rotation
metadata. Reject a sixth distinct tag atomically and preserve the prior set.

Tags belong to the saved content record. They are independent of frame,
target, publication, and Schedule occurrence records. A Rotation has its own
five-tag capacity even when its source Boards also have tags.
Tag storage is independent of presentation.

## Required backend behavior before release

1. **Models and persistence.** Implement validated immutable tag values/sets and
   defensive DTO projection in portable .NET and independent Python. Store saved
   board and saved rotation metadata using versioned schemas
   and atomic writes. Keep tags on saved metadata rather than the playback-only
   BoardRotation definition or VestaboardMessage. Omitted metadata in an unrelated
   edit preserves tags; an explicit validated empty set clears them. Current
   read/write paths must not silently drop them.
2. **Editing and queries without UI.** Expose authorized tag read/replace and
   bounded exact tag-membership queries through the normal application/service
   boundaries. Provide any/all membership semantics and scoped distinct-tag
   retrieval needed by future selectors; no FTS, ranking or universal search
   language is required. Paging/cursors must bind the tag query and current
   authority. Counts/suggestions cannot reveal peer-private tags. Metadata-only board/rotation queries validate projected metadata in the current
   transaction without decoding logical board bits. Full logical payload
   validation remains mandatory at startup, full content reads and mutation
   admission. Metadata summaries do not prove that a payload can be published;
   publishing must still read/admit complete content under current authority.
3. **Integration.** Extend strict client/server DTOs, negotiated capabilities,
   metadata edits, snapshots/deltas, caches and offline reconciliation for tags.
   Reuse current content-edit role and confirmation rules, together with
   privacy and expected-revision admission at the server/application
   boundary, not just by hiding buttons. No last-writer policy
   inferred from display names or clocks. Unsupported peers must preserve local
   source metadata and fail closed for tag operations rather than accept an edit
   that loses tags. Do not add an unversioned field to the existing strict carrier.
4. **Lifecycle and recovery.** Preserve exact metadata through copy/save,
   overwrite/archive, move/category rename, Trash/delete/restore, supported export/
   import, backup/restore, crash recovery, retained originals and reconnect. Purge
   removes the appropriate item associations. Board removal from a
   rotation does not rewrite that rotation's independent tags. Editing tags
   never sends to a board, alters a run, creates a schedule or rewrites published
   History. Do not leak saved/private tags into publication History or wire-level
   physical board payloads.
5. **Automatic merging and linking.** Extend current-format no-review merging
   and linked-group reconciliation to retain tags on saved items. Use stable
   item/group identities and the existing category/name collision rules.
   Preserve source metadata and exact operation outcomes across uncertain replies;
   retry lookup must not repeat an edit or publish anything. Different saved items
   keep their own tag sets when a name collision causes an author suffix; tags
   are not unioned by matching names or categories. Same-origin replay resolves
   the existing original/canonical item, without overwriting its current metadata.
   Later changes to the same item use revision-checked tag operations and existing
   stale/original-recovery handling, never an automatic over-capacity tag union.
6. **Indexes and portability.** Derived tag indexes must be rebuildable from
   authoritative metadata, excluded from portable sync and kept transactionally
   coherent. Native files/SQLite and protection stay in platform adapters; the
   value rules, query contract and test vectors cannot depend on WPF, HA runtime,
   Windows or a macOS UI toolkit.

## Acceptance and release split

BACK-122 is not complete merely because optional JSON fields round-trip or a
domain class has an unused Tags property. Test actual Windows and HA service/
storage/client/recovery paths with synthetic data and injected protectors. Cover
five/six tags, 64/65-character boundaries, normalization/case/duplicates,
Unicode edge cases, private access, User/Owner/Admin tag-edit decisions, revisions, unrelated
edits, empty-set clears, merge collisions, catalog protection, deletion/restore,
archive, backup corruption, interrupted commits, lost replies, exact-original
lookup and stable query paging. Shared vectors must be consumed independently.

Release-1 acceptance requires those paths to work without a hashtag editor or
filter bar: production application/API calls and test fixtures exercise them.
BACK-121 includes tag preservation in full board/rotation scenarios. No legacy
development-format conversion project is required for this unreleased app.

Release 2 (BACK-105 coordinated with BACK-009) adds tag entry/removal, chips,
suggestions, filter controls, empty/error states, keyboard/accessibility and UX
polish in WPF/HA and future macOS. It must reuse the already-shipped metadata,
permissions, query, sync and recovery paths, with no feature-specific schema or
carrier extension left to implement. Broader full-text/AI search is separate.

Automatic merging remains prompt-free
under the existing item/origin policies, with recoverable source metadata.
