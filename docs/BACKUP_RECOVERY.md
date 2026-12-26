# Backup and recovery

The current candidate starts with a fresh installation. Keep a Home Assistant
backup for host configuration. A VestaHome content export lets an operator
verify a consistent copy offline. VestaHome cannot import or activate that
export, migrate an earlier installation or recover by swapping database files.

## Before an update

1. Record the installed HA and VestaHome versions. Confirm that the proposed
   release supports the existing data format before updating.
2. Create and retain a Home Assistant backup using its documented backup tools.
3. For a separate content export, close all clients and stop HA Core before
   using the [offline operator procedure](CONTENT_BACKUP.md#offline-operator-entry-point).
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
[coherent backup procedure](CONTENT_BACKUP.md). History, Schedule, Rotation
execution and publication receipts share a database. Saved content, permissions
and settings also have to match that installation.

Configuration credentials and linked-client approvals have their own ownership.
A content backup is not a credential migration tool or permission to impersonate
another user. A whole-host copy captured through the HA backup hooks retains
an approval hold. If that copy is restored, review computer access and approve
each client again. This check covers access only. It does not establish which
publications a physical board received after the backup.

## If an update fails

Preserve the existing data and relevant failure reference. Stop making changes
until you understand whether the update changed storage. Do not delete the
integration, reset storage or downgrade individual files. If the same installation
cannot reopen its data, contact [support](../SUPPORT.md) with redacted diagnostics.
Keep private backups out of public issues.

After restarting the current installation, verify readiness, the correct targets,
and saved content. Review paused occurrences before selecting **Resume**.
Use original-outcome review for unresolved operations.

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
