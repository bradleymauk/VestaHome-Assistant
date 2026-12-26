# Connected Library schema and recovery

## Connected Note Library startup upgrades (BACK-121)

Installed HA creates Library schema 24 (optimized) directly for Note and
Flagship. Each saved Rotation has a metadata row and a separate definition
row. Startup checks both rows and the corresponding indexes together.
Incompatible layouts are rejected without changing the files, including
mismatched indexes with the same header version. A fresh installation is
required. There is no migration or offline upgrade command.

The publication database owns virtual Current for both products. The Library
stores the product on each operation row and checks it again on original
lookup. Paired fixtures and both browser review modes use the installed
Library layout. The browser review uses the release Color Field
manifest. Its standalone virtual target retains native scheduling, and
`--shared-targets` adds synthetic shared physical targets and role fixtures.
Note fixture coverage uses the connected repository.

For a fresh installation, reserve a new data directory. Keep a
[sealed content export](CONTENT_BACKUP.md) for verification with the build that
created it. An export cannot seed a new installation.
Normal restart reopens the same installation and looks up retained originals in
their registered stores.

The offline suite checks clean initialization, unchanged rejected headers, and
original-outcome recovery across restart.
The paired Note publication and Schedule fixture opens SQLite Current, History,
and Schedule from initial setup. Restart coverage reopens those owners before
checking hidden schedules, Resume, and original outcomes.
