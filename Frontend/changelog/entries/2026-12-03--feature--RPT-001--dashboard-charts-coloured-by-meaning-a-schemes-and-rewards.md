---
date: 2026-12-03
type: feature
title: Dashboard charts coloured by meaning, a Schemes and Rewards nudge, and
  downloads and updates in the Android app
dataIds:
  - RPT-001
  - APP-014
  - APP-015
  - APP-016
  - SUBS-002
  - CMPL-008
  - APP-017
author: Claude
breaking: false
---

## Before

The client's asks of 3 Dec 2026:

- **Dashboard charts:** every bar was the one teal of the brand. Pipeline stages, irrigation systems, lead sources and the monthly targets all looked alike, and nothing moved when the page opened.
- **Schemes and Rewards** sat in the sidebar like any other item, and the client wants people to click them.
- **Overscroll on desktop:** on a Mac trackpad or in Safari, the sidebar and the page bounced past their last item into empty space.
- **Subsidy calculator:** the field unit (crop blocks) came before the head unit. The client wants the head unit first.
- **Export in the Android app did nothing.** Download Excel and every export or PDF download saved a file by clicking a `blob:` link with `download`. A browser saves it, but Android's web view ignores it, and the app had no download handling.
- **Complaint targets** were entered and shown in hours. The client always thinks in days and never needs hours.
- **App updates:** nothing told the Android app a new version was out. Staff heard about it by word of mouth and installed each APK by hand from GitHub Releases.
- **Marketing material pictures:** the client wants a picture on each catalogue item. The backend's `image_url` is "Not built yet (GAP-329)", and nothing accepts an item's picture.

## Now

- **Colours by meaning (RPT-001).**
  - Orders against target: a finished month is green when the target is met, amber at 75% or more, red below that. The running month is blue ("so far") and never red. A key lists the colours on screen.
  - Pipeline: early stages are cool (blue, teal, violet), later ones warm (amber, orange), Won green, Lost red, Dormant grey.
  - Irrigation systems each keep their own colour (Drip teal, Sprinkler blue, Mini Sprinkler violet, Automation amber, Other slate). A system an administrator adds takes a stable colour from its code.
  - Lead sources take the series colours in turn.
  - Each row's label and figure still say what it is; colour is never the only signal.
