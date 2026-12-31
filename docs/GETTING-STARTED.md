# BOER Buddy — setup and controls

Detailed instructions for the next-test build. Configure optional services from the [BOER Buddy PC Manager](INTEGRATIONS.md).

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
| Desk | Animated robot, duck, cat, fox, frog, bear, owl, bunny, penguin, red panda, turtle or a Minecraft skin imported on Windows |
| Chat | Keyboard or optional PC microphone; ChatGPT, Gemini, Claude or local compatible AI backend |
| Focus | Full-surface draggable precision dial with ten-second increments, focus and break intervals, and a gentle three-note completion chime |
| Music | Live selected player, album art, play/pause, next/previous, switch player and native Spotify volume only |
| System | PC CPU, memory and storage |
| Desktop display | Use Display size for 70–200% scaling, Fit monitor or optional fullscreen; F11 toggles fullscreen and F9 changes compact view |
| Settings | 12 color themes, five desk rooms, animated weather, independent desk and saver clock styles, chime volume and existing connections |

### Explore the controls

- **CrowPanel clock:** a paired PC provides the current UTC time and local timezone offset over the existing connection, including USB-only setups without internet. Display and clock → Use PC time restores automatic timezone following, or use the +/- controls to keep a manual offset. The panel keeps ticking if disconnected; the focus timer uses elapsed time independently.

- **At-a-glance desk:** while a timer is running, paused or completed, the upper-right desk card shows its current status and opens Focus with one tap. Otherwise, when media is playing, a compact track card opens Music. No extra cards when nothing is happening.
- **Focus presets:** your focus and break durations are remembered separately (10 seconds to 95 minutes). Scrubbing the dial saves only after adjustments settle, not on every detent. A running timer cannot be switched to another mode accidentally; pause first. Restarting Buddy restores the durations but does not resume an old session.
- **PC presence:** the paired Windows helper supplies a coarse active/idle/unknown state for the current Windows session, not keystrokes, window titles, captured screen or timestamps. Buddy stays alert if you are using the PC and welcomes you back when you return; the status expires quickly when the PC stops responding. Browser demo stays offline.

- **Living companion:** Buddy blinks and glances naturally, looks curious occasionally, rests after a minute without panel activity, welcomes you back or acknowledges a PC connection, bobs along with detected music, settles during focus, and briefly celebrates when the timer finishes. Listening, processing, speaking and errors always override idle expressions. Tap Buddy to open Chat as before. These visual reactions work locally without an AI account; music and PC-link reactions use the existing connection status, not screenshots, keystrokes or background microphone access. Buddy never speaks spontaneously.

- **Theme:** Settings → Theme (top right). Choose Purple, Blue, Green, Red, Yellow, Orange, Cyan, Rose, Slate, Lavender, Lime or Copper. The theme is saved.
- **Avatar:** Settings → Companions. Swipe up to browse 11 built-in characters, including Bunny, Penguin, Red Panda, and Turtle. Windows also supports a Java skin PNG rendered as a Minecraft Drops-style pixel character with classic/slim arms and mood-based pose animation. For CrowPanel, first import and save the skin in the Windows app, then choose Custom skin → Sync skin from PC and Use this skin on the paired panel. It keeps a low-memory PSRAM cache during use and restores the selected skin from the PC after reboot. If no PC is connected after reboot, the robot is the temporary fallback.
- **Music:** Start a song on Windows, then open Music. The PC link starts automatically. The volume label identifies the active backend. Configure Spotify through [BOER-Integrations](INTEGRATIONS.md) to change its native player volume; this requires Spotify Premium, an eligible developer app and consent. Without that setup, the Spotify volume control is unavailable. Tap the volume card to configure the integration. The slider changes Spotify itself and follows externally changed Spotify volume; it never changes the Windows mixer.
- **Quick deck (earlier versions only; hidden from RC6 navigation):** Open BOER-Integrations.exe → Quick Deck, select a tile and assign an action. Save to sync the eight tiles to Buddy. If no managed layout is saved, local tile editing remains available. Rename, color or move a tile. For OBS, open the OBS Studio & apps action category, connect the authenticated localhost OBS WebSocket through [BOER-Integrations](INTEGRATIONS.md), and assign Open OBS, Start/Stop Stream or Start/Stop Recording. In the manager, Choose EXE selects an explicit local .exe shortcut, without command arguments. On a paired panel only manager-approved app slots, predefined Calculator, Notepad and configured OBS actions are available. No arbitrary remote command execution.
- **Screensaver:** Tap the moon for the clock. Tap anywhere to wake. Settings → Display & clock → Desk & clock → Screensaver changes the clock between aligned retro digital, minimal digital, analog and modern digital, plus adjustable saver brightness. The Desk clock button separately changes the clock on the animated desk (pixel, unboxed minimal, analog, modern digital or hidden).
- **Focus:** Select Focus or Break. Drag anywhere on the horizontal tick-marked dial: each step adds or removes ten seconds, up to five minutes per drag. Tick marks move with your finger, and there is no thumb to hit. Use the -5/+5 minute buttons for larger changes or the mouse wheel for ten-second steps, then Start. The gentle three-note completion chime has its own volume and does not change system volume. Find chime volume and preview in Desk & clock → Focus sounds. A physical rotary encoder needs confirmed board pins; the UI-thread input hook is ready. CrowPanel sound uses the paired PC.

