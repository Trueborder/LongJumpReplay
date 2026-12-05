# Live, Auto Detect, and judge controls

The [current replay workflow](JUDGE_REPLAY_CONTROLS_2026-12-05.md) describes the updated Auto Detect freeze policy, single verdict row, Live projection and timer options.

- Saving a manual verdict immediately returns the replay to Live. Optional distance and wind can be entered in Live. Roster rotation follows the configured advancement rule. An explicit Not decided verdict gives the operator a way to release the attempt for later review.
- Auto Detect keeps monitoring the camera during replay. A new detection replaces the displayed replay and retains the previous recording in the library under the usual retention rules. If a manual Freeze just preceded detection and already covers the same take-off, Auto Detect reuses that recording. If strict judging blocks the previous roster slot, subsequent detected clips can open for review without being assigned to the wrong athlete.
- A confident Valid detected in Live is stored against the exact attempt and advisory frame, with verdict source recorded as auto_detect. Foul and unclear evidence open for manual judging. A detection that arrives while frozen stays undecided even when the automatic advice is Valid. Returning to Live manually invalidates pending automatic UI actions, and a late advisory stays attached to its own attempt without reopening it.
- View groups panels and board overlays, shows configured keyboard shortcuts, and opens Projection directly. Projection shows determinate progress during frame reads, calibration and rendering, and remains usable without blocking Live.
- Settings offer three exclusive take-off modes, Off, Manual Freeze and Auto Detect. Manual Freeze seeks to a motion candidate. Auto Detect owns background monitoring and classification. Quick Review, the delayed Live timer, the confirmation card and the old automatic post-action selector were removed. Legacy config keys remain readable.

## Verification

The full desktop suite passed 324 tests. The targeted Tk workflow tests cover the same-jump Freeze handoff, a new take-off replacing old replay, the exact recorded frame and timestamp, returning Live before optional measurement, and visible projection progress. The command-line self-test and a windowed synthetic exercise covered the capture/export pipeline, Czech View and Settings, Projection, and Freeze/Live.

The original 25 FPS camera recording supplied two annotated clips from one setup. The earlier frame-by-frame review identifies a foul at source frame 2561 (1:42.44) and a valid attempt at frame 3116 (2:04.64). The current Tk application replayed both clips twice. The first pair opened the foul for review, then switched to the valid attempt while frozen and waited for the manual verdict. The second foul again required manual review. The second valid attempt ran in Live and received the official automatic verdict. Projection showed progress and rendered the evidence. Both manual verdicts returned to Live immediately.

The representative detection dataset required in validation/README.md still needs additional physical-camera angles, lighting, footwear and frame rates. This is a source change. No installer or signed production update was published.

## Slow motion in Projection

The open Projection tab plays a short quarter-speed sequence around the take-off frame once per new attempt. The decision frame comes from Auto Detect, Manual Freeze assist or the freeze frame. The tab waits for the brief post-roll needed for the preview while the rest of the recording continues. The same board geometry is used throughout playback. When playback ends, the tab holds the exact decision frame and enables its verdict buttons. Hiding the tab stops playback.

The 25 FPS camera-file test played 13 projected frames around each of two visually checked attempts, one foul and one valid. Both sequences showed frames before and after the selected frame and stopped on it. The manually recorded valid verdict used the same frame and source timestamp. The camera-file test used a ten-second post-roll and confirmed that the preview was available during recording. Physical cameras and the installer remain outside this check.

The final desktop suite passed 324 tests. The synthetic windowed launch verified cancellation on tab change and restoration of the decision frame. The capture, export and shutdown self-test passed.

## Shared replay and Projection cursor

Projection and the main replay canvas follow the same attempt and frame when a recorded attempt is open. The quarter-speed sequence advances both views and then holds both on the decision frame. Stepping or seeking interrupts the sequence and uses the selected recording frame in both views. The Projection label shows the decision frame number while another frame is selected. Switching to another recording changes the Projection target, and pending results cannot replace a newer frame selection. During Live, the main camera stays live and Projection follows the latest capture.

Projection uses the decision frame's calibration references while navigating. When an exact displayed capture timestamp is still cached after encoding, the timeline reuses its frame index.

The recorded 25 FPS foul played 13 matching frames in both views and stopped on the same frame. For the recorded valid attempt, stepping interrupted slow motion, the timeline selected the same frame in both views, and the saved verdict used that frame and timestamp. The windowed synthetic exercise verified returning to the shared decision frame after hiding Projection.

The final desktop suite passed 325 tests and the capture/export self-test passed. This verification used existing camera footage and a synthetic source window. A packaged production release and physical-camera verification remain open.
