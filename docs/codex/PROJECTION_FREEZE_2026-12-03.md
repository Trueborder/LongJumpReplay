# Top-down Projection and Freeze follow-up

The cropped-board calibration represented the visible white surface correctly, but the replay projection used its four corners as the output crop. The camera footage reproduced a missing black strip and a missing part of the toe on a clear foul. The top-down evidence viewport now includes the strip and the nearby track on both sides. The source and projected overlays use the corresponding frame and geometry. Visible-board calibrations support perspective review without claiming a centimetre scale or fitting a shoe model to a cropped metric board.

Automatic projection preview no longer saves its working calibration over the operator's confirmed calibration. It uses pre-event references where available. Toggling outlines or completing precision edits recomputes the same viewport without opening the fullscreen review again. Saved automatic advice is used only when reviewing the frame it assessed.

Freeze opens a recent, undecided automatic pin for the current athlete instead of creating a duplicate within the configured Auto Detect cooldown. Manual replay controls take precedence over pending automation. Delayed advice remains attached to its attempt after returning to Live. Space can be used again after a key release was delivered to another window.

## Verification

- The real-video Tk check used two 25 FPS windows from the supplied camera recording. The foul was automatically pinned, Freeze reused it, and Top-down Projection displayed the same decisive frame including the black strip and crossing toe. Capture advanced while the view was open. Space returned to Live and the next valid jump was captured.
- The decoded recording's 11 attempts still produced the previous manually checked sequence of eight Valid and three Foul advisories.
- Windowed synthetic startup verified the Freeze button and the Space shortcut. The pipeline self-test captured, froze, exported and shut down without remaining workers.
- The complete desktop test suite passed 322 tests.
- The feature was tested locally. The available recording covers a single camera angle. No new installer, production update or physical-camera verification was performed.
