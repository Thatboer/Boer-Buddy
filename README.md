<div align="center">
  <img src="docs/branding/boer-buddy.svg" alt="BOER Buddy — Your desk, a little more alive" width="1200" />

  <h3>One companion. Your whole desk.</h3>
  <p>A customizable desktop AI companion and touch control center for Windows and 5-inch ESP32-S3 displays.</p>

  <p><a href="#download">Download</a> · <a href="#features">Features</a> · <a href="#hardware">Hardware</a> · <a href="#development">Development</a> · <a href="https://github.com/Thatboer/Boer-Buddy/issues">Issues</a></p>

  <p><strong>Windows</strong> &nbsp;•&nbsp; <strong>800 × 480</strong> &nbsp;•&nbsp; <strong>LVGL 9.2.2</strong> &nbsp;•&nbsp; <strong>ESP32-S3</strong></p>
</div>

## Download

Use the [official BOER Buddy website](https://thatboer.github.io/Boer-Buddy/) for the current verified Windows installer and CrowPanel firmware. The website also includes the interactive demo, hardware instructions and setup guides. Earlier release assets remain available for their original versions.

### Get started on Windows

1. Download and run the complete Windows installer for the latest verified release.
2. Open BOER Buddy. The Windows desktop uses a fixed frameless 800×480 window with in-app close and a draggable header.
3. Whisper recognition and all seven Pocket conversation voices are included. Alba is the default on a fresh profile; existing selections remain unchanged.
4. Use BOER-Integrations (PC Manager) to connect the CrowPanel and configure optional AI, Spotify, OBS, Deck and screen awareness.

Unsigned development software: verify the release checksum and keep Windows security enabled. The original submitted Build 35 installer is unchanged and under review separately.

## Quality audit

The new source candidate has 7,484 distinct passing automated matrix cases, 11 sequential native screenshot review cycles, and an [audit report](docs/QA-REVIEW.md). Physical panel and live account behavior require hardware verification.

## Features

<div align="center">
  <img src="docs/next-test-preview-v4.jpg" alt="New LVGL screens showing the desk characters, focus scrubber, customizable clock, Music, and Deck" width="800" />
  <br /><sub>Real screens rendered by the new headless LVGL simulator — not concept renders.</sub>
</div>

| Your desk | Your controls |
| :--- | :--- |
| **Personality** — 11 expressive robot-style companions or imported Java Minecraft skin rendered in 3D on Windows. | **Desktop display** — monitor-safe scaling and optional fullscreen; legacy Quick Deck settings are preserved, but Deck is hidden in RC6. |
| **AI chat** — keyboard and opt-in microphone; ChatGPT, Gemini, Claude or your own OpenAI-compatible model. | **Music** — album art, playback control, player switching, and native Spotify volume (no mixer fallback). |
| **Focus** — whole-surface draggable ten-second dial, focus/break intervals and adjustable gentle chime. | **PC monitor** — CPU, RAM and storage at a glance. |
| **Make it yours** — 12 themes, independent desk and screensaver clocks plus five rooms, day/night rain and snow, fog, storm and more. | **Ask about your screen** — review a single frame on Windows or the connected CrowPanel; local vision only. |

### Latest revision

- **CrowPanel custom Minecraft skin:** sync the skin explicitly saved in the Windows app over the paired connection. The panel runs the identical pixel-art renderer in PSRAM and restores the previously selected avatar when the PC reconnects after boot. No public skin service, account, or separate firmware.

- **USB-only clock:** the paired PC syncs CrowPanel time and timezone without Wi-Fi or internet; manual offsets remain available and focus timing is independent.

- **Panel voice controls:** choose and preview the seven built-in Pocket voices from Buddy itself, without opening PC Manager, while preserving your speech recognizer and existing setup.

- **At-a-glance desk controls:** active/paused/completed focus timer and current music shortcut, only when relevant.
- **Focus presets:** independent remembered work/break lengths, coalesced settings writes and protection against accidentally switching an active session.
- **PC presence:** local coarse active/idle signal from the paired Windows session, with expiry when the connection is stale; no keystroke, title or screenshot collection.

- **Living companion:** varied blinks, gentle glances and motion, quiet focus posture, music reactions, welcome and completion celebrations, and resting after inactivity. Works locally using the existing scene renderer and status summary; no extra AI, always-on microphone or screen monitoring.

- **Touch-first focus:** drag anywhere across the moving tick dial, without hunting for a tiny handle.
- **Desk scenes:** full illuminated windows; rain and snow day/night variants, animated fog and clouds, thunderstorms and sunrise; coastal study and space observatory join three existing rooms.
- **Companions:** 11 built-in robots with expressive species details, plus a UV-accurate 3D Minecraft skin renderer on Windows with stable proportions and animated poses.
- **Clocks:** unboxed minimal digital, new modern desk clock, and band-free saver backgrounds.
- **PC manager:** one lightweight Windows tray app for automatic USB connection, optional paired Wi-Fi fallback, deck app picker, Spotify authorization and OBS configuration.
- **AI:** native Gemini/Claude gateways plus existing ChatGPT and local OpenAI-compatible options. Provider-specific diagnostics and encrypted PC-only credentials.
- **Screen awareness:** one reviewed, expiring snapshot sent only to an explicitly configured local vision model. No continuous screenshots or desktop mirroring.

## Hardware

BOER Buddy runs as a Windows simulator without any hardware. For a dedicated touchscreen, the current firmware targets:

| Specification | Supported target |
| --- | --- |
| Display | **[Elecrow CrowPanel 5.0″ (DIS07050H-1)](https://m.elecrow.com/pages/shop/product/details?id=205990)**, 800 × 480 |
| Board | ESP32-S3-WROOM-1-N4R8, SKU DIS07050H-1 |
| Memory | 4 MB flash, 8 MB PSRAM |
| PC link | USB-C UART0 via Windows PC manager, paired private Wi-Fi fallback |

**Confirm the exact board revision before flashing.** Physical display, touch, USB, Wi-Fi, microphone and encoder testing are not yet complete.

- [Hardware and flashing guide](docs/HARDWARE.md)
- [Wired USB PC link](docs/USB-LINK.md)
- [Pairing your PC and panel](docs/CROWPANEL-PAIRING.md)

## Development

BOER Buddy uses **C++17 / LVGL** for the UI, **PlatformIO** for firmware, and **Python** for Windows companion integrations.

| Documentation | Purpose |
| --- | --- |
| [Setup & controls](docs/GETTING-STARTED.md) | Full configuration, AI, music, focus and deck instructions |
| [PC Manager / OBS / Spotify](docs/INTEGRATIONS.md) | Optional integrations and deck tile setup |
| [USB PC link](docs/USB-LINK.md) | Plug the CrowPanel into Windows and check the connection |
| [AI providers](docs/AI-PROVIDERS.md) | Gemini, Claude and local model configuration |
| [Screen awareness](docs/SCREEN-AWARENESS.md) | Explicit reviewed local-only snapshots |
| [PC companion](docs/COMPANION.md) | Windows media, pairing and helper configuration |
| [Build workflow](.github/workflows/boer-buddy-control-center.yml) | Compiler, firmware and automated verification |

```sh
git clone https://github.com/Thatboer/Boer-Buddy.git
cd Boer-Buddy
git switch --track origin/feature/boer-next-test-release
```

The test workflow checks firmware, headless LVGL UI, companion/account/voice/integration tests and packaged Windows media sessions. Real CrowPanel operation and USB driver, live microphone, Spotify consent, Gemini/Claude authorization, OBS streaming and a real local vision model still need device-level testing. BOER Buddy itself is free; cloud providers may have separate account/API requirements. Native Spotify volume requires Premium.

### Privacy and limitations

Demo mode requires no AI account. Voice and screen capture are explicit opt-ins; the screen preview sends a reviewed frame only to the configured local vision backend. Weather lookup sends the chosen city to Open-Meteo. Paired panel traffic is unencrypted on the LAN, so never expose the PC helper to the internet.

Media control depends on what the player exposes, custom skin files are stored on Windows and synchronized to the paired panel on demand, and native wake detection requires an external voice service. Full operating details are in the [setup guide](docs/GETTING-STARTED.md).

---

<div align="center">
  <strong>BOER Buddy</strong><br />
  <sub>Built for the desk. Made to feel personal.</sub><br />
  <a href="https://github.com/Thatboer/Boer-Buddy/issues">Report a bug or suggest a feature</a>
</div>
