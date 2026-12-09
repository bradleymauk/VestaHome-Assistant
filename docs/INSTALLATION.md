# Installation and upgrades — release preparation

[Documentation home](README.md) · [Getting started](GETTING_STARTED.md)

These are release-preparation instructions. No approved beta release is
announced by this page. Minimum version, tested installation types, and exact
migration steps must be verified on the final candidate before publication.

These proposed steps require exact-candidate confirmation.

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

Back up HA and VestaHome content before transitioning. Preserve the vestahome
integration domain and existing identities. Exact takeover/restart steps are
pending disposable migration testing; do not delete an integration or its data
to make Marketplace installation succeed.

For owner development-bundle updates over Samba, follow the
[local staging and verification procedure](DELIVERY_AUTOMATION.md#updating-an-owner-installation-over-samba).

## Updates and recovery

Read the release notes and back up before updating. Updates of a loaded custom
integration require an HA restart. Record the installed version and retain the
known-good backup. Do not assume an older release can read newer stored data.
If an update fails, follow the qualified coherent-backup restoration procedure;
never retry an uncertain publication to test recovery. Final recovery steps
remain pending candidate testing.

See [backup and recovery](BACKUP_RECOVERY.md) for preparation and data-scope
boundaries, and [troubleshooting](TROUBLESHOOTING.md) if setup is not ready.
