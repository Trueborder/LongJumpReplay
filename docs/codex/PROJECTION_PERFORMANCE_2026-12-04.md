# Projection performance audit

## Setup

Windows, Intel Core i5-11400T with 12 logical processors and UHD 730. The desktop source app used a recorded 1920 × 1080 camera file at 25 FPS, 100% preview scale, a 60 Hz preview limit and no capture frame skipping. Auto Detect was off to isolate the replay workflow. The same script ran 30 alternating frame-step commands 145 ms apart after warm-up, followed by exporting the existing recording. Process CPU is shown in units of one logical core. Peaks use approximately 100 ms CPU samples. GPU Engine counters were sampled once a second.

The baseline was commit b6e3f5c0. Two baseline runs preceded implementation. The matched CPU/GPU comparison used that archived commit and repeated the same actions. The timing for a step starts at the command and ends after the matching projected frame is presented by Tk. A request replaced by a later command does not count as a displayed step in the matched comparison.

## What consumed time

- The opening projection rendered its slow-motion window in 0.40–0.82 s in the baseline runs. Manual steps then attempted to rebuild the same geometry 19–28 times per sequence. Computing the same background median took 3.5–3.6 s of CPU time in each sequence. This dominated stepping. A single perspective warp took up to about 12 ms during the first two baseline step runs.
- The largest individual measured background action was automatic MP4 writing after Freeze. It took 1.43–2.17 s elapsed with concurrent capture running. Around 75 JPEG encodes took roughly 0.59 s of measured thread CPU in each of the first three-second Live samples. Scope timings nest, so the JPEG decode contribution inside MP4 writing must not be added to the total MP4 span.
- Periodic sidebar updates were still rebuilding Recordings, asking the thumbnail worker for existing files, and refreshing the Competition Board even when those views were hidden. The replay/camera pipeline and recording collection still serve the operator while the sidebar is hidden.
- The Windows counters exposed per-engine values for the desktop compositor, but did not expose a counter instance for the Python app PID. Those data cannot attribute GPU cost to individual app actions. CPU and rendered-frame measurements support the projection diagnosis.

## Matched performance

| Metric | Baseline | Final |
|---|---:|---:|
| Frame-step mean CPU, logical cores | 1.85 | 0.73 |
| Frame-step peak CPU, logical cores | 4.72 | 1.90 |
| Frame-step requests that reached the display | 1 / 30 | 30 / 30 |
| Frame-step median / p95 among displayed responses | 255 ms for the one displayed step | 5.1 / 7.4 ms |
| Repeated background calculations while stepping | 28 | 0 |
| First projection render elapsed | 403 ms | 269 ms |
| Cold projection phase peak CPU, logical cores | 4.35 | 5.28 |
| MP4 write elapsed after Freeze | 1.43 s | 1.45 s |
| Competition Board refresh calls during hidden Freeze phase | 11 | 1 |

A separate intermediate optimized run also presented 30/30 steps, with a 5.2 ms median. The final run captured 582 frames with zero capture queue drops. The lower average CPU during stepping comes with a short CPU peak on the first cold projection. In the final capture the highest desktop-compositor engine sample was about 0.6% during the measured actions. It reached 4.1% in the intermediate repeat. There was no matching GPU Engine counter for the Python app PID in any of the paired runs.

The raw CPU samples, GPU CSV and the benchmark driver are in the local Windows temp folder under ljr-projection-perf-2026-12-04. The paired run folders are before-gpu and after-final.

## Changes and trade-offs

- The decision frame's background and projection geometry are prepared once for the current attempt and calibration. The byte-wise median of up to three background frames preserves the same values. A single worker prioritizes the selected frame and caches neighbors up to 0.2 seconds in each direction. At 25 FPS that is up to five frames per side. The rendered-frame cache is limited to 96 MiB and retains one active attempt's geometry. Selecting another attempt or changing calibration drops the cache context. Stale work stops between frames. Cached frames still carry their source timestamp for judging.
- The first frame outside that cache can still need decoding and rectification. Opening a cold projection can briefly increase CPU use as the adjacent frames are prepared. The source recording quality, frame rate and export format are unchanged.
- Periodic refreshes now skip hidden recording and board widgets, and thumbnail generation waits for Recordings to be visible with the default hidden-panel performance setting. Explicit operator and competition updates still keep the relevant state current.
- One recorded-file benchmark ended with a Windows native access violation during shutdown. The file-capture stop path previously called decoder release from the stopping thread while the capture thread could still be reading. It now signals the reader to stop and leaves release to that reader thread. A controlled test holds a decoder read across stop to verify the ownership and timeout.

## Further options

1. Limit concurrent MP4 encoders or defer a new encode during interaction. This trades an earlier MP4 for a steadier foreground UI and can leave more raw packets in RAM while waiting. Benchmark retained recordings and shutdown before changing it.
2. Offer a lower preview refresh rate or scale for slower PCs. This can reduce image conversions and redraws with the same original evidence and exports. The displayed preview would be less smooth or less detailed.
3. Compare a separate projection decoder or sequential decode-ahead if jumps outside the cache remain slow. This could reduce contention with the main replay decoder at the cost of another decoding context, buffers and additional complexity.

## Additional checks

A separate 640 × 360 camera-file run at 25 FPS exercised Auto Detect with Projection hidden. The verdict-analysis worker took 392 ms for a foul and 372 ms for a valid attempt. This isolates a single analysis call and does not measure continuous monitor cost or imply the same timing at other input sizes. Both advisories agreed with earlier visual checks.

All 327 desktop tests passed. The windowed synthetic scenario verified cached frame identity in both directions with no progress bar on a hit. The capture/export self-test passed. Twelve start/stop cycles on the original 1080p camera file left no capture workers running. The work was verified from source with existing footage and a synthetic input. Physical-camera and packaged production validation remain open.
