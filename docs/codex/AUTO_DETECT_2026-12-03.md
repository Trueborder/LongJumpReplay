# Auto Detect and board calibration

The advisory uses a median board reference, foreground appearance, and agreement between adjacent views of the planted shoe. It measures supported shoe pixels in the foul area. An empty strip, a cast shadow, isolated codec damage, and a footprint indistinguishable from the boundary can trigger Review. Automatic advice is independent of the judge's official result.

The calibration wizard traces the visible sides of a board and its adjoining strip when the board is clipped by the image. Calibration preview and analysis can follow a continuously visible curved edge between confirmed endpoints. The correction is local to the judging boundary. The original recording is retained and the camera's full intrinsics and the hidden board dimensions remain unknown.

Capture offers a bounded latest sample to Auto independently of repaint frequency. During active Auto, low-rate sources retain adjacent original frames so a short plant remains available in the evidence. The configured JPEG quality and saved retention settings are preserved. File playback can recover past damaged packets within a bounded read. Automatic pins keep Live mode until the selected post action applies. Advisory results arriving for a different replay do not change the open replay.

## Camera recording comparison

The available 1920 × 1080 MS Video-1 source reports 25 FPS. I visually checked the shoes and the legal edge on adjacent frames around every identifiable jump. Frame numbers are zero-based among successfully decoded frames. Times are the source presentation timestamps from OpenCV. The initial sequential read returned 3,145 frames. The bounded recovery read returned 6,181 of the container's nominal 7,924, with codec damage still visible in some frames.

| Source time | Frame | Visual verdict | Repaired Auto Detect |
|---|---:|---|---|
| 0:00.24 | 6 | Valid | Valid |
| 0:30.24 | 756 | Valid | Valid |
| 1:10.12 | 1753 | Valid | Valid |
| 1:42.44 | 2561 | Foul | Foul |
| 2:04.64 | 3116 | Valid | Valid |
| 2:34.96 | 3521 | Valid | Valid |
| 3:06.88 | 3931 | Valid | Valid |
| 3:36.68 | 4337 | Valid | Valid |
| 4:11.56 | 4796 | Foul | Foul |
| 4:34.32 | 5115 | Valid | Valid |
| 5:15.44 | 6143 | Foul | Foul |

The previous detector gave false Foul advice on at least four of these visually valid attempts when run against the recovered frames. It also gated on three non-attempt disturbances. The updated gate and verifier found all 11 in order on the decoded sequence. The Czech Tk application, with the detected calibration confirmed and the post action set to Live, agreed on all 11 when playing extracted windows from the same recording at 25 FPS. In Smart mode the first three valid attempts stayed Live and the first foul opened the advisory frame in replay. The original AVI was also exercised directly through the file-source decoder.

## Release status

This is a local desktop change. Source tests and the local GUI exercise cover the new automatic path. Camera angles, lighting, footwear, timing and visibility are represented by one recording, with three visible fouls. The production detection dataset requirements in `validation/README.md` therefore remain open. No installer, signed update or physical-camera verification was performed.
