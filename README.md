<div align="center">
  <img src="docs/branding/boer-buddy.svg" alt="BOER Buddy — Your desk, a little more alive" width="1200" />

  <h3>One companion. Your whole desk.</h3>
  <p>A customizable desktop AI companion and touch control center for Windows and 5-inch ESP32-S3 displays.</p>

  <p><a href="#download">Download</a> · <a href="#features">Features</a> · <a href="#hardware">Hardware</a> · <a href="#development">Development</a> · <a href="https://github.com/Thatboer/Boer-Buddy/issues">Issues</a></p>

  <p><strong>Windows</strong> &nbsp;•&nbsp; <strong>800 × 480</strong> &nbsp;•&nbsp; <strong>LVGL 9.2.2</strong> &nbsp;•&nbsp; <strong>ESP32-S3</strong></p>
</div>

## Download

> [!NOTE]
> **Development preview · Build #5** — the newest tested version is on the [next-test branch](https://github.com/Thatboer/Boer-Buddy/tree/feature/boer-next-test-release). The default branch still contains the earlier application code. This is not a stable release.

| Platform | Package |
| :--- | :--- |
| Windows desktop | **[Download Windows ZIP](https://github.com/Thatboer/Boer-Buddy/actions/runs/51186559222/artifacts/17602321745)** |
| CrowPanel ESP32-S3 | **[Download firmware ZIP](https://github.com/Thatboer/Boer-Buddy/actions/runs/51186559222/artifacts/17601318605)** |
| Build status and all artifacts | [Build #5 — all three jobs passed](https://github.com/Thatboer/Boer-Buddy/actions/runs/51186559222) |
| Newer builds | [Browse test-branch builds](https://github.com/Thatboer/Boer-Buddy/actions?query=branch%3Afeature%2Fboer-next-test-release) |

GitHub artifact downloads may require sign-in and expire. If a ZIP is unavailable, check the test-branch build history. The older binaries in `release/` are not the current build.

### Get started on Windows

1. Download and extract the **entire** Windows ZIP.
2. Open **`BOER-AI.exe`**; keep the included helper executables alongside it.
3. Explore in demo mode, or configure your own AI backend in Settings.

Unsigned development software: review the source and SHA256 manifest. Keep Windows security enabled.

## Features

<div align="center">
  <img src="docs/next-test-preview.jpg" alt="Six real BOER Buddy screens: characters, focus timer, backdrop options, analog clock, color themes, and deck editor" width="800" />
  <br /><sub>Real screens from build #5's LVGL simulator — not concept renders.</sub>
</div>

| Your desk | Your controls |
| :--- | :--- |
| **Personality** — animated robot, yellow duck, moon cat, or imported Java Minecraft skin on Windows. | **Quick Deck** — eight editable shortcuts with custom names, colors and ordering. |
| **AI chat** — keyboard and opt-in microphone; connect your own compatible model. | **Music** — album art, playback control, player switching and per-app volume. |
| **Focus** — rotary timer dial, focus/break intervals and adjustable gentle chime. | **PC monitor** — CPU, RAM and storage at a glance. |
| **Make it yours** — 12 themes, three clock styles and weather-aware desk backgrounds. | **Ask about your screen** — review an explicit capture before sending it to a configured local vision model on Windows. |

### What's new in build #5

- Restored BOER robot and redesigned duck and moon cat.
- Rotary focus dial and separate chime volume.
- Twelve themes, three clocks and optional city-based weather.
- Deck tile customization and a Windows local app picker.
- Opt-in screen analysis with compatible local vision models.

## Hardware

BOER Buddy runs as a Windows simulator without any hardware. For a dedicated touchscreen, the current firmware targets:

| Specification | Supported target |
| --- | --- |
| Display | Elecrow CrowPanel 5.0″, 800 × 480 |
| Board | DIS07050H, ESP32-S3 N4R8 |
| Memory | 4 MB flash, 8 MB PSRAM |
| PC link | Windows helper, trusted private LAN |

**Confirm the exact board revision before flashing.** Physical display, touch, Wi-Fi, microphone and encoder testing are not yet complete.

- [Hardware and flashing guide](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/HARDWARE.md)
- [Pairing your PC and panel](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/CROWPANEL-PAIRING.md)

## Development

BOER Buddy uses **C++17 / LVGL** for the UI, **PlatformIO** for firmware, and **Python** for Windows companion integrations.

| Documentation | Purpose |
| --- | --- |
| [Setup & controls](docs/GETTING-STARTED.md) | Full configuration, AI, music, focus and deck instructions |
| [PC companion](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/COMPANION.md) | Windows media, pairing and helper configuration |
| [Build workflow](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/.github/workflows/boer-buddy-control-center.yml) | Compiler, firmware and automated verification |

```sh
git clone https://github.com/Thatboer/Boer-Buddy.git
cd Boer-Buddy
git switch --track origin/feature/boer-next-test-release
```

**Verified for build #5:** firmware compilation and image checks, headless LVGL UI, 24 companion/account tests, and packaged Windows media-session testing. Real CrowPanel operation, live microphone, account authorization and a real local vision model still need device-level testing.

### Privacy and limitations

Demo mode requires no AI account. Voice and screen capture are explicit opt-ins; the screen preview sends a reviewed frame only to the configured local vision backend. Weather lookup sends the chosen city to Open-Meteo. Paired panel traffic is unencrypted on the LAN, so never expose the PC helper to the internet.

Media control depends on what the player exposes, imported skin persistence is Windows-only, and native wake detection requires an external voice service. Full operating details are in the [setup guide](docs/GETTING-STARTED.md).

---

<div align="center">
  <strong>BOER Buddy</strong><br />
  <sub>Built for the desk. Made to feel personal.</sub><br />
  <a href="https://github.com/Thatboer/Boer-Buddy/issues">Report a bug or suggest a feature</a>
</div>
