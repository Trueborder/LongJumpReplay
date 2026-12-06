# Competition workflow follow-up

## Operator workspace

The athlete, rotation, input, playback, and timer share one header. The right pane has Captures, Competition Board, and Projection. It no longer duplicates the on-deck information at the bottom. Performance statistics are still collected and available in the footer and Help > Session diagnostics.

The footer keeps statistics and messages on one line. Messages align right when they fit. With less space, the message moves through the available area. At narrow widths the message and statistics move together. A notice receives one complete pass before falling back to the controller status. Hidden footers stop scheduling the animation. Live, frame stepping, Projection, verdict buttons, and decision feedback are left-aligned and compact. At standard scaling the verdict buttons measured 32 pixels tall.

The operating-system Tk menus add Competition and Replay. Competition includes Atletika.cz, the board, the deferred review queue, athlete selection, the timer, and the automatic verdict option. Camera includes opening a video input, calibration, diagnostics, and acquisition pause. Help includes session diagnostics and background jobs.

## Atletika.cz import

The importer reads the registration table as well as result pages. It matches long jump by discipline, handles abbreviated categories, and retains athlete identifiers, categories, clubs, and bibs when present. Its network worker passes data to the Tk thread through a queue. Direct event URLs and IDs cover meetings outside the current public calendar listing. Imported row order comes from the source table and can be verified and edited in the wizard before starting a meet.

Live verification loaded a results event with 46 long-jump athletes and a registration event with 79. The calendar-to-registration route and the actual chooser both loaded and confirmed the 79 entries into an isolated test callback. The chooser check ended in an isolated callback. [ČAS results event](https://online.atletika.cz/vysledky/90886) · [ČAS registration event](https://online.atletika.cz/prihlasky/seznam-prihlasek/92234)

## Competition board navigation

Finishing an attempt advances from the exact athlete and round cell that was completed. It retains the next pending cell, including that round and athlete. A later recording against the same athlete cannot move the completion anchor ahead. Vertical board navigation stays in the same round column and skips ineligible cells. Final-round offsets are relative to each athlete's qualification limit. Clicking a disabled cell cannot silently change the live target.

## Calibration and clear automatic verdicts

Calibration has two stages. The first selects and adjusts board or take-off line handles. Tools contains detection, the current frame and restore. The second explicitly checks the legal and foul sides and saves only after confirmation.

Competition > Save clear automatic verdicts is opt-in and uses the existing authorization and adjudication paths. The selected frame must be available. The analysis must explicitly report clear evidence. The planted-shoe path checks two agreeing views, and the fallback measurement path requires agreement outside its uncertainty band. Inconclusive or mixed evidence stays open for manual judging. Saved automatic verdicts retain their source and may be corrected by the judge before returning to Live.

Four annotated camera-file windows produced three clear valid results and one clear foul. Two windows with no take-off stayed in Review. Automated GUI tests exercise durable automatic saves, manual correction, and an advisory that cannot become an official result. The sample is from one existing 25 FPS camera recording.

## Verification

The full suite passed 346 tests. Pytest reported three intermittent Tk variable teardown warnings. The strict-mode deletion test waits until the attempt finishes encoding, so it checks deletion against a recording the application can actually remove.

The source application ran in windowed synthetic mode and kept capturing during a frozen review. The headless pipeline self-test captured at about 120 FPS, pinned and exported the attempt, and shut down with zero queue drops. The merged layout was visually checked in English/light at standard scaling and Czech/dark at simulated 200% in a 1280×670 client area. Physical competition-camera behavior, ShuttleXpress, Windows per-monitor scaling changes, and the packaged application remain unverified. Production publication remains pending those checks.
