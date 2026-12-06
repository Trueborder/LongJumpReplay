# Judge workspace refinement

The desktop now presents the reviewed athlete, live rotation, current evidence and official verdict controls in the two-pane Tk workspace. New configurations enable the competition banner. Explicit visibility preferences in saved configurations continue to apply.

## Implementation decisions

- The competition header reads the athlete identity from the attempt's saved adjudication record when available. It uses the live rotation for runway and on-deck context and uses group, bib, category, round and attempt data when available. Setup remains in the File menu during an active review.
- The toolbar shows input, acquisition, capture processing, playback, competition and timer state independently. Capture readiness requires incoming video and buffered frames. Diagnostics retain capture and buffer FPS, duration, RAM, drops, cache and controller status.
- Valid and Foul share equal-sized controls. Defer Review uses the existing decision handler. Shortcut labels come from user-configured bindings. Not decided appears as a review status and remains an explicit reset via the existing shortcut and recording or Board action.
- The evidence canvases use a thin neutral border. Takeoff Assist uses neutral review feedback and calls its metric a detection score. The full-screen top-down review uses the same advisory vocabulary and shows the result directly when ready.
- The single timeline reuses existing canvas items. Review time uses the selected takeoff candidate as its origin when available and falls back to Freeze. It shows recorded spans, analysis windows, candidates, and user markers. The Projection tab identifies its actual retained frame while a newer one loads, preserves the existing independent live reference, and uses the existing playback cursor during linked replay.
- The native ttk palette and widget styles provide light and dark states. DPI-aware verdict controls compact vertically on short, highly scaled windows. At narrower widths the playback and verdict groups stack. Captures exposes an overflow menu and a horizontal scrollbar when navigating its full data table.

## Verification

- All 341 pytest checks passed. The source GUI launched through the application entry point in windowed synthetic mode, froze an attempt, kept capturing during review, returned to Live without a mandatory verdict, and closed successfully.

- Source self-test captured at 120.4 FPS and encoded at 60.2 FPS with zero drops under its existing decimation setting. It pinned and exported the attempt and reported no remaining workers.
- The simulated layout matrix used 1280×670, 1366×718, 1920×1030, 2560×1390 and 3840×2110 client areas to allow for Windows chrome and the taskbar. Four Tk scaling settings from 100% to 200% were tested at each size. The matrix checked both viewports and all three verdict controls during synthetic review. English/light and Czech/dark both rendered, including a visual check at the smallest client size and simulated 200% scale.
- The screenshots are matched source builds using the same synthetic format, roster and seeded 90% advisory. They demonstrate presentation only. The detector was not asked to generate the seeded score.
- Windows per-monitor scaling changes, the competition camera, ShuttleXpress and the frozen Windows installer remain unverified. Device enumeration found no Shuttle controller. The production release remains pending the documented hardware and installed-runtime checks.

## Performance sample

Three five-second live synthetic runs per build on the same Windows i5-11400T host at 1280×720 and 120 FPS, with every frame retained. Values are medians. CPU is expressed as a percentage of one logical core. The sample covers source execution in Live mode and does not measure detector throughput or human decision time.

| Metric | Baseline | Refined |
| --- | ---: | ---: |
| Captured FPS | 119.85 | 120.00 |
| Encoded FPS | 119.85 | 119.97 |
| Queue drops | 0 | 0 |
| CPU on one logical core | 174.5% | 137.8% |
| UI tick p95 | 1.21 ms | 1.39 ms |

## Modified files

| Files | Purpose |
| --- | --- |
| `src/main_window.py` | Athlete header, state and verdict presentation, responsive layout, projection caption, recording actions |
| `src/theme.py`, `src/config.py`, `src/i18n.py` | Shared light and dark styling, new-configuration banner default, English and Czech wording |
| `src/video_canvas.py`, `src/timeline.py`, `src/top_view_projection.py` | Evidence chrome, pooled timeline tracks, neutral independent projection review |
| `tests/test_main_window_gui.py`, `tests/test_projection_tab_gui.py`, `tests/test_theme_gui.py`, `tests/test_timeline_gui.py` | Operator workflow, layout, feedback, and timeline checks |
| `tests/test_top_view_projection.py`, `tests/test_top_view_projection_gui.py`, `tests/test_video_canvas_gui.py` | Neutral projection feedback and retirement of tests for the removed advisory effects |
| `PROJECT.KNOWLEDGE.md`, `docs/codex/HANDOFF.md`, this note | Architecture and verification handoff |

## Evidence

Local artifacts are in the Codex visualizations directory for chat 01a24ae8-41fb-72d2-bc6b-fbb3bb4c807b. It contains the paired screenshots, the smallest-window screenshot, the matrix log and the synthetic workspace benchmark.
