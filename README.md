# BOER Buddy

A customizable 800 × 480 desk companion and quick-control panel for Windows and the Elecrow CrowPanel 5-inch ESP32-S3.

**Desk · Chat · Focus · Music · PC monitor · Quick deck**

<img src="docs/control-center-preview.jpg" alt="BOER Buddy actual LVGL preview: robot, duck, focus timer and quick deck" width="800" />

*Previews rendered by the LVGL simulator at the target panel resolution.*

## Download and try it

1. Open the [latest Control Center build](https://github.com/Thatboer/Boer-Buddy/actions/workflows/boer-buddy-control-center.yml) and select the latest successful run.
2. Download the **BOER-Buddy-Control-Center-Windows** artifact. Extract the entire ZIP into one folder.
3. Run **BOER-AI.exe**. The app is branded BOER Buddy; the executable name stays the same for compatibility. Keep BOER-PC.exe and BOER-ChatGPT.exe alongside it.
4. The simulator opens in demo mode on a clean installation. Connect a real AI backend only if you want live replies.

> Windows artifacts are unsigned development builds. Check the SHA256 manifest, inspect the source and do not disable Windows security. GitHub may require sign-in to download CI artifacts. Older binaries already committed under release/ are not the current build.

## Features

| Page | What you can do |
|---|---|
| Desk | Animated pixel-art robot, yellow duck, moon cat or a Minecraft skin imported on Windows |
| Chat | Keyboard or optional PC microphone; local compatible AI backend |
| Focus | Focus and break intervals, add or subtract 1, 5 or 10 minutes, change while running |
| Music | Live selected player, album art, play/pause, next/previous, switch player and per-application volume |
| System | PC CPU, memory and storage |
| Quick deck | Eight customizable tiles for media, application volume, focus, screensaver and approved PC shortcuts |
| Settings | Seven color themes, avatars, network, PC pairing, AI, wake phrase, time and brightness |

### Explore the controls

- **Theme:** Settings → Theme (top right). Choose Purple, Blue, Green, Red, Yellow, Orange or Cyan. The theme is saved.
- **Avatar:** Settings → Avatars. Choose a built-in character; Windows also supports a Java skin PNG and classic/slim arm styles. Uploaded skin storage on ESP32 is not ready.
- **Music:** Start a song on Windows, then open Music. The PC link starts automatically. The percentage controls the selected application's Windows mixer session, not master volume or necessarily the app's own internal slider. If a session cannot be matched, volume is unavailable instead of changing unrelated audio.
- **Quick deck:** Tap Deck, choose Edit tiles, select a tile and assign an action. Calculator and Notepad are the only allowed PC launch actions. No arbitrary command execution.
- **Screensaver:** Tap the moon for the night clock. Tap anywhere to wake. Settings → Display & clock provides idle timeout and explicit Screen off.
- **Focus:** Select Focus or Break. Adjust time in ±1, ±5 or ±10 minute increments, then Start. Adjusting an active timer preserves elapsed time.

## AI setup

For local models, run LM Studio, Ollama or BoerGPT and select the matching backend in Settings → AI connections → Backend. Use the reachable OpenAI-compatible API base, select a model, then switch to Live. Windows local LM Studio commonly uses `http://127.0.0.1:1234/v1`; the CrowPanel needs the PC's LAN address or the paired PC relay.

The Windows ChatGPT connection helper offers eligible, consent-based authorization. Use your own eligible account and respect provider settings; users under 18 need parent or guardian permission. No simultaneous account sign-in is required for demo, music or Quick Deck. Minimize the helper while using the connection; Exit relay stops it. Cloud account support for other providers is not claimed. The automated build does not sign into a real account.

## CrowPanel hardware

For the standard **DIS07050H, ESP32-S3 N4R8, 4 MB flash / 8 MB PSRAM, 800 × 480** variant only. Confirm your actual board and revision before flashing.

- [Board requirements and backup/flash instructions](docs/HARDWARE.md)
- [Paired PC link setup](docs/CROWPANEL-PAIRING.md)
- Download the verified **BOER-Buddy-Control-Center-Firmware** artifact from the successful build run.
- On the PC, run the included `Start-CrowPanel-Link.ps1` after reading it. Pair with the panel IP and generated key. Microphone and app-launch permission are explicit opt-ins.
- Use a trusted private LAN; the panel transport is unencrypted HTTP. Never expose the helper to the internet.

**Physical panel display, touch, power, Wi-Fi and microphone tests are still required.** A compiled firmware image alone does not mean a real CrowPanel has been tested.

## Build and test

Windows simulator: C++17, LVGL 9.2.2, CMake. Board firmware: PlatformIO, pinned Espressif32 platform. Python PC helper provides Windows system media sessions and per-app Core Audio volume.

See [build workflow](.github/workflows/boer-buddy-control-center.yml), [video quality review](docs/VIDEO-REVIEW.md), and [hardware docs](docs/HARDWARE.md). CI renders real LVGL screens, runs headless UI and companion tests, packages Windows executables and tests actual Windows media sessions. The firmware job compiles and verifies image offsets and hashes.

## Limitations

Media art and transport controls depend on what the selected player exposes. Windows mixer control requires an identifiable shared-mode application session on its default playback endpoint; browser volume is app-wide, not tab-specific. Native wake detection needs an external speech service and wake model. Imported skin persistence, physical hardware bring-up and a live account authorization test are still outstanding.
