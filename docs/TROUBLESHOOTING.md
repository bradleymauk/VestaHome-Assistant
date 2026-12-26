# Troubleshooting

Release preparation — these are conservative guidance paths, not proof of
candidate acceptance or instructions to reset application data.

## Start here

Record the approximate time, application/HA versions, selected target, standalone
or connected Windows use, and the operation you attempted. Read the displayed
result before starting another operation. Preserve unresolved original-operation
details; they are not disposable cache data.

| What you see | What to check next |
| --- | --- |
| Workspace waiting for VestaHome to start | Allow HA startup to settle, use the displayed **Check again** action, then inspect setup logs if it still fails |
| Connection test fails | Check the selected board, network address, and Local API configuration; use the credential/configuration UI, never public logs or Issues |
| Empty Library/category or missing previews | Check the target, tab and category, let admitted loading settle, and record whether counts and previews disagree; do not purge content to repair the view |
| Permission/readiness message | Follow the normal connected-client approval or current-user flow; do not weaken roles or bypass review |
| Calendar looks different from Schedule | Verify the target and scheduling time zone; edit through VestaHome because the native calendar is read-only |
| Failed or uncertain write | Use original-operation review; do not send the action again as a diagnostic test |
| Problem began after an update | Preserve logs and current data; use the coherent backup/recovery procedure, not an individual-file downgrade |

## Startup and Library readiness

If the workspace shows **VestaHome Assistant is waiting to start**, give Home
Assistant time to finish. Use **Check again** when offered. If it continues to
fail, use **Open logs** and note the setup failure reference, such as
`VH-SETUP-FAILED`, and approximate time. A failed readiness check is not permission
to delete the Library or reinitialize an installation.

If your installed version offers VestaHome diagnostics or a Repairs notification,
use its guidance and review any report before sharing it. Diagnostic availability
and exact repair behavior must be confirmed for the released version; a logging
message is not proof that a repair or restore completed.

## Board or network problems

Check that you selected the intended board and that its Local API is enabled and
reachable from Home Assistant. Use **test connection** for the app's read-only
check. If the address or key changed, use the supported reconfiguration flow.
Retain saved content and configuration identities rather than removing/recreating
the board as a first troubleshooting step.

Do not publish repeatedly to test connectivity. If a publication was already
sent and its result is unknown, review that original first.

## Content, scrolling, or previews

For a reproducible report, record the tab, expander/category, approximate item
count, keyboard/mouse action, and whether another client was changing content.
Distinguish a preview that is still loading from an empty verified category.
Never alter database rows, disable integrity checks, or clear recovery state to
make a preview appear.

## Uncertain outcomes

If Schedule says no change was sent, keep the tab open and check that the
browser permits session storage for Home Assistant. Review any earlier
pending action before trying again. If storage is available and the warning
persists, contact support.

Use **check original** when offered. It asks about the operation already sent;
it does not grant permission to start another copy. If its result is still
unknown, retain the recovery information and contact support. Do not clear
browser session storage, delete checkpoints, or restore selected files simply
to remove the warning.

## Requesting help

Use the [support guide](../SUPPORT.md) and include a minimal redacted
reproduction. A diagnostic may still contain sensitive information; review it
before uploading. Never attach credentials, a whole database, or an unredacted
backup. Send security-sensitive details through private reporting.

[Documentation home](README.md) · [Backup and recovery](BACKUP_RECOVERY.md)
