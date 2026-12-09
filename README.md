# VestaHome Assistant

Compose, organize and schedule Vestaboard content from Home Assistant.
Use a virtual Playground to try your ideas, connect a supported physical board,
or work with the optional VestaHome Windows client.

**0.9.0 public beta — coming soon.**
The code repository and preparation pages are public; an approved beta
installation package has not been announced.

[Documentation](docs/README.md) ·
[Getting started](docs/GETTING_STARTED.md) ·
[Questions](https://github.com/bradleymauk/VestaHome-Assistant/discussions) ·
[Report a bug](https://github.com/bradleymauk/VestaHome-Assistant/issues)

## Create content, then decide where it goes

| Feature | What you can do |
| --- | --- |
| Playground | Compose and preview a draft before choosing to publish |
| Saved Boards | Keep reusable content organized by category; edit names and categories |
| Rotations | Assemble content in the Rotation editor and review its sequence |
| Schedule and History | Plan publications and review recorded outcomes |
| Home Assistant workflows | Use the integration's native actions, events, status and read-only calendars |
| Optional Windows companion | Use a compatible VestaHome client alongside standalone HA operation |

The frontend is designed for desktop browsers. Hardware and version support
will be listed in the qualified [compatibility matrix](docs/COMPATIBILITY.md).
The separate AI Composer requires its own provider information; AI–Integrated
is excluded from this release. Optional external services may have their own
requirements or charges.

## See the workspace

> **Playground screenshot space**
> A clean example draft and its preview. Caption: “Compose and preview before
> selecting a physical target.”

> **Library screenshot space**
> Saved Boards and Rotations with original demonstration content.
> Caption: “Keep reusable content organized without changing its publication target.”

> **Schedule screenshot space**
> Example schedules and the read-only native calendar.
> Caption: “Plan in VestaHome and view scheduled publications in Home Assistant.”

Screenshots will come from the approved candidate, with captions and alternative
text. No private messages, personal room names or connection details will appear.

## Start with a virtual Playground

You do not need a physical board to learn the editor. Follow
[getting started](docs/GETTING_STARTED.md), then use the
[everyday guide](docs/USER_GUIDE.md) for saving content, Rotations and schedules.
Loading a saved item, saving a draft and publishing it are separate actions.

<!-- ha-marketplace:exclude-start -->

## Install in Home Assistant

**Install in Home Assistant — coming with the approved 0.9.0 beta.**

The installation button will be activated after the beta is approved. It will
open VestaHome Assistant in the Marketplace of your own Home Assistant.

Follow [installation and upgrades](docs/INSTALLATION.md). If you already use a
manual/Samba installation, use its documented transition procedure rather than
deleting the integration or its data. A public repository or installation link
alone does not establish package availability or searchable catalog inclusion.

<!-- ha-marketplace:exclude-end -->

## Check compatibility before connecting hardware

The release will identify its minimum/tested Home Assistant versions, installation
types, desktop browsers, compatible Windows release and verified hardware.
Other environments must be labeled untested.
[Compatibility and beta limitations](docs/COMPATIBILITY.md) owns that information.

Back up before installing or updating. A successful request acknowledgement and
observed physical readback are different evidence. If an operation's result is
uncertain, review the original outcome instead of sending it again.
See [troubleshooting](docs/TROUBLESHOOTING.md) and
[backup and recovery](docs/BACKUP_RECOVERY.md).

## Common questions

**Do I need Windows?** No. Standalone Home Assistant use is in scope; Windows is
an optional companion.

**Is it free?** Yes—the agreed policy is permanently free personal and business
use. The original application remains proprietary. See the
[license and notice status](docs/LICENSE_AND_NOTICES.md) and [third-party notice status](docs/LICENSE_AND_NOTICES.md).

**Is it an official Home Assistant or Vestaboard product?** No. VestaHome Assistant
is an independent community project.

[Read all frequently asked questions](docs/FAQ.md).

## Help, privacy and feedback

Use [Issues](https://github.com/bradleymauk/VestaHome-Assistant/issues) for bugs and
[Discussions](https://github.com/bradleymauk/VestaHome-Assistant/discussions) for
questions and feature proposals. Support is best effort without a guaranteed
response time. Public progress is tracked in the
[0.9.0 beta milestone](https://github.com/bradleymauk/VestaHome-Assistant/milestone/1).

Use [private security reporting](https://github.com/bradleymauk/VestaHome-Assistant/security/advisories)
for vulnerabilities. Never post keys, private messages, databases or unredacted
diagnostics. [Privacy](docs/PRIVACY.md), [support](SUPPORT.md) and
[contribution guidance](CONTRIBUTING.md) explain the proposed policies.

No new usage analytics or automatic diagnostic uploads are part of the agreed
release policy. This is not a blanket claim about every optional provider or
network connection; final disclosures follow the approved candidate.

## For developers

The existing engineering instructions are preserved in [the developer guide](DEVELOPMENT.md).
