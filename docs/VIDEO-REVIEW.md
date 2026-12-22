# Screen recording review and repair checklist

Source: user-supplied 187.13-second, 1684 × 1006, 30 fps recording. Every one of its 5,614 decoded frames was processed in order for adjacent-frame pixel differences. Visual inspection covered 94 evenly spaced images (2-second interval) plus 64 high-change transition images; static/repeated frames were grouped. The threshold is a detector, not a claim that every individual frame was independently inspected by a human. The original recording and any account identifiers are deliberately not included here.

## Problems observed, by recording time

| Time | Observation | Repair / remaining verification |
|---|---|---|
| 00:00–00:09.6 | Avatar occupies a rectangular black region for intermittent frames (2.20, 3.77, 7.50, 9.20). The surrounding scene remains visible, so this is not an intentional screen-off state. Diagnostic controls are overlaid on the desk; legacy FPS display reads 16. | Compose the whole Win32 surface offscreen and commit it in one blit; suppress background erase and coalesce LVGL strips. Retain state preview. Check resize/repaint stress; real OBS/capture validation on the user's PC still needed. |
| 00:09.6–00:16.5 | Music recognizes Spotify and displays the correct album thumbnail. But volume buttons send Windows-wide volume keys, no application percentage, art badge overlays cover typography, and the source line is small. | Per-application Windows Core Audio session volume, percent and meter, explicitly unavailable if no session. Never send master volume keys. Move status outside the album cover, preserve media controls and source switching. |
| 00:16.5–00:35.6 | Timer changes in arbitrary-looking five-minute steps, little guidance, large unused card. Black patches appear on timer value (17.23, 20.20, 22.23) and button (20.00). Focus and break values otherwise change correctly. | Six explicit -10/-5/-1/+1/+5/+10 minute controls, countdown, progress, separate focus/break duration, adjust while running, start/pause/reset. Buffered rendering. |
| 00:35.6–00:40.9 | Moon interaction blanks the entire surface, apparently intended screen-off but visually indistinguishable from failure. | Moon opens the designed night clock; actual screen-off has its own explicit control in Display. |
| 00:41–00:57.3 | Account helper is a small separate resizable window; opening and closing it causes status to oscillate between connected and open helper. It overlays the main app and can be launched repeatedly while starting. | Guard launch-in-flight; reuse helper, closing minimizes it with explicit Exit relay action. No automated sign-in or credential collection. Actual account authorization still user-owned. |
| 00:57.3–01:20.3 | Display settings brightness can make the scene almost illegible; screensaver preview looks fully black at 1:10.3. Timer and brightness concepts sit in one cramped settings page. Color choices absent. | Night clock with high-contrast large segmented digits, date, active timer or wake hint, gentle reduced brightness, distinct screen-off button. Theme chooser with seven saved choices and colorized desk backdrop. |
| 01:21.6–01:30.8 | Wi-Fi page opens Windows Settings as expected, but content is a generic static notice. The OS window obscures the preview. | Keep native network management on Windows; label it clearly. The actual screen uses its own Wi-Fi setup. Do not fake a Wi-Fi network list or claim Windows internet reachability based on local playback. |
| 01:31.3–01:35.5 | Custom skin visible; black rectangle recurs at 1:32.47 and 1:33.37. Head-heavy block model has limited animation. | Atomic presentation, keep user-supplied skin rather than invent facial pixels. Built-in robot, duck, and cat completely redrawn in original angled pixel art, native-resolution portraits. ESP32 imported custom skin persistence remains separate work. |
| 01:35.6–01:52.0 | Window moves, resizes and maintains its aspect ratio, but black avatar patch at 1:44 and status stays disconnected. | Stress actual window scaling and repaint, preserve aspect ratio. Connection state remains honest; don't simulate successful account authorization. |
| 01:53.8–02:02.0 | Song changes and artwork does eventually update; a placeholder flashes during fetch, then proper art appears. Black whole-client frames (1:55.60). | Retain stale-art rejection and bounded fetch; no arbitrary thumbnail URLs. Real Windows session test checks two independent artwork colors and missing-art fallback. |
| 02:03.4–02:14.9 | More entirely black frames while switching or touching header; network settings return; avatar blackout at 2:14. | Offscreen rendering, one frame submission, separate night clock and explicit sleep. |
| 02:15.0–02:32.9 | Model list is empty when helper is not connected; repeated reconnect attempts, black whole-window images around 2:22.97, 2:27.03, 2:30.07. | Keep clear disconnected state and no fake models. Reuse helper and avoid duplicate launch. Real account/network must be verified separately. |
| 02:32.9–02:38.8 | Windows shows unsigned-executable publisher warnings and multiple helper windows overlap. | No disabling Windows security. Package hashes and source/build links; launch-in-flight guard. Code signing is still outstanding. |
| 02:39–03:07.13 | User waits for authorization, helper stays separate, simulator may report connecting or not connected. Repetition with little actionable feedback. | Keep native consent and cancellation; minimize rather than close the relay. Live sign-in not part of automated tests; cannot claim account repaired solely from the video. |

## Requested feature work

* Text-only **BOER Buddy** header (no logo).
* Original, distinct pixel-art silhouettes for robot, yellow duck and moon cat; preserve the uploaded skin.
* Explicit focus timer adjustments and editable eight-tile Quick Deck.
* Seven themes: purple, blue, green, red, yellow, orange and cyan.
* Music volume follows the matching application's Windows shared-mode audio session, not master volume. Spotify's own in-app slider is separate; if Windows groups multiple streams under the same app they share this mixer control.
* Quick Deck is an original shortcut feature, not an Elgato software clone. App-launch actions are fixed to Calculator and Notepad, explicitly opt-in on a paired LAN PC. No arbitrary shell commands.
* Test results are tied to the build run, not a claim of physical device testing.

A black-frame threshold found 146 near-entirely black frames in the first 95 seconds. This includes intentional screen-off interactions and should not be interpreted as 146 confirmed rendering failures.
