# Backup and recovery

Release preparation — exact commands, supported formats, and installation-specific
restore steps require final candidate validation. This page deliberately does
not provide untested database-copy or destructive reset commands.

## Before an update

1. Record the installed HA and VestaHome versions and read the proposed update's
   release notes.
2. Create and retain a Home Assistant backup using its documented backup tools.
3. Use the supported VestaHome content-backup procedure for its application data.
   Protect exported content and metadata as private data.
4. Keep a known-good complete backup outside the files the update will replace.
5. Record any unresolved operation and follow its original-outcome review rather
   than retrying it before or after the update.

Home Assistant backup instructions are maintained by
[Home Assistant](https://www.home-assistant.io/common-tasks/general/#backups).
Verify what your selected backup includes. A VestaHome content export and a full
HA configuration backup serve different purposes; neither should be described
as containing everything without checking its scope.

## What needs to stay together

VestaHome content, schedules, attribution, permissions, and original-operation
receipts can depend on the same installation/generation. Follow the reviewed
coherent backup and restore procedure. Do not mix Library, History, Schedule, or
permission files from different backups, replace one database to fix a warning,
or assume an old application can read a newer schema.

Configuration credentials and linked-client approvals have their own ownership.
A content backup is not a credential migration tool or permission to impersonate
another user. Public issue attachments are not a backup destination.

## If an update fails

Preserve the existing data and relevant failure reference. Stop making changes
until you understand whether the update changed storage. Follow the exact
release's documented recovery path and required host/client shutdown boundaries.
Do not delete the integration, reset storage, or downgrade individual files as a
shortcut. Get help if the release-specific restoration procedure is unavailable.

After a supported restore, verify readiness, the correct targets, and saved
content. Review schedule holds and use explicit **Resume** where required; do not
replay missed publications or unresolved operations to test the restored data.

## Deleting, uninstalling, and retention

Moving an item to Deleted is different from permanent deletion. Uninstalling
integration code or removing its configuration is different from securely
erasing content, browser state, HA records, or independent backups. Follow the
released removal procedure for the intended scope and preserve unresolved
originals before any approved cleanup.

Backups may contain board content and personal metadata. Store and share them
accordingly. No fixed retention or complete-erasure promise is made here; see
[privacy](PRIVACY.md).

[Documentation home](README.md) · [Troubleshooting](TROUBLESHOOTING.md)
