# Bundled graphics admission work plan

This is the next implementation plan, not an admitted catalog, a replacement for
the shared specification or evidence of installed/runtime parity. TODO.md owns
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

The current imported library-identities-v1.json admits Saved only. The candidate
content-sync identity registry is not admitted merely because it lists category
IDs. No portable catalog manifest, replacement-link contract or complete catalog
vectors are present in the current admitted subset.

## Ordered implementation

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
