# Shared Flagship bundled graphics catalog, version 1

`graphic-catalog-v1.json` freezes the existing Windows bundled graphics as
portable logical data: seven categories, 30 original assets and 48 supported
color variants. It is not a sync envelope, SQL schema or evidence of HA runtime
catalog/replacement delivery. HA-003 owns that implementation in its repository.

## Identity and revision

The root requires exactly schemaVersion (1), catalogId
(`vestahome-flagship-graphics`), revision (1), categories and assets. Category and
asset IDs are explicit nonempty canonical lowercase UUIDs in this registry.
They are allocated once, not derived from names, array positions, device codes
or hashes at import/runtime. Existing presetKey strings preserve the Windows
catalog's established preset identities. Enum ordinal values are not portable.
Existing protected Saved remains owned by library-identities-v1.json; it is not
a bundled category or an asset in this manifest. Quiet-hours/order IDs in the
candidate sync registry are not admitted by this subset.

Category entries require exactly id and name. Their array order is the default
catalog order before protected Saved. Each asset requires exactly id, presetKey,
categoryId, name, deviceType, supportsColor, defaultColor, message and variants.
Asset array order defines default order within each category. DeviceType is
Flagship; physical Black/White appearance is not part of the logical payload.
Names follow library.md's frozen trim/UTF-16/comparison rules. Category and asset
names are unique in their respective namespaces; mutable visible names never
replace identity references. IDs/keys cannot be reassigned to different assets
in a catalog update. A changed manifest requires explicit revision/import review,
not automatic fixture regeneration.

## Complete logical content

message is one complete portable message conforming to message.schema.json:
explicit version, rows, columns and all 132 ordinal logical value names. Native
API codes, unknown members, malformed/duplicate members, unknown values and
truncated content are invalid. Consumers do not load or translate C# at runtime.

supportsColor is an exact Boolean. A color-supporting asset has exactly eight
variants in the established Red, Orange, Yellow, Green, Blue, Violet, White,
Black order. Each requires exactly color and a complete message. defaultColor
must name one of those colors, and its variant must equal the default message.
A non-color-supporting asset has an empty variants array; its default message
is still complete. Selecting a variant only selects another frozen logical
payload; no consumer may guess a motif's recoloring mask or replace every cell
matching the default color. Shape details and fixed-color accents can differ.

The initial data was exported through the actual PlaygroundAssetCatalog and
VestaboardGraphicGenerator, not reconstructed from screenshots. The Windows
GraphicCatalogContractTests checks the picker labels, grouping, defaults and
generator output against the manifest, including the order and IDs.
Independent Python validation/known-cell checks are required before HA adoption.
This is application-authored artwork, not an additional Vestaboard protocol fact.

Windows reads all bundled categories and static artwork directly from the
registry. The picker uses the registry's order and color metadata. Presentation
maps typed presets/stable original IDs to common pinned AppText captions,
independently imported by HA, including the established Color Field casing.
Category display mapping requires both the stable identity and unchanged logical
name; renamed categories, user records and unknown IDs retain their names.
Display resources never rewrite logical names, identities or frozen artwork.
The Core graphic
generator returns independent mutable copies of the packaged default or selected
variant, so edits cannot change installed originals. Random and scattered color
patterns remain procedural. Windows continues to use the existing typed preset
keys for callers and persisted references.

## Immutability and implementation boundary

Installed originals and variants are immutable package-owned data. A user edit
creates or updates a separately identified user record; it must not rewrite this
manifest. Future catalog overlays must explicitly link a replacement to its
original, reserve original names even while hidden, preserve overwrite recovery,
and implement rename-away/restore-original atomically. Those replacement,
hide/purge/recovery/category-order operations require their own reviewed behavior
and vectors before persistent runtime adoption; this data manifest does not
silently adopt the candidate content-sync overlay schema.

An existing user-name/category collision on first admission is not permission
to rename, replace or delete that user content automatically. Surface explicit
reconciliation before activating a conflicting catalog. No catalog operation may
read/send a physical device, execute a template, schedule or alter Playground
content as an implicit side effect.
