# Getting started

Release preparation — use these pages to understand the workflow. Installation
and compatibility values require the approved beta candidate.

## Before you begin

Use a desktop browser and a supported Home Assistant installation. You need an
administrator for installation and initial integration setup. Check
[compatibility](COMPATIBILITY.md), then follow
[installation and upgrades](INSTALLATION.md). Start with fresh VestaHome data
and pairing. Keep earlier development installations separate.

The Windows app is optional. A virtual Playground needs no physical board.
A physical board needs the supported Local API, its address, and its credentials;
enter those only in the setup UI. Never paste them into Issues or Discussions.

## Your first draft

1. Open VestaHome Assistant after integration setup completes.
2. Select the virtual Playground and confirm the selected target before editing.
3. Enter a short message, such as `HELLO HOME`, and inspect the preview.
4. Save it with a name you can recognize. Open Library → Saved to find it again.
5. Select **use in playground** to load the saved board. Loading content and
   publishing it are separate actions.

If setup or Library readiness is still pending, use
[troubleshooting](TROUBLESHOOTING.md) before sending content. Do not use a
real publication as a connection or recovery test.

## Add a physical board

In Home Assistant's Devices & services, add the integration's supported physical
board type. Supply the Local API address and key through the setup flow. Setup
must verify the connection before saving it. Use the qualified hardware list in
[compatibility](COMPATIBILITY.md); a preview alone does not establish that
a device is supported.

When you are ready to publish, select the physical target explicitly, inspect
the draft and follow the app's review. A successful request acknowledgement is
different from independently observing the physical display. If the outcome is
uncertain, review the original operation instead of sending the draft again.

## What to try next

- Organize content into Saved categories and edit its name or category.
- Build a Rotation from saved content using the Rotation editor.
- Schedule a publication after checking the selected target and time zone.
- Open **view calendars** to view schedules in Home Assistant's Calendar.
- Use the dashboard action to open Home Assistant's dashboard selection flow;
  choose an editable dashboard and review its selected board before saving.

See [everyday use](USER_GUIDE.md) for these workflows and
[backup and recovery](BACKUP_RECOVERY.md) before making larger changes.

## Connect the Windows app later

Use a compatible VestaHome Windows version and the documented connection and
approval flow. The initial connected-client scope is your local network. Do not
copy credentials between clients or change permissions to bypass a failed
connection. Standalone and connected operation have separate compatibility checks.

[Documentation home](README.md) · [Frequently asked questions](FAQ.md)
