# Connected Library schema and recovery

## Connected Note Library startup upgrades (BACK-121)

Installed HA creates connected Library schema 18 (optimized) directly. It checks existing
files before admitting the Library and rejects older or unknown versions while
preserving their bytes. The startup and offline maintenance upgrade commands
for schemas 7, 9 and 10 have been retired.
The connected repository creates and reads schema 18 (optimized) for both products. History
owns virtual Current for both products, so the Library omits its former
Playground table. The Library stores the product on each operation row and
checks the product again on original lookup. Paired fixtures and both browser
review modes use schema 18 (optimized). The browser review uses the release Color Field
manifest. Its standalone virtual target retains native scheduling, and
`--shared-targets` adds synthetic shared physical targets and role fixtures.
Note fixture coverage uses the connected repository.

For a fresh installation, reserve a new data directory. Keep a
[sealed content export](CONTENT_BACKUP.md) if you need to inspect earlier data.
Normal restart reopens the same installation and looks up retained originals in
their registered stores.

The offline suite checks clean initialization, unchanged rejected headers, and
original-outcome recovery across restart.
The paired Note publication and Schedule fixture opens SQLite Current, History,
and Schedule from initial setup. Restart coverage reopens those owners before
checking hidden schedules, Resume, and original outcomes.
