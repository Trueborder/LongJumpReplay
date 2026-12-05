# Replay and judging workflow

## Operator workflow

- Replay controls and verdicts share the row below the timeline. Verdicts are on the right. If the side panel leaves too little room for both groups, verdicts stay right-aligned on the next line. Projection handles evidence review and calibration. The verdict buttons stay disabled during the short automatic slow-motion sequence.
- Auto Detect freezes each classified attempt on its detected frame, including Valid, Foul and Review. The camera continues to capture and a new take-off can replace the displayed replay.
- **Record automatic verdicts** is off by default. When enabled with competition judging, the app records a clear Valid or Foul on the detected frame if the attempt still belongs to the selected athlete and the frame can be read. The result is stored as `auto_detect` and the referee can correct it. An uncertain advisory leaves the verdict pending. The roster advances when the referee returns to Live or enters a manual verdict, according to the existing advancement policy.
- In replay, frame commands and timeline seeking use the shared replay cursor. In Live, frame commands move only the visible saved projection. Scrubbing the Live timeline leaves the live playhead active. The projection preserves its last review frame and fades to grayscale in about 180 ms by default. Its status identifies the previous capture in either colour mode. Rendering still uses the existing decoded/projection frame cache.
- **Start timer on return to Live** is off by default. When enabled, returning from an attempt restarts the full configured duration. Freeze stops the timer and an unsuccessful Freeze or blocked Live transition leaves timer state intact.
- The open recording row shows a coloured selection and playback marker. The board follows that exact capture, including when another capture occupies the same athlete slot. The timeline and Freeze/Live control show the same replay state. The announcer helper uses the opened athlete for an active review and identifies the Live athlete separately when reviewing a completed recording.

## Stable projection viewport

- The caption and native determinate progress bar occupy fixed space above the projection. Slow-motion text, an advisory and loading feedback use that same space. Ordinary frame changes preserve the image bounds and centre at the current panel size.
- Projection keeps the last image and its caption during brief decoding work. A slower request shows progress and identifies the held frame while the worker prepares its replacement. Tk installs the new image before releasing the previous one. A completed request with no usable projection shows the corresponding error.
- Frames in the same attempt share the rectification based on its pinned frame. Source capture timestamps stay in memory after encoding, so seeking matches the same captured frame in replay and projection even when the file uses an average FPS.

## Validation and release status

- The existing 25 FPS camera-file fixture includes a previously annotated Foul and Valid. Both were classified as expected, saved with source `auto_detect`, and held in replay after slow motion. Returning to Live started a fresh 47-second timer. The previous projection faded and stepped independently of the live camera and timeline.
- The source launch with `--synthetic --windowed` kept the controls in one row with the default sidebar at the 1100 × 700 window minimum in English and Czech. A manually narrowed 480 px replay pane kept the buttons visible across two rows. The synthetic 120 FPS capture/export self-test also passed.
- All 339 desktop tests passed. The suite covers the shared frame cursor, Live-only projection stepping, both projection colour settings, automatic versus manual verdicts, the timer, the board and the announcer helper.
- The broader set of physical camera setups in [the detection dataset guide](../../validation/README.md) remains open. This source change has no production installer or signed update.

The viewport follow-up was checked with delayed frame rendering, automatic slow motion, Freeze/Live, cached frame stepping and an irregularly timed clip. In the 25 FPS camera-file exercise, the panel displayed 38 images across the two attempts without an empty update or a viewport resize. The windowed synthetic launcher and the capture/export self-test also passed.

The final full suite passed 339 tests. The first run saw a timing failure in the timeline show/hide test. That test passed in isolation and in the full rerun.
