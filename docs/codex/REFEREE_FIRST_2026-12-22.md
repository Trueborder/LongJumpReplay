# Referee-first workspace (Proposal B)

## Decisions and behavior

- New installations open a replay-only workspace with the history panel collapsed, a compact timeline and optional competition management. Existing preferences remain usable. View > Focus on replay applies the display preset.
- Manual pinning works with or without a roster. Automatic detection stores an unassigned candidate and advice, without changing the open review or producing a durable verdict. History and manual association retain the original clip.
- Verdicts require the selected, displayed frame to match the retained frame's index and timestamp. Administrative entries have a distinct scope. REVIEW keeps the selected attempt pinned. The operator can reopen historical footage and correct a verdict, with prior frame and evidence references in the journal and JSON export.
- Evidence images and metadata are durably written before the verdict event. A failed write leaves the previous ruling and pin available for retry. The journal is authoritative on reconciliation. Packages include the available recording/index and previous evidence revisions, with an asset inventory and hash checks.
- Capture-time calibration is restored on review and cannot be edited there. Legacy footage lacking calibration retains its unknown reference state. Late timeline clicks pin the requested retained moment, while expired footage is rejected and live ruler drags do not pin.
- Generic roster import and result export are optional. The published ČAS AK2 XLSX start-list sample imported its two populated rows with zero issues, in workbook row order. No external athlete information was retained after checking the sample. Licensed AK2 result exchange and live synchronization have no verified interface contract.
- The optional competition 4K/120 readiness setting checks delivered resolution, rate, retention and drops without changing the configured evidence quality. Sustained physical 4K/120 qualification and the packet-native retention experiment remain outstanding. Prior physical 1080p/120 and 4K baseline measurements are in the audit.

## Validation and release boundary

The audit baseline was df983fe76ff2811f3871065cfbf58ad0c889aa8a. Development uses an isolated worktree to protect the existing checkout. The full source suite passed 366 tests. Packaging passed its 255 non-GUI and 111 GUI cases, source and frozen self-tests, and installer construction. A further focused run passed 50 cases after the final review-navigation change. A fresh-config source self-test delivered and retained 120.5 FPS with zero queue drops. The frozen self-test delivered and retained 121.2 FPS with zero queue drops.

A read-only numeric physical DirectShow run at index 2 measured 1920×1080 with 120.0 delivered and retained FPS across an eight-second steady interval, zero queue/source drops and no remaining workers. No physical footage was exported or persisted. An isolated 1000×650 synthetic workspace smoke completed REVIEW, correction, and evidence-package verification (seven assets). The measured canvas was 990×354 at the normal startup entry and 990×395 at direct MainWindow startup, with 46–48 pixel primary controls. This improves the audited congested layout but does not attain the 454-pixel reference wireframe height.

Live licensed AK2 round-trip, physical ShuttleXpress, officials' usability trial and designated-event 4K/120 qualification require their respective devices, license and field conditions. Proposal C is a separate architecture experiment contingent on measured limits of Proposal B.
