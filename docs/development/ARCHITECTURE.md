# Architecture reference

## Staged Windows-native architecture

The Python process below remains the production implementation during migration. The parallel `native/` .NET 10 solution enforces these boundaries:

- `LongJumpReplay.Core`: UI-independent replay state and bounded frame retention.
- `LongJumpReplay.Video.Windows`: `IVideoSource`, synthetic validation source, and the isolated Media Foundation camera boundary.
- `LongJumpReplay.Infrastructure`: backward-compatible JSON loading and atomic persistence primitives.
- `LongJumpReplay.App`: WPF presentation and keyboard commands; no capture loop runs on the dispatcher thread.
- `LongJumpReplay.Tests`: dependency-free executable regression gate.

The native preview proves the synthetic Live/Freeze/Replay slice. `MediaFoundationCameraSource` also implements friendly-name enumeration, CPU BGRA delivery, monotonic timestamps, real-time latest-frame acquisition, bounded disposal, and operator selection with synthetic fallback, but it has not been exercised against physical hardware. The Python camera pipeline remains authoritative until native mode negotiation, buffering, encoding, reconnect, and hardware tests pass.

The authoritative product and engineering rules are in `PROJECT.KNOWLEDGE.md`. This document is a compact module and responsibility map.

## Process model

The app is one Python process with a Tkinter GUI thread and several bounded background workers.

```text
Tk main thread
├─ MainWindow and widgets
├─ playback state
├─ timeline/model updates
├─ queue polling
└─ shutdown coordination

Background workers
├─ capture
├─ JPEG encoding
├─ attempt collection/indexed JPEG archival
├─ latest-request replay seek
├─ export
├─ Take-off Assist
└─ Shuttle HID polling
```

## Ownership boundaries

- `CaptureEngine` owns camera/source lifecycle and frame ingestion.
- `TimeRingBuffer` owns rolling JPEG packets and memory/time eviction.
- `AttemptManager` owns preserved attempt media and cache lifecycle.
- `PlaybackController` owns Live/Replay navigation state.
- `CompetitionSession` owns athlete/round assignment and advancement.
- `MainWindow` orchestrates the above and should not become the owner of low-level encoding or capture logic.

## Main object creation

`app.py` loads `AppConfig`, creates the Tk root, and creates `MainWindow`. `MainWindow` creates the ring buffer, capture engine, attempt manager, playback controller, competition session, UI components, hotkey router, and optional Shuttle poller.

## Attempt lifecycle

```text
create_attempt
→ snapshot pre-roll
→ collect post-roll
→ atomic indexed MJPEG AVI commit (original JPEG packets)
→ READY
→ optional decision/evidence/export
→ retention cleanup or manual deletion
```

`rotation_completed` and `counts_for_rotation` determine competition progress independently of media readiness and verdict.

## GUI update discipline

`MainWindow._tick()` is a presentation loop, not a capture loop. Keep it cheap. Status, attempts, timeline, and preview each have independent effective refresh limits. Hidden/minimized/menu/window-interaction states reduce work.

## Persistence

- Config: JSON, atomic replace.
- Attempt metadata: JSON sidecars in temporary cache.
- Attempt video: indexed MJPEG AVI containing original compressed packets; oversized or mixed-resolution clips use the configured compatibility encoder and record a warning. Existing MP4 and AVI recordings remain readable. Full ZIP export streams the existing recording, while time-range export uses the established compatible encoder.
- Evidence: raw and annotated PNG plus JSON.
- Event package: optional export bundle.

## Refactoring direction

`src/main_window.py` is the current integration hub and is large. Future refactors should extract controllers by domain while preserving tests:

- `CompetitionController`
- `AttemptReviewController`
- `CalibrationController`
- `ApplicationLifecycleController`
- `ExportRecoveryController`

Do not perform a wholesale rewrite. Extract one behavior with tests at a time.

## Proposal B video pipeline

Capture preserves application sequence, source sequence and native timestamp ticks when the backend exposes them. The high-frame-rate path uses two JPEG workers, or three at full HD on hosts with at least eight logical CPUs, and publishes completed packets in acquisition order. Raw queue admission uses the configured count and a conservative memory cap; dropped frames remain visible. Native shared-memory publication marks a slot unavailable before rewriting its contents. The native helper is still a latest-frame source and can skip frames; its sequence gaps are now visible.

Pinned clips are committed atomically to standard indexed MJPEG AVI without a second JPEG decode/encode. Capture timestamps and sequence arrays are persisted in the sidecar. A saved attempt's original JPEG can be decoded directly by index, while older recordings use a bounded legacy decoder pool. Decoded cache is globally capped at 128 MiB plus active frame ownership; the attempt manager limits independent writes and rejects additional freezes under pending-packet pressure while keeping already pinned evidence.

The saved-attempt seek worker coalesces outstanding requests and only supplies the current generation. Tk remains the only widget owner. Manual verdicts require the current displayed frame. Projection motion uses its synchronized immediate frame path so source and projected frame remain aligned. A latest-only preview worker prepares viewport-sized RGB pixels outside Tk; the canvas uses prepared pixels only for matching neutral view geometry, retaining its original interactive crop path. The default Balanced preset renders preview and timeline at 30 Hz, with native capture and retained cadence unchanged. The application limits OpenCV's native internal pool to two threads before startup to reduce oversubscription. Preview rates and queue-draining deadlines are independently governed. Shutdown clears the rolling capture buffer only after capture workers stop and retained attempts have been finalized.
