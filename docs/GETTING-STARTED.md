# BOER Buddy — setup and controls

Detailed instructions for the next-test build. For new optional PC features, see [Spotify and OBS integrations](INTEGRATIONS.md).

[Back to project overview](../README.md)

## Download and try it

1. Open the [test-branch builds](https://github.com/Thatboer/Boer-Buddy/actions?query=branch%3Afeature%2Fboer-next-test-release) and select the latest successful run.
2. Download the **BOER-Buddy-Control-Center-Windows** artifact. Extract the entire ZIP into one folder.
3. Run **BOER-AI.exe**. The app is branded BOER Buddy; the executable name stays the same for compatibility. Keep BOER-PC.exe, BOER-ChatGPT.exe and BOER-Integrations.exe alongside it.
4. The simulator opens in demo mode on a clean installation. Connect a real AI backend only if you want live replies.

> Windows artifacts are unsigned development builds. Check the SHA256 manifest, inspect the source and do not disable Windows security. GitHub may require sign-in to download CI artifacts. Older binaries already committed under release/ are not the current build.

## Features

| Page | What you can do |
|---|---|
| Desk | Animated robot, duck, cat, fox, frog, bear, owl or a Minecraft skin imported on Windows |
| Chat | Keyboard or optional PC microphone; local compatible AI backend |
| Focus | Precision horizontal scrubber with ten-second increments, focus and break intervals, and a gentle three-note completion chime |
| Music | Live selected player, album art, play/pause, next/previous, switch player and native Spotify volume only |
| System | PC CPU, memory and storage |
| Quick deck | Eight customizable tiles for media, Spotify volume, focus, screensaver and approved PC shortcuts and authenticated OBS controls |
| Settings | 12 color themes, desk atmospheres, independent desk and saver clock styles, chime volume and existing connections |

### Explore the controls

- **Theme:** Settings → Theme (top right). Choose Purple, Blue, Green, Red, Yellow, Orange, Cyan, Rose, Slate, Lavender, Lime or Copper. The theme is saved.
- **Avatar:** Settings → Companions. Swipe up to browse seven built-in characters (Robot, Duck, Cat, Fox, Frog, Bear, Owl). Windows also supports a Java skin PNG and classic/slim arm styles. Uploaded skin storage on ESP32 is not ready.
- **Music:** Start a song on Windows, then open Music. The PC link starts automatically. The volume label identifies the active backend. Configure Spotify through [BOER-Integrations](INTEGRATIONS.md) to change its native player volume; this requires Spotify Premium, an eligible developer app and consent. Without that setup, the Spotify volume control is unavailable. Tap the volume card to configure the integration. The slider changes Spotify itself and follows externally changed Spotify volume; it never changes the Windows mixer.
- **Quick deck:** Tap Deck, choose Edit tiles, select a tile and assign an action. Rename, color or move a tile. For OBS, open the OBS Studio & apps action category, connect the authenticated localhost OBS WebSocket through [BOER-Integrations](INTEGRATIONS.md), and assign Open OBS, Start/Stop Stream or Start/Stop Recording. On Windows, Choose app opens a file picker for an explicit local .exe shortcut, without command arguments. On a paired panel, arbitrary app paths are disabled; predefined Calculator, Notepad and configured OBS actions are available only when enabled in the PC helper. No arbitrary remote command execution.
- **Screensaver:** Tap the moon for the clock. Tap anywhere to wake. Settings → Display & clock → Desk & clock → Screensaver changes the clock between aligned retro digital, minimal digital, analog and modern digital, plus adjustable saver brightness. The Desk clock button separately changes the clock on the animated desk (pixel, minimal, analog or hidden).
- **Focus:** Select Focus or Break. Drag the horizontal tick-marked dial from its center: each step adds or removes ten seconds, up to five minutes per drag. It returns to center on release. Use the -5/+5 minute buttons for larger changes or the mouse wheel for ten-second steps, then Start. The gentle three-note completion chime has its own volume and does not change system volume. Find chime volume and preview in Desk & clock → Focus sounds. A physical rotary encoder needs confirmed board pins; the UI-thread input hook is ready. CrowPanel sound uses the paired PC.

- **Desk background:** Choose City loft, Woodland studio or Neon arcade under Desk & clock → Room & weather, then select Midnight, Daytime, Rainy, Sunset, Follow clock or Snowy. Rain and snow are animated. Choose Live weather and enter a city only if you want the app to send that city to Open-Meteo via the PC helper. Weather is cached for 15 minutes and falls back to the local clock when unavailable. The resolved city and temperature are displayed. Weather data: [Open-Meteo](https://open-meteo.com/), free non-commercial API.
- **Voice:** AI connection and microphone readiness are separate. On Windows, hold to talk automatically uses the default microphone in Live mode. Wait for Listening, speak, then release. For a custom speech service, configure the external voice option under Voice & PC link. Check the PC link for microphone/speech language diagnostics. Windows Settings must allow desktop microphone access. In demo mode no microphone is recorded.

- **Ask about my screen (Windows):** Open Chat → Screen, capture the primary display, review the in-memory frame, enter a question, then explicitly send it to your configured local OpenAI-compatible vision model. There is no continuous screenshot capture, no automatic cloud upload, and no stored screenshot. Choose a model that supports images. The ChatGPT plan relay and CrowPanel screen capture are not supported by this preview.

## AI setup

For local models, run LM Studio, Ollama or BoerGPT and select the matching backend in Settings → AI connections → Backend. Use the reachable OpenAI-compatible API base, select a model, then switch to Live. Windows local LM Studio commonly uses `http://127.0.0.1:1234/v1`; the CrowPanel needs the PC's LAN address or the paired PC relay.

The Windows ChatGPT connection helper offers eligible, consent-based authorization. Use your own eligible account and respect provider settings; users under 18 need parent or guardian permission. No simultaneous account sign-in is required for demo, music or Quick Deck. Minimize the helper while using the connection; Exit relay stops it. Cloud account support for other providers is not claimed. The automated build does not sign into a real account.

## CrowPanel hardware

For the standard **DIS07050H, ESP32-S3 N4R8, 4 MB flash / 8 MB PSRAM, 800 × 480** variant only. Confirm your actual board and revision before flashing.

- [Board requirements and backup/flash instructions](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/HARDWARE.md)
- [Paired PC link setup](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/CROWPANEL-PAIRING.md)
- Download the verified **BOER-Buddy-Control-Center-Firmware** artifact from the successful build run.
- On the PC, run the included `Start-CrowPanel-Link.ps1` after reading it. Pair with the panel IP and generated key. Microphone and app-launch permission are explicit opt-ins.
- Use a trusted private LAN; the panel transport is unencrypted HTTP. Never expose the helper to the internet.

**Physical panel display, touch, power, Wi-Fi and microphone tests are still required.** A compiled firmware image alone does not mean a real CrowPanel has been tested.

## Build and test

Windows simulator: C++17, LVGL 9.2.2, CMake. Board firmware: PlatformIO, pinned Espressif32 platform. Python PC helper provides Windows system media sessions and optional native Spotify volume.

See [build workflow](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/.github/workflows/boer-buddy-control-center.yml), [video quality review](VIDEO-REVIEW.md), and [hardware docs](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/HARDWARE.md). CI renders real LVGL screens, runs headless UI and companion tests, packages Windows executables and tests actual Windows media sessions. The firmware job compiles and verifies image offsets and hashes.

## Limitations

Media art and transport controls depend on what the selected player exposes. Native Spotify volume requires eligible Spotify OAuth consent and an active playback device. No Windows mixer fallback is used by the UI. Native wake detection needs an external speech service and wake model. Imported skin persistence, physical hardware bring-up and a live account authorization test are still outstanding.
