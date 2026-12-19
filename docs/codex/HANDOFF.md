# Desktop workflow handoff — 2026-12-19

Work is in progress on branch `codex/desktop-workflow-2026-12-19`, based on `8bb38bf5`. The original checkout contains unrelated local work and was not modified. No desktop release has been made.

- Calibration refreshes the latest frame every second without clearing points or interrupting detection. The camera/file selector requested for the wizard remains unimplemented; input changes currently use the existing Camera menu and require a restart.
- The technical header hides the redundant input and state lines; the timer, pause, clock and playback mode remain. Visual review on actual screen sizes is still needed.
- Normal and update-triggered close no longer display the retention dialog. All session categories, including unfinished files, are retained. The bounded worker shutdown remains in place.
- Existing export actions were moved into an Export menu. The requested batch-export dialog, destination and duration controls remain unimplemented; current exports copy complete recordings.
- Existing tests cover round-major ordering, clicked board cells, optional verdicts and advance on returning live. A complete audit of automatic detection, reassignment, old-attempt review and evidence retention in all combinations remains open; no broad claim of correctness or defect-free operation is made.
- The full pytest suite passed during implementation; a focused final run of calibration, close, header and competition tests passed. Synthetic self-test passed. The separate synthetic GUI launch ran, but the scripted close could not locate a window and the process was terminated; actual interactive GUI shutdown, physical camera, controller and packaged EXE remain unverified. No update, installer or deployment was attempted.
