# Bundled graphics admission work plan

This is the ordered implementation plan, not a replacement for the shared
specification or evidence of installed/runtime parity. TODO.md owns
status. The owner requires drag sorting and bundled graphics before the first
real-data Library UX pilot on HA Green. All work below can be prepared offline.

## Source inventory

Read-only inventory of committed VestaHome source
219a91f88122cd9c5a5ccb2c3d97a2ad8a1194c4 found 30 presets in seven categories:

- Color: FullColorSolid.
- Birthday: BirthdayCandle, BirthdayCake, BirthdayBalloons.
- Sports: SportsScoreboard, SportsPennant, SportsFootballField.
- Music: MusicGuitar.
- Holidays: HolidayTree, HolidayHeart, HolidayFireworks,
  HolidayUnitedStatesFlag, HolidayTurkey, HolidayPumpkin, HolidayWitchHat,
  HolidayBlackCat, HolidayEaster, HolidayValentinesDay.
- Weather: WeatherSunny, WeatherPartlyCloudy, WeatherCloudy, WeatherRain,
  WeatherThunderstorm, WeatherSnow, WeatherWindy.
- Food: FoodCoffee, FoodWine, FoodBeer, FoodMargarita, FoodCheeseburger.

PlaygroundAssetCatalog.cs owns grouping, labels, supports-color flags and default
colors. VestaboardGraphicGenerator in Core owns complete logical board generation.
AppText owns visible names/case. Existing persisted preset keys must retain their
meaning. Do not treat enum ordinal values or mutable labels as portable identity.
Uncommitted Windows changes are not imported or altered by this inventory.

The imported library-identities-v1.json admits Saved only. The separately reviewed
graphic-catalog-v1.json now admits explicit original category/asset identities,
30 default boards and 48 full color variants from source commit
f49bcfe097efadccf79614d5d94e9f2b54ef0580. All previously imported contract bytes
are unchanged. This commit exists locally only; it has not been pushed. The
candidate content-sync registry/schema is not admitted by this subset.

The importer authenticates every committed blob before writing and additionally
rejects malformed catalog content before any write. It copies the exact manifest
into the integration package; the pure domain parser produces immutable records
without filesystem/HA/storage access. Independent checks cover the full inventory,
Candle's known cells/fixed accents, variant selection, identity/name uniqueness,
exact types/members, logical payload shape and fail-closed import. This is data
admission only: no catalog activation, SQL schema, replacement/hide behavior or
catalog UI is implemented by that data slice.

The separately admitted library-catalog-lifecycle.md and its trace fixture capture
first/repeated replacement, rename-away, linked deletion/recovery, restore-original
and original/user purge, originally admitted at source
0c9b3227351f0421439633c9b49e5985f9a1cec4; prior imported bytes remain unchanged.
The independent Python memory consumer and actual Windows command consumer
exercise the traces, checking complete retained payloads and identities. Negative
reference checks cover reserved hidden/purged names, stale/malformed reviews,
exact non-Boolean fences, no-op generations, bad clock/ID admission and purged
undo. This is not a persistent overlay, combined query or installed UI.

The offline Python reference additionally prototypes combined original/user
ordering and placement. It preserves immutable original content, hides originals
behind active replacements without duplication, validates complete visible-ID
permutations and generation, preserves original custom slots through replacement/
restore, and stages source moves with new-category creation. Original assignment
and a separately moved replacement remain distinct. Category rename/order reuse
the user-reference identity rules, with Saved protected/last. These additional
methods are reference behavior, not runtime delivery or complete cross-platform
parity. The declared shared category subset is admitted; persistence admission
remains required before SQL/UI adoption. The reference stages category removal
and recovery. Keep/empty moves all
original assignments to Saved, while already-Deleted user references remain.
Delete hides visible originals and archives active users once. Missing categories
are recreated atomically on original/user recovery, first replacement or
rename-away; reused names receive a distinct restored suffix without merging IDs.
Missing metadata and bad clock/identity inputs preserve the entire prior state.