- **Load animation.** Bars grow in from the left one after another; target markers and sparkline areas fade in; sparkline lines draw themselves. Everything is in CSS and switched off under reduced motion.
- **Schemes and Rewards nudge (APP-014).** Every 7 seconds a soft warm light passes across both items. The gift's lid and bow lift and it turns red and gold; the discount tag swings on its hole and turns gold with a red per cent sign. It lasts about a second, then rests. It stops while you hover or focus the item, doesn't run on the page you're on, and is off under reduced motion.
- **No overscroll (APP-015).** The page, the sidebar and the main pane stop at their ends, with no elastic bounce past them.
- **Head unit first (SUBS-002).** The calculator asks for the head unit, then the crop blocks with their field units.
- **Downloads in the Android app (APP-016).** Inside the app, `saveFile` hands the file to a new native plugin (`PolysilFiles`). It saves the file to Downloads/Polysil (Android 10 and later; earlier versions keep it in the app's own files) and opens it in the phone's app for that file, or the share sheet. A toast says "Saved … to Downloads". An app older than 0.1.4 says "Update the Polysil Sarthi app to download files." The app moves to 0.1.4 (versionCode 5). The browser keeps the download link.
- **Complaint targets in days (CMPL-008).** The form asks for first response and resolution in whole days. They're sent to the backend in hours: 9 working hours a day when "Count working days only" is ticked (Monday to Saturday, 09:30 to 18:30), otherwise 24. Targets show as "2 working days" or "1 day". A target set earlier that isn't a whole number of days still shows in hours. The backend is unchanged.
- **App updates in the Android app (APP-017)**, as the client asked:
  - **The check:** once per launch, inside the app only, with no daily checks. A newer version shows "Version … is ready" with **Install** and **Later**. Later hides it until the next launch.
  - **Where it shows:** the menu shows the installed version and "Install version …"; the bell shows the update as one more item until it's installed. Both bring the banner back.
  - **The install:** nothing downloads until Install. The app asks for Android's "Install unknown apps" once, downloads with a percentage, and checks the SHA-256, that it's this app and that it's newer. Then Android's own **Update** step runs, and the app restarts as the new version.
  - **Required releases:** a required release covers the app with "Update to continue".
  - **Duties:** during a duty nothing installs, required or not, since replacing the app stops the tracker. The banner says to install after the duty.
  - **Older apps:** an app before 0.1.4 can't install by itself. Its **Download** saves the APK through the phone's browser.
  - **Releases:** the release workflow now asks every time whether the release is **optional** or **required** (it won't run on "choose"), plus one line of notes for staff. It publishes `polysil-tracking-<version>-<host>.json` (checksum, size, required, notes) beside the APK. AGENTS.md §11 and `mobile/README.md` say to ask the developer each time.
  - **Backend:** the check calls `GET /app/android/latest` (BE-048) with no sign-in, and stays on the mock until the backend serves it.
- **Marketing material pictures: BE-047** asks the backend to upload, replace and remove a picture per item and send `image_url` on the catalogue. The frontend builds the picker and the pictures once it ships.

## Discussion

- **The 75% line came from us, and the client kept it "for now" (3 Dec).** It only picks the colour. `CLOSE_TO_TARGET` in `features/dashboard/lib/chart-tones.ts` is the one place to change it.
- **Chart motion is longer than 300ms on purpose.** `--duration-chart` (700ms) is the one documented exception to the 300ms rule. Data entering once, on load, reads better slower, and nobody waits on it. Design-System §8 records it.
- **The nudge is ambient decoration**, which §8 allows only rarely. It is limited to these two items, rests 6 of every 7 seconds, and never animates the item you're on.
- **Overscroll can't be checked in this container.** Headless Chromium has no elastic scrolling, and the page measured 900px in a 900px window before and after. Check it on a Mac trackpad.
- **The export fix needs the new app.** The web side ships with the site. The native plugin only reaches phones in APK 0.1.4, which is still to be built and released. Until then, the app asks to be updated instead of failing silently.
- **Days, not a backend change.** The backend keeps `response_hours` and `resolution_hours`, and the frontend converts. Changing the stored unit would have needed a migration for no gain.
- **Why the backend, not GitHub, answers the check.** The client chose a backend endpoint. Phones calling GitHub directly would hit its limit of 60 unauthenticated calls an hour per IP on one office's Wi-Fi. The backend reads the workflow's JSON server-side and caches it. A required release takes effect when published, with no deploy.
- **Silent updates.** Android installs an update without asking only when the app installed its current version itself (`setRequireUserAction`, Android 12+, `UPDATE_PACKAGES_WITHOUT_USER_ACTION`). So the first in-app update shows Android's Update step, later ones may not, and the code handles both. Fully silent installs from day one need device management.
- **0.1.3 phones need 0.1.4 installed by hand once**, since they have no updater. The Download button helps them once the backend serves the check, because 0.1.3 loads the same web app.
- **Google's developer verification** for apps installed outside Play applies in Brazil, Indonesia, Singapore and Thailand since 30 Sept 2026. India has no date yet; a global rollout is reported for 2027. When it comes, the company must register as a developer, or installs and updates will warn or be blocked.

## Files changed

- `src/styles/tokens.css`: chart motion tokens (`--duration-chart`, `--chart-stagger-step`), the nudge tokens (`--nudge-cycle`, `--nudge-shine`, `--gift-red`, `--gift-gold`), utilities `chart-grow-x`, `chart-fade-in`, `chart-draw`, `chart-stagger`, `nudge-shimmer`, `nudge-gift` and `nudge-tag`, their keyframes, and `overscroll-behavior: none` on the page.
- `src/components/patterns/proportion-bar.tsx`: series tones, `seriesTone`, `animated`; its stories show the series tones, the standings and a still bar.
- `src/components/patterns/sparkline.tsx`: the line draws in, the area and end dot fade in.
- `src/features/dashboard/lib/chart-tones.ts` (new): stage, standing, system and source colours.
- `src/features/dashboard/components/dashboard-overview.tsx`, `dashboard-charts.tsx`: colours by meaning, staggered rows, the targets key.
- `src/components/layout/nudge-glyphs.ts` (new), `navigation.ts`, `app-sidebar.tsx`, `app-shell.tsx`: the nudge, and no overscroll on the panes.
- `src/features/subsidy/components/subsidy-calculator.tsx`: head unit first.
- `src/features/complaints/components/complaint-targets.tsx`: days in the form and the list.
- `src/lib/api/save-file.ts`, `src/lib/native/files-plugin.ts` (new): the Android download bridge.
- `../mobile/android/…/files/FilesPlugin.kt` (new), `MainActivity.java`, `res/xml/file_paths.xml`, `app/build.gradle` (0.1.4, versionCode 5).
- `src/lib/data-ids/registry.ts`, `Docs/Data-IDs.md`: APP-014, APP-015, APP-016.
- `Docs/Design-System.md`, `Docs/Tested-Features.md`, `Docs/screenshots/dashboard/`, `Docs/screenshots/app-shell/`, `Docs/screenshots/subsidy/`.
- **APP-017 (web):** `src/features/app-update/` (new: schema, API, queries, bridge, state, hook, banner and required screen, install controls, menu and bell entries); `src/lib/native/updater-plugin.ts` (new); `src/components/providers/app-providers.tsx`; `src/components/layout/user-menu.tsx`; `src/features/notifications/components/notification-bell.tsx`; `src/mocks/handlers/app-update.ts` (new), `index.ts`, `index.test.ts`.
- **APP-017 (Android):** `../mobile/android/…/updates/UpdaterPlugin.kt`, `InstallResultReceiver.kt`, `updates/core/UpdateChecks.kt` (new, with `UpdateChecksTest.kt`); `MainActivity.java`; `AndroidManifest.xml`.
- **APP-017 (release):** `../.github/workflows/android-apk.yml`, `../mobile/README.md`, `AGENTS.md` §11.
- **Records:** `src/lib/data-ids/registry.ts`, `Docs/Data-IDs.md` (APP-017); `Docs/Plan.md` §9.2; `Docs/Tested-Features.md`; `../docs/Backend-Tasks.md` (BE-047, BE-048).

## Tests

- `features/dashboard/lib/chart-tones.test.ts`: met, close, behind and no target; the running month is never behind; system colours are stable; neighbouring sources differ; every stage has a colour.
- `components/patterns/proportion-bar.test.tsx`: the tone's fill grows in, the marker fades in, and `animated={false}` keeps it still.
- `features/dashboard/components/dashboard-charts.test.tsx`: an 82% month is amber, the running month blue, and the key lists both.
- `components/layout/nudge-glyphs.test.ts`, `navigation.test.ts`: the gift's and tag's parts are named, and only Schemes and Rewards carry a nudge.
- `features/subsidy/components/subsidy-calculator.test.tsx`: Head unit comes before the crop block.
- `features/complaints/components/complaints-remedy-ui.test.tsx`: targets show in working days, and a target set as 2 and 4 days replaces the one in force.
- `lib/api/save-file.test.ts`: the browser clicks the link; the app gets the bytes and says where they went; an old app asks for an update; a failed save says so.
- Screenshots of the dashboard, the nudge frame by frame and the calculator, before and after, in light and dark.
- Not run here: the Android build (no Android SDK in this container; the Android workflow builds it on the pull request), and a Mac trackpad for overscroll.
- `features/app-update/lib/update-state.test.ts`: newer is optional at or above the minimum and required below it; nothing when current, with no release, or before the check; an app with no updater counts as 0.1.3.
- `features/app-update/components/app-update.test.tsx`: the banner and Later; nothing when current; Install sends the release's link, checksum and version and then waits on Android; Android's permission first; a damaged download with Try again; "Update to continue" when required; nothing installs during a duty, required or not; Download for an app with no updater; the bell entry brings the banner back.
- `mocks/handlers/index.test.ts`: only `/app/android/latest` stays mocked in partial mode.
- `UpdateChecksTest.kt`: https-only links, the SHA-256 and its comparison, the percentage, and only a newer build of this app.
- The workflow's JSON step run locally on a dummy APK. Not yet: an update installed on a phone (no Android device here), and the release workflow end to end.