- **Desk background:** Choose City loft, Woodland studio, Neon arcade, Coastal study or Space observatory under Desk & clock → Room & weather, choose day/night weather, automatic time, fog, storm, cloudy, sunrise or sunset. Rain, snow and other weather effects are animated. Choose Live weather and enter a city only if you want the app to send that city to Open-Meteo via the PC helper. Weather is cached for 15 minutes and falls back to the local clock when unavailable. The resolved city and temperature are displayed. Weather data: [Open-Meteo](https://open-meteo.com/), free non-commercial API.
- **BOER Buddy identity:** Ask “Who made you?” or “What are you?” to hear that the desktop app was created by Jesse Bohmer, irrespective of the configured AI backend. Provider/model questions remain truthful about the connected inference service.
- **Better local voice:** Open Settings → Voice & PC link → Voices on Buddy to select or preview one of the seven bundled voices directly through your paired PC. Preview never changes your selection or records the microphone. PC Manager → Voice offers included Whisper Base English recognition and seven Pocket voices, with Kokoro/Piper optional. Seven Pocket voices and Whisper are already included; select Use selected installed packs or Preview selected voice without downloading anything. Optional other packs require explicit installation. No account or background AI engine. [Local voice setup](LOCAL-VOICE.md).
- **Voice:** AI connection and microphone readiness are separate. On Windows, hold to talk automatically uses the default microphone in Live mode. Wait for Listening (a cold helper may need a few seconds); speak, then release. Releasing during the startup check cancels the hold. If an older helper is still running, close both Buddy and its PC Manager, extract the complete new ZIP, and reopen it. If an external source is not reachable, tap the Microphone row in Voice & PC link to restore Windows default. For a custom speech service, configure the external voice option under Voice & PC link. Check the PC link for microphone/speech language diagnostics. Windows Settings must allow desktop microphone access. In demo mode no microphone is recorded.

- **Ask about my screen:** in the PC manager, enable Screen awareness and set an explicitly local loopback vision endpoint. Open Chat → Screen on Windows or the connected panel, capture one frame, review the small preview, and explicitly send your question. A single snapshot expires within a minute and is never sent to a cloud model. [Detailed guide](SCREEN-AWARENESS.md).


## AI setup

For Gemini or Claude, open BOER-Integrations.exe → AI and configure an official API key, then select the provider in Buddy. [Provider setup](AI-PROVIDERS.md). For local models, run LM Studio, Ollama or BoerGPT and select the matching backend in Settings → AI connections → Backend. Use the reachable OpenAI-compatible API base, select a model, then switch to Live. Windows local LM Studio commonly uses `http://127.0.0.1:1234/v1`; the CrowPanel needs the PC's LAN address or the paired PC relay.

The Windows ChatGPT connection helper offers eligible, consent-based authorization. Use your own eligible account and respect provider settings; users under 18 need parent or guardian permission. No simultaneous account sign-in is required for demo or music. Minimize the helper while using the connection; Exit relay stops it. Cloud account support for other providers is not claimed. The automated build does not sign into a real account.

## CrowPanel hardware

For the standard **[DIS07050H-1, ESP32-S3 N4R8, 4 MB flash / 8 MB PSRAM, 800 × 480](https://m.elecrow.com/pages/shop/product/details?id=205990)** variant only. Confirm your actual board and revision before flashing.

- [Board requirements and backup/flash instructions](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/HARDWARE.md)
- [Paired PC link setup](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/CROWPANEL-PAIRING.md)
- Download the verified **BOER-Buddy-Control-Center-Firmware** artifact from the successful build run.
- Plug in a data-capable USB-C cable and open BOER-Integrations.exe; the manager detects a compatible serial bridge. [USB guide](USB-LINK.md). Use the included Start-CrowPanel-Link.ps1 only for paired LAN fallback after reading its instructions. Optional screen capture requires an explicit PC opt-in.
- Use a trusted private LAN; the panel transport is unencrypted HTTP. Never expose the helper to the internet.

**Physical panel display, touch, power, Wi-Fi and microphone tests are still required.** A compiled firmware image alone does not mean a real CrowPanel has been tested.

## Build and test

Windows simulator: C++17, LVGL 9.2.2, CMake. Board firmware: PlatformIO, pinned Espressif32 platform. Python PC helper provides Windows system media sessions and optional native Spotify volume.

See [build workflow](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/.github/workflows/boer-buddy-control-center.yml), [video quality review](VIDEO-REVIEW.md), and [hardware docs](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/HARDWARE.md). CI renders real LVGL screens, runs headless UI and companion tests, packages Windows executables and tests actual Windows media sessions. The firmware job compiles and verifies image offsets and hashes.

## Limitations

Media art and transport controls depend on what the selected player exposes. Native Spotify volume requires eligible Spotify OAuth consent and an active playback device. No Windows mixer fallback is used by the UI. Native wake detection needs an external speech service and wake model. Custom skin storage across an offline panel power cycle, physical hardware bring-up and a live account authorization test are still outstanding.
