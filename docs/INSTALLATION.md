# Installation and upgrades — release preparation

[Documentation home](README.md) · [Getting started](GETTING_STARTED.md)

These are release-preparation instructions. No approved beta release is
announced by this page. The current candidate requires a fresh installation.
Minimum version, tested installation types and these proposed steps require
verification on the final candidate before publication.

## Requirements

The [compatibility matrix](COMPATIBILITY.md) owns the public version/device
table. Use it when final values are available; do not maintain a second matrix
in these instructions.

- Home Assistant: minimum/tested version to be published with the qualified candidate.
- Desktop browser. Mobile use is outside the supported frontend scope.
- Supported board/device and its required connection credentials. The final
  release must supply a verified hardware/feature matrix rather than claiming
  support for deferred devices or providers.
- WPF is optional for standalone HA use. Connected Windows use requires a
  qualified compatible VestaHome WPF version; exact version pending.

HA OS and Container installations may be used. List tested installation types,
versions and results separately; all other types must be marked untested rather
than presented as verified support.

## New installation — proposed public steps

1. Back up Home Assistant.
2. In Settings → Marketplace, add the public repository link:
   https://github.com/bradleymauk/VestaHome-Assistant.
3. Select the approved 0.9.0 public beta and install it, then follow its setup flow.
4. Enter connection details in the application UI, never in a public issue.
5. Verify integration and Library readiness before using publication features.

These steps require final-candidate confirmation. Do not infer package
availability from the repository link or its creation date.

## Existing manual/Samba installation

There is no supported takeover of a manual installation or conversion of
earlier development data. Preserve that installation and its backup. Evaluate
the candidate in a separate HA environment with a fresh VestaHome data
directory and new pairing. Do not delete the integration or replace individual
files to make setup succeed.

For owner development-bundle updates over Samba, follow the
[local staging and verification procedure](DELIVERY_AUTOMATION.md#updating-an-owner-installation-over-samba).

## Updates and recovery

Only update an existing installation when the release notes confirm its data
format is supported. Record the installed version and back up first. Updating
a loaded integration requires an HA restart. Verify Library readiness and
review unresolved operations on the same installation. If admission fails,
preserve the files and failure reference. Never repeat an uncertain publication
to test recovery.

See [backup and recovery](BACKUP_RECOVERY.md) for preparation and data-scope
boundaries, and [troubleshooting](TROUBLESHOOTING.md) if setup is not ready.
