# Timeline capture navigation

## Single timeline follow-up

The compact fixed-playhead ruler shows available video intervals and jump-frame marks on the same wall-clock scale. Its zoom controls which intervals are visible. Freeze stamps and the additional overview and capture-history rows are hidden. The default timeline height is 105 pixels. Capture selection remains in Recordings and Competition Board.

## Follow-up

The capture buttons were replaced with a chronological history of recorded video intervals and jump-frame marks. Earlier captures stay visible after returning to Live and when another capture is selected, while they remain available in the attempt library. Wall-clock time places recovered captures alongside current ones. The selected interval has an accent outline. Opening a capture remains available from Recordings and Competition Board. The detail ruler and overview continue to seek within the current frozen capture.

- The Captures strip lists recordings with frames, including recordings outside the live buffer. Click a numbered segment to open its pinned replay frame. Drag, scroll, or use the chevrons to browse the strip. A verdict uses its existing colour and the open capture has an accent border and a playback glyph.
- Opening a capture follows the shared path used by the board and recordings list, which updates the active replay, Freeze state, and Projection. The ruler and overview scrub the current replay only. In Live, opening a capture explicitly enters replay, and the live capture service keeps recording.
- The fixed ruler, zoom track, and overview backgrounds update on layout changes. The capture strip updates on changes to the recording list, verdicts, selection, width, or scroll position. Its canvas item pool grows only to visible capacity. Tick updates skip unused hidden items, and overview ticks are reused while their time range stays the same.
- The ruler drag starts at the time under the pointer. The selected zoom now persists across the full supported range of 1 second to 60 minutes.

## Verification

- The full desktop suite passed during implementation. All 33 checks in the final focused run passed, including the ruler, scrolling beyond the visible capture slots, and opening an older capture through a real Tk canvas click while checking the board and Freeze state.
- The windowed synthetic source launch confirmed that video and the timeline appeared and that the capture strip fit in the pane. The capture/export self-test ran at approximately 120 FPS with zero drops and no remaining workers.
- The repository Tk benchmark ran three alternating 600-update trials per implementation at 1280 × 160. The baseline at `f31c9983` had a median of 10.767 ms per update. The revised timeline with 200 captures loaded had a median of 8.546 ms per update, about 21% lower. This measures wall-clock GUI update time. Physical-camera performance and GPU use were outside this check.

The public release is held pending broader Auto Detect validation as previously requested.