Authoritative library-catalog-categories.md and its four-case vector are imported
from local source 8ee14c1342efda618eedf052ca39809f8e5f1ac8, with actual Windows
command checks for the three declared
observable ordering/keep/delete cases. Python independently checks all four,
including identity-safe recreation after name reuse; that extra recovery behavior
is not claimed as complete Windows parity. The normal offline gate consumes
authenticated checked-in snapshots, not a patched candidate input. The current
full revision and per-file hashes live in contracts/locks/contracts.lock.json. All prior contract
bytes remain unchanged. Source/import commits remain local only. No schema/runtime
activation may bypass its separate persistence and deployment gates.

## Ordered implementation

The fresh-file SQL owner and conservative installation selector are described in
[LIBRARY_CATALOG_STORAGE.md](LIBRARY_CATALOG_STORAGE.md). Fresh installations
select the catalog owner; existing user-only stores remain on their original
owner without migration. The historical data/reference slices above do not by
themselves establish this runtime wiring or installed proof. TODO.md owns current
evidence for steps 3–7. Offline archive preparation/inspection may proceed while
installed verification is deferred, but cannot admit step 8 or waive its gates;
see [private pilot preparation](PRIVATE_PREVIEW.md).

1. Export and freeze a small shared manifest in the VestaHome spec owner. Include
   catalog/version identity, explicit stable category/asset registry, ordered
   category membership, exact visible names, device family, default logical
   payloads and supported color variants. Generate payloads through the actual
   Core generator; verify all 132 logical values, not screenshots or native codes.
   Review source hashes and independently check known motifs such as Candle.
   Freeze the mapping between existing preset keys and portable record IDs;
   never derive new IDs from names at import/runtime.
2. Add shared behavior and vectors for name reservation, hidden originals,
   explicit first replacement, repeated overwrite, rename-away, restore original,
   delete/recover/purge, category/order overlays and catalog revision changes.
   Test the authoritative .NET consumer against the manifest/generator. Admit
   only this subset through the existing committed-blob/hash-locked importer;
   do not adopt unfinished sync envelopes or the whole candidate identity file.
3. Implement immutable catalog lookup and explicit transactional overlays in HA.
   Original payloads stay package-owned and cannot be edited in place. A visible
   user replacement links to one stable original; it is not an unrelated duplicate.
   Review the private schema change and startup admission separately. Preserve an
   existing store on incompatible schema/collision; no silent reset or repair.
4. Extend mutation admission atomically: original-name collision lookup must
   preview the proper original/replacement and capture its relevant revisions.
   Preserve prior replacement payloads in Deleted. Rename-away reveals the
   original; restore-original archives its replacement in the same commit.
   Recovery allocates collision-safe names across the reserved catalog namespace.
   Existing user-name/category conflicts at first catalog admission require
   explicit reconciliation, never automatic renaming, replacement or deletion.
5. Extend bounded category/item pages, counts and point retrieval to the combined
   catalog/user view, without duplicate originals and replacements or all-payload
   queries. Overlay hide/order/category changes must update counts consistently.
   The carousel still fetches only its visible payload window. Saved and Deleted
   keep their distinct lifecycle roles. Preserve stale-generation/revision fences,
   receipts, shutdown drain and user-only operations without a physical board.
6. Wire Graphics/Save/Deleted/restore-original presentation and drag semantics.
   Treat an immutable original differently from an ordinary user record; do not
   send its ID to a user-only delete/edit command. Retain keyboard movement and
   cancellation, and reuse canonical renderer, naming and labels. No implicit
   publication or change to the Playground draft while browsing/organizing.
7. Validate combined behavior with synthetic stores: Candle across categories,
   hidden originals, two overwrites, rename-away, restore original, recovery-name
   reuse, purge/reopen, lost replies, rollback, counts, paging and drag. Re-run the
   existing 1k/2.5k/5k workloads and isolated installed-interface checks when
   execution is resumed. No new browser dependencies or weakened gates.
8. Only then prepare the private pilot package and obtain live backup/copy/restart
   approval. The static demo is not permanent-storage evidence. Install Playground
   without a key and exercise genuine save/edit/overwrite/organize/recovery plus
   browser/HA restart persistence on the integration-private SQLite database.

Drag sorting and the catalog are now prerequisites for step 8, not features to
postpone until after it. Scheduling execution, History, AI, search, mobile,
cross-application sync and public distribution remain outside this work.
