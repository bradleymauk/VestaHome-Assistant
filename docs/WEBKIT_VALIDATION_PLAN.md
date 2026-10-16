# WebKit and Apple-device validation plan

Assessment date: 2026-10-16. HA-003 owns this work; TODO.md owns its priority and
passing evidence. This is an admission plan, not an installed browser or a Safari
support claim. FRONTEND.md owns user-visible behavior and the native-device checklist.

## Recommendation and evidence boundary

Add Linux WebKit as a third required engine after artifact and system-dependency
review. It offers an independent rendering/input implementation for this
mobile-first editor without needing a live HA instance, a real key or a board.
Reuse the installed synthetic HA cases; do not create a parallel mock-only suite.

Playwright explicitly uses a patched WebKit build, not branded Safari. Its build
can precede the version shipped by Apple, and Linux/macOS platform behavior can
differ. An iPhone device descriptor simulates viewport, user agent and touch
capabilities; it does not run iOS, its software keyboard or VoiceOver. Therefore:

- Linux WebKit verifies that pinned engine on Linux, including responsive layout,
  DOM editing, focus, themes and the authenticated HA command boundary.
- Safari and the HA Companion app require separate recorded checks on an actual
  supported Apple device. A Safari result is not automatically a Companion result.
- Native keyboard/IME, real paste UI, keyboard occlusion, orientation and spoken
  output remain device checks even if every automated engine passes.
- No minimum Safari/iOS support version is inferred from HA's own browser targets,
  Playwright's engine version or a mobile user-agent string. Record actual tested
  versions before making a support claim; broad legacy-browser support is not
  introduced by this plan.

## Admission and implementation sequence

1. Keep Playwright 1.64.0 and the existing Python/Node graph. Its exact reviewed
   browsers.json selects WebKit revision 2370, browserVersion 27.2 for the proposed
   Ubuntu 24.04 x64 lane. Record version-specific registry/nativeDeps sources;
   metadata selection alone does not approve a binary or its license.
2. Review the exact official Ubuntu archive without executing it: download and
   final redirect, size, SHA-256, complete entry inventory, executable/launcher,
   embedded notices and license obligations. Preserve all notices and restrict
   use to disposable developer tests, not HACS redistribution. No floating
   `playwright install`, global browser or automatic fallback download.
3. Review the `pw_run.sh` launcher and its GTK/WPE selection, child executables,
   required environment and bundled libraries. Inspect the actual archive's root
   layout and links rather than assuming Firefox's single-prefix executable
   layout. Existing path/link/duplicate/expansion checks must not be weakened
   globally. If legitimate links are necessary, design narrowly contained link
   admission and escape-chain tests before extraction; otherwise fail closed.
4. Inventory the disposable Ubuntu runner's prerequisites against pinned
   nativeDeps.ts before launch. WebKit lists GTK4, ICU, GStreamer and additional
   libraries beyond the existing lanes. Missing packages require a reviewed,
   explicit CI-only package/provenance plan, or the lane remains blocked. Do not
   automatically run broad install-deps, change Windows, add WSL/Linux locally,
   or use the owner's machine as a browser dependency installer.
5. Extend the existing review validator, bootstrap, engine fixture and admission
   regressions to require exactly one reviewed binary per configured engine.
   Retain hash-before-extraction, bounded archives, safe roots and refusal to
   overwrite an existing installation. Keep one HA installation fixture owner,
   fresh contexts, strict error capture and deterministic cleanup.
6. Run all existing 22 cases per engine: 66 total at this assessment's test count,
   not a permanent fixed count or permission to drop cases. Retain desktop/390px
   layout, editing/history, atomic synthetic paste/composition, lifecycle/focus,
   Current/Preview separation, fake explicit Send and actual HA profile theme
   picker/mode/persistence/reset coverage. Any engine-specific event fixture must
   prove its supplied payload before dispatch and preserve product assertions.
7. Preserve the unprivileged loopback-only network namespace, exact-origin routes,
   synthetic authentication, fake board I/O and strict warning/no-skip gates.
   Failures must be investigated, not hidden by force-clicks, swallowed script
   errors, browser skips or a weaker network policy. No live HA access is needed.
8. Measure bootstrap and suite duration in hosted CI. The current isolated job
   budget is 15 minutes. Do not preemptively raise it or relax operation timeouts;
   if measured execution needs separation, retain equivalent required gates and
   isolation in each job. Record the tested commit, exact engine and hosted run.

## Actual-device follow-up

Use FRONTEND.md's existing seven-point checklist in a separately approved
disposable environment with fake board I/O. Test Safari and, if intended for use,
the HA Companion app separately; record OS, browser/app, keyboard/IME and VoiceOver
versions. Current CI is loopback-only and cannot be reached by a physical phone.
This plan does not authorize opening its ports, installing on live HA, retrieving
a stored key or accessing a production profile. A reachable disposable test setup
and owner/device participation must be arranged explicitly first.

## Primary sources reviewed

- https://playwright.dev/python/docs/browsers#webkit
- https://playwright.dev/python/docs/emulation
- https://raw.githubusercontent.com/microsoft/playwright/v1.64.0/packages/playwright-core/browsers.json
- https://raw.githubusercontent.com/microsoft/playwright/v1.64.0/packages/playwright-core/src/server/registry/index.ts
- https://raw.githubusercontent.com/microsoft/playwright/v1.64.0/packages/playwright-core/src/server/registry/nativeDeps.ts
- https://companion.home-assistant.io/docs/troubleshooting/faqs/

No WebKit artifact has been admitted, installed or executed by this assessment.
