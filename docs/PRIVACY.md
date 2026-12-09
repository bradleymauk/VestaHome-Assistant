# Privacy information — release preparation

[Documentation home](README.md) · [Support](../SUPPORT.md)

These pages describe the intended public-beta policy and data categories.
The exact release's provider, retention, and removal disclosures will accompany
its qualified candidate. This is not a completed audit of every current feature.

## Data in your installation

Board setup includes connection credentials held by Home Assistant. Saved
content, schedules, History, permissions, linked-client metadata, attribution,
backups and original-operation recovery evidence can contain private information.
Browser storage also supports presentation preferences and session handoff/recovery.
Home Assistant Activity may show board/script names and causal links.

Do not assume that removing integration code or a configuration entry erases
saved content, browser state, recorder records, or independent backups. Deleted
content, visible History, and recovery evidence have separate retention purposes.
No universal destruction deadline or VestaHome-provided encryption-at-rest
guarantee is made by this page.

## Connections and optional providers

Local board use, connected Windows operation, integration updates, and optional
configured providers have different network connections. Standalone HA does not
require the Windows client. The separate AI Composer needs its own provider
disclosure; AI–Integrated is excluded from the public-beta scope.

The agreed release policy introduces no new usage analytics or automatic
diagnostic uploads. That is not a blanket all-local/no-telemetry claim about
every dependency or optional service.

## Sharing diagnostics and feedback

Sharing a diagnostic is initiated by you. Review and redact it first.
Never post keys, private messages, databases, or unredacted backups in public
Issues or Discussions. Public reports remain visible when closed.

Maintainers should request only necessary information and review unnecessary
diagnostic copies at case closure. No promise is made to erase data from your
installation, GitHub/provider backups, or copies outside maintainer control.
Do not clear an uncertain operation's original checkpoint as a privacy cleanup
or a troubleshooting shortcut.

## Contact

Use [Discussions](https://github.com/bradleymauk/VestaHome-Assistant/discussions)
for general questions without personal information. Sensitive privacy/licensing
correspondence may go to [Brad.mauk@outlook.com](mailto:Brad.mauk@outlook.com).
Do not send credentials or full backups.

Security vulnerabilities use
[private vulnerability reporting](https://github.com/bradleymauk/VestaHome-Assistant/security/advisories).
It is separate from a general private support inbox.
