# Private preview: install, try and remove

This is an owner-only development preview, not a HACS release or deployment-ready
integration. No public release, upload, live installation or restart is authorized
by preparing this package. The upstream closed-WebSocket heartbeat issue remains
an open deployment gate; browser/device/hardware evidence is incomplete.

## Version and package identity

The ZIP's PRIVATE_PREVIEW.json records the exact source Git commit, integration
manifest version and SHA-256 of each packaged file. The current integration
manifest version is 0.0.1; that version alone does not identify a preview. Keep
the source commit and archive SHA-256 with any review results. The demo banner
shows the first twelve characters of that source commit.
Private demo copies version every relative JavaScript module URL with the full
source commit, including nested imports. This prevents a newly loaded page from
mixing stale HA www-cache scripts with newer files. Installed integration assets
are not rewritten by this demo-only packaging transformation.

From a clean, reviewed checkout, use the repository-pinned Python:

```powershell
.\artifacts\tooling\python-3.14.8\python.exe -B -W error tools/build_private_preview.py
```

The builder reads committed product/demo/docs files, generates canonical typing
metadata and writes only a new ZIP beneath ignored artifacts/private-preview.
It refuses tracked pending changes and refuses to overwrite an existing package.
No HA runtime, browser, new dependency, credential or network access is needed.
It does not upload/install anything. Do not copy the repository, dependency locks,
test runtimes, artifacts directory or local configuration into HA.

## A. Recommended first: board-free interface review

Newly built packages include eleven static files: index.html, index.js, editor.js,
session.js, styles.js, shared-labels.js, library-client.js, library-names.js,
library-panel.js, library-review.js and schedule-review.js. Installed code mounts
the permanent Library panel; the explicitly disconnected review composition root
selects its separate memory-only adapter and never calls the permanent backend.
Library items and schedule drafts are temporary memory only and lost on reload.
The Graphics demo supports user-item/category drag sorting, category moves and
confirmed drag-to-new-category, with keyboard movement alternatives. Create a few
temporary saved boards/categories first; no bundled catalog is installed yet.
Schedules never execute, register timers or call HA; time-zone transitions and
quiet hours are not evaluated by the prototype. Installed scheduling remains
unavailable. Existing approval to replace fewer files does
not authorize deploying this expanded eleven-file package; obtain separate approval
before updating the owner's hosted preview. No hosted update is performed merely
by building it. The prototype is not an installed HA Library or a durability test.

This uses the real shipped editor/card modules with an explicitly fake in-memory
HA adapter, not the installed integration. It needs no HA API token, board key,
physical board, config entry, custom integration or dashboard resource.

After separately approving a target HA installation and file-copy method:

1. Extract the ZIP locally and inspect PRIVATE_PREVIEW.json.
2. Copy **only** its www/vestahome-preview folder into the HA configuration
   directory's www folder, retaining the vestahome-preview subfolder. Do not
   replace the whole www folder or any unrelated files. Back up an existing
   vestahome-preview folder before replacement.
3. If www was created for the first time, HA's documentation requires a restart;
   arrange that separately. Otherwise this static review does not require loading
   or restarting the VestaHome integration. Do not change HTTP settings/ports.
4. Open the existing HA base URL followed by
   `/local/vestahome-preview/index.html` in a Windows desktop browser (Firefox
   or Chromium). Mobile/iPhone control is deferred. Do not assume port 8123;
   retain the owner's actual URL.
5. Confirm the DEMO ONLY banner and source commit. Current/status/targets are
   simulated, including the demo connection toggle. Send only increments the
   simulated-send counter; it never calls HA or a board and does not update
   Current to imply delivery. Compose stays within the demo.
6. Try direct typing, selection, undo/redo, copy/paste, desktop command alignment
   and dashboard/workspace switching. Drafts are transient;
   reload/navigation can discard them. Do not enter sensitive/personal content.

**Privacy limit:** HA's www files are served without HA authentication to anyone
who can reach the URL. This bundle contains only static code and synthetic data;
never place keys, HA configuration or private messages there. The demo's content
security policy denies API/network connections, but static module loading still
uses the host serving the page. This is not an HA login/security boundary.

The demo is a standalone page: it does not prove actual HA sidebar navigation,
Companion embedding, profile-theme inheritance, real connection health, publishing
or readback. Those need installed-interface checks. Do not add a fake key/address
to production setup to make the demo work.

Removal: delete only the preview-specific www/vestahome-preview folder you copied.
Do not delete www itself. Close/reload the preview tab. No integration config
entry, entities, dashboard resource or credential was created by this path.

For a local computer-only review without copying anything to HA, the existing
tools/frontend_review.py serves the same demo at http://127.0.0.1:8765/. Stop it
when finished. A physical phone cannot reach that loopback address; this document
does not authorize binding it to the LAN or opening firewall/router ports.

## B. Optional later: installed integration review

This is separate from the static demo and requires approval to modify/restart
the chosen HA instance. The tested baseline is HA 2026.10.1. Other installed
versions need compatibility review before copying code. A private manual copy
does not require HACS or a GitHub token; public distribution remains deferred.

1. Back up HA using the owner's normal procedure. Copy only the package's
   custom_components/vestahome folder into the HA configuration directory's
   custom_components folder. Back up that integration folder first if it exists;
   never overwrite all custom_components. Restart only with approval.
2. Add VestaHome Assistant through Settings > Devices & services > Add integration.
   Choose Playground for a unique virtual board without an address or key.
   Its explicit Publish saves local Current in the integration's private SQLite
   store; it never contacts a board. This is independent of the static demo's
   memory-only fake adapter. Accepted virtual Current changes now animate through
   the shared logical timeline; initial/reconnected snapshots render immediately
   and reduced-motion mode settles the complete accepted board. Both Current
   interpolation and transition Preview are visual simulations, not motor timing.
   Physical-board setup still requires an
   explicit Local API address/key and a successful complete board read. Add a
   verified physical board later through the same setup menu. Sidebar registration
   depends on integration setup; copying files alone does not provide a configured,
   functioning workspace. Neither path grants permission to install or restart.
3. With an actual board later available and separately authorized, enter the board
   connection through HA's UI. Board keys and an HA administration API token are
   different credentials. The static demo requires neither. Never retrieve a
   locally stored HA key; agent-led live work uses only an owner-supplied key.
4. After setup, use the administrator-only VestaHome sidebar workspace. Dashboard
   cards/resources are an explicit additional action documented in FRONTEND.md;
   installation does not edit existing dashboards automatically.

To remove/roll back the integration: remove its config entry through HA's UI
first if created, remove only its explicitly added dashboard card/resource,
then remove custom_components/vestahome (or restore the prior backed-up folder)
and restart with approval. Do not hand-edit .storage or remove unrelated entities,
integrations, dashboards or configuration. The static demo folder is independent.

Official hosting behavior checked 2026-10-16:
https://www.home-assistant.io/integrations/http/#hosting-files
