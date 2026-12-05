# Desktop Settings audit

## Baseline and defects

- Source baseline 2a036a2e. Live Tk measurements in Czech and English used a 720 × 460 Settings window for all eight tabs. The first cold Windows camera tab took 1.27 seconds when the PnP inventory had not been cached. First search took 297–354 ms, and Apply from General took 271–347 ms. Both built all unopened tabs synchronously.
- Opening Judging before Camera tried to access evidence controls that had not been created. Editing one setting moved the Restore defaults button because the dirty indicator was packed ahead of it. Roster overrides used a stale list after editing counts or default attempts. The application forcibly restored several panels on launch, overriding saved visibility. The timeline sash treated separator height as content height.
- The two verdict switches had overlapping runtime gates. The export codec field had no effect on the standalone attempt export, which copies the retained encoded file. Display-only performance presets could overwrite a pending manual JPEG quality edit. Shortcut capture treated Escape as a new shortcut, and Settings could lose its modal grab when another settings window closed.
- The real camera names registered in Windows did not correspond to capture-backend indices. The integrated camera appeared on native Media Foundation index 0 while the PnP list put the IR label first. Show the selectable input index and explain that order varies by backend.

## Changes

Camera discovery runs off the Tk thread and starts only when the camera tab is visited. Searching opens its own results area immediately and indexes unopened sections in small Tk batches. Applying settings reads the controls that exist and preserves values from unopened tabs. The initial page leaves the glossary collapsed and setting rows reserve explanation text for useful information. Buttons keep their positions as the dialog becomes dirty. Search, roster and shortcut tables have scrollbars.

Judging owns its own evidence controls and a single manual verdict switch. The unused export codec control is hidden while legacy config remains compatible. The roster follows group and attempt changes while preserving the selected athlete and scroll position. Advanced exposes the existing recovery and competition-package switches. Camera options inactive for file input are disabled. Performance presets leave pending JPEG edits and stored recording quality intact.

The main app applies fullscreen immediately, keeps saved panel visibility on startup, and skips unnecessary theme/layout rebuilds or input-service restarts on unrelated settings. Camera restart waits for an accepted retention choice and for the current capture session to stop. Modal help, diagnostic and shortcut actions return the grab to Settings.

File playback uses the video's own frame rate as its performance target. A 25 FPS file previously triggered the low-FPS warning against a saved 120 FPS camera setting. Physical and synthetic sources continue to use their configured target.

## Hardware checks

Windows reported two connected camera devices and no Contour ShuttleXpress. For 640 × 480 at a requested 30 FPS, DirectShow on indices 0 and 1 returned a frame and reported around 30 FPS. Native Media Foundation worked on index 0. ANY worked on both indices using the backend shown in diagnostics. An explicit MSMF probe on index 0 exceeded the eight-second probe limit, and index 1 failed to open. Native Media Foundation and its MSMF fallback also failed on index 1. DirectShow negotiated YUY2 and NV12 when MJPG was requested, so a valid FOURCC setting does not imply hardware support. This check acquired frames in memory without saving camera images.

A real ShuttleXpress jog, ring and button pass remains open. Button mapping and HID packet behavior can be exercised with software fixtures, but a physical controller is needed for the final device check. Licence reads and local UI checks do not change the installed entitlement or simulate a real purchase.

## Validation on 4–5 December 2026

- Changed 82 individually exercised settings through their Tk controls and saved and reloaded each resulting config in an isolated folder. This establishes persistence and validation, with operational tests below for the settings that need another component.
- A windowed synthetic run applied language, theme, view layout, status bar, competition count, timer, digital board guide, preview profile and competition export. It then exercised strict Freeze, live return after a verdict, distance and wind, raw PNG plus JSON evidence and both ZIP exports. Camera diagnostics and the tutorial returned focus to Settings. The capture/export self-test also passed.
- A 720 × 460 Tk probe in English and Czech at standard, 150% and 200% simulated Tk scale found that the single row of performance-profile buttons exceeded the Czech advanced page at 200%. The English licence page could also request more width than the viewport. The profiles now run across two rows and the licence copy wraps. The same probe then found all eight tabs reachable and no horizontal overflow in any page. Saved views remain hidden across startup.
- In the matched dialog-only timing exercise, applying an edit from General dropped from 271–347 ms to 1.5–1.7 ms and left the other seven pages unbuilt. Camera tab construction was 108–139 ms with device enumeration outside the UI callback. The first search results view painted in about 10–11 ms, and the full first index/results took about 0.49 s while Tk yielded between sections. Refining a query still showed isolated 157–433 ms render stalls in one run. These measurements cover the Settings dialog in Tk, with Windows event and render variance.
- ShuttleXpress packet simulation checks jog, ring, and button press/release routing. Settings rejects duplicate button actions instead of silently dropping a mapping. The USB device inventory had no connected Contour controller, so physical input remains unverified.
- On the existing camera clip, enabling Auto Detect from Settings opened the foul for review. A manual Foul verdict returned to Live. The next valid attempt was recorded in Live on two repeated runs. One earlier run left the valid advisory pending in replay and its cause remains unconfirmed. The final run measured 25.0 FPS against the file's 25 FPS target and showed no false capture warning.
- Cancelling the real restart retention dialog returned its modal grab to Settings. The restart test confirmed that the replacement process is launched only after capture stops.
- The final desktop suite passed all 336 tests. The synthetic 120 FPS capture/export self-test completed with no worker threads left running.

The production detection validation dataset and packaged desktop verification remain open. No installer or signed update was published during this settings audit.
