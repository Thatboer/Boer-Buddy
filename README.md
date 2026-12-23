<div align="center">
  <img src="docs/branding/boer-buddy.svg" alt="BOER Buddy — Your desk, a little more alive" width="1200" />

  <h3>One companion. Your whole desk.</h3>
  <p>A customizable desktop AI companion and touch control center for Windows and 5-inch ESP32-S3 displays.</p>

  <p><a href="#download">Download</a> · <a href="#features">Features</a> · <a href="#hardware">Hardware</a> · <a href="#development">Development</a> · <a href="https://github.com/Thatboer/Boer-Buddy/issues">Issues</a></p>

  <p><strong>Windows</strong> &nbsp;•&nbsp; <strong>800 × 480</strong> &nbsp;•&nbsp; <strong>LVGL 9.2.2</strong> &nbsp;•&nbsp; <strong>ESP32-S3</strong></p>
</div>

## Download

> [!NOTE]
> **Development preview** — this branch contains the latest test revision. Install only from a successful build run; the default branch remains the earlier application code.

| Platform | Latest successful build |
| :--- | :--- |
| Windows desktop | [Test builds](https://github.com/Thatboer/Boer-Buddy/actions?query=branch%3Afeature%2Fboer-next-test-release) → **BOER-Buddy-Control-Center-Windows** |
| CrowPanel ESP32-S3 | [Test builds](https://github.com/Thatboer/Boer-Buddy/actions?query=branch%3Afeature%2Fboer-next-test-release) → **BOER-Buddy-Control-Center-Firmware** |
| Previous tested build | [Build #9](https://github.com/Thatboer/Boer-Buddy/actions/runs/51206409683) |

GitHub artifact downloads may require sign-in and expire. The older binaries in `release/` are not the current build.

### Get started on Windows

1. Download and extract the **entire** Windows ZIP.
2. Open **`BOER-AI.exe`**; keep the included helper executables alongside it.
3. Explore in demo mode. Open **BOER-Integrations.exe** (PC Manager) to connect the CrowPanel, configure AI, Spotify, the Deck and optional screen awareness.

Unsigned development software: review the source and SHA256 manifest. Keep Windows security enabled.

## Features

<div align="center">
  <img src="docs/next-test-preview-v4.jpg" alt="New LVGL screens showing the desk characters, focus scrubber, customizable clock, Music, and Deck" width="800" />
  <br /><sub>Real screens rendered by the new headless LVGL simulator — not concept renders.</sub>
</div>

| Your desk | Your controls |
| :--- | :--- |
| **Personality** — 11 expressive robot-style companions or imported Java Minecraft skin rendered in 3D on Windows. | **Quick Deck** — eight shortcuts configured on the PC, including authenticated OBS and local app launch. |
| **AI chat** — keyboard and opt-in microphone; ChatGPT, Gemini, Claude or your own OpenAI-compatible model. | **Music** — album art, playback control, player switching, and native Spotify volume (no mixer fallback). |
| **Focus** — whole-surface draggable ten-second dial, focus/break intervals and adjustable gentle chime. | **PC monitor** — CPU, RAM and storage at a glance. |
| **Make it yours** — 12 themes, independent desk and screensaver clocks plus five rooms, day/night rain and snow, fog, storm and more. | **Ask about your screen** — review a single frame on Windows or the connected CrowPanel; local vision only. |

### Latest revision

- **CrowPanel experience:** USB/local-PC clock and timezone sync plus custom Minecraft skin synchronization from the saved Windows avatar, cached in PSRAM.

- **Panel voice controls:** seven included voices selectable and previewable directly on Buddy, without changing recognition settings.

- **Everyday experience:** contextual desk shortcuts, independent remembered focus/break lengths, safe switching, and privacy-safe local PC presence.

- **Build #33 living companion:** local natural idle motion, visual reactions to music and focus, return greetings and a completion celebration; active voice and AI expressions take priority.

- **Included voice:** bundled Whisper recognition and seven conversational Pocket voices (Alba recommended) on Windows, with voice-specific concise replies across providers. Eight Kokoro voices, Piper and Windows voices remain optional. All seven presets (Alba, Anna, Mary, Vera, Charles, Michael and George) and their shared model are already included in the complete Windows ZIP; existing saved voice preferences do not change. Preview each in PC Manager → Voice.
- **Creator identity:** the desktop companion was created by Jesse Bohmer. Connected third-party model providers remain separate and are identified honestly.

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

Media control depends on what the player exposes, custom skin files are stored on Windows and synchronized to the paired panel, and native wake detection requires an external voice service. Full operating details are in the [setup guide](docs/GETTING-STARTED.md).

---

<div align="center">
  <strong>BOER Buddy</strong><br />
  <sub>Built for the desk. Made to feel personal.</sub><br />
  <a href="https://github.com/Thatboer/Boer-Buddy/issues">Report a bug or suggest a feature</a>
</div>
