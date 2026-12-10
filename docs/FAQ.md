# Frequently asked questions

Release preparation — final installation and compatibility details follow the
approved beta candidate.

## Do I need the Windows app?

- No. Standalone Home Assistant use is supported in the intended release scope.
  The Windows client is an optional companion and needs a compatible version.

## Do I need a physical Vestaboard?

- Not to learn the editor with a virtual Playground. Physical publication requires
  a supported board, Local API access, and successful setup verification.

## Is it free? Can I use it at work?

- The agreed policy is permanent free personal and business use. Hardware, hosting
  and optional third-party services may have separate costs. The original
  application remains proprietary; see the [license and notice status](LICENSE_AND_NOTICES.md).

## Is this an official Vestaboard or Home Assistant product?

- No. VestaHome is an independent community project. It is not affiliated with,
  endorsed by, or sponsored by Home Assistant or Vestaboard. It is distributed
  as a custom integration, rather than a separately running Home Assistant OS app.

## Where will I install it?

- The repository overview will have an **Install in Home Assistant** button that
  opens the Marketplace in your own installation. The beta is currently marked
  coming soon on these pages. Searchable catalog inclusion is a separate step;
  do not assume it is already searchable or installable.

## Does loading a Saved board publish it?

- No. **use in playground** loads a Board for editing. **use in editor** loads a
  Rotation into its editor. Publishing is a separate action against the selected
  target. Saving content and scheduling it are also different operations.

## Can I edit a schedule from Home Assistant's Calendar?

- The VestaHome calendar is a read-only view. Edit the schedule in VestaHome.
  Check the selected target and configured scheduling time zone.

## Why did a publication not run?

- Connection state, permissions, Quiet Hours, and a conflicting or unresolved
  operation can affect execution. Follow the displayed review/recovery guidance.
  Do not repeatedly send the same operation to see whether it succeeds.

## Does a successful result prove the physical display changed?

- An application/provider acknowledgement and observed physical readback are
  different evidence. If a result is uncertain, use the original-operation review.
  See [troubleshooting](TROUBLESHOOTING.md).

## Does Deleted mean permanently erased?

- No. Deleted content can remain recoverable. History, original-operation evidence,
  backups and Home Assistant records have different retention owners. Removing an
  integration is not a promise that all those copies disappear.

## Will my data stay entirely on my network?

- It depends on your setup. Local board and Windows connections use your home
  network, while downloading or updating the integration may involve internet
  services. Our [privacy information](PRIVACY.md) explains connections and stored
  data. Final connection and retention details will accompany the beta release.

## Where do I ask for help?

- Use [Issues](https://github.com/bradleymauk/VestaHome-Assistant/issues) for bugs and
  [Discussions](https://github.com/bradleymauk/VestaHome-Assistant/discussions) for
  questions/proposals. Use private security reporting for vulnerabilities. Do not
  post keys, databases, private messages, or unredacted backups.

[Documentation home](README.md) · [Support](../SUPPORT.md)
