<div align="center">
  <img src="docs/branding/boer-buddy.svg" alt="BOER Buddy — Your desk, a little more alive" width="1200" />

  <h3>One companion. Your whole desk.</h3>
  <p>A customizable desktop AI companion and touch control center for Windows and 5-inch ESP32-S3 displays.</p>

  <p><strong><a href="https://thatboer.github.io/Boer-Buddy/">Try the live simulator</a></strong> · <a href="#download">Download</a> · <a href="#features">Features</a> · <a href="#hardware">Hardware</a> · <a href="#development">Development</a> · <a href="https://github.com/Thatboer/Boer-Buddy/issues">Issues</a></p>

  <p><strong>Windows</strong> &nbsp;•&nbsp; <strong>800 × 480</strong> &nbsp;•&nbsp; <strong>LVGL 9.2.2</strong> &nbsp;•&nbsp; <strong>ESP32-S3</strong></p>
</div>

## Try BOER Buddy in your browser

**[Open the project website and live demo](https://thatboer.github.io/Boer-Buddy/)** — explore the actual 800 × 480 native LVGL interface running in WebAssembly, no ZIP or account required. Real PC, Spotify, microphone, USB and AI connections remain in the Windows app.

## Download

> [!NOTE]
> **Development preview · Build #35** — the newest tested version is on the [next-test branch](https://github.com/Thatboer/Boer-Buddy/tree/feature/boer-next-test-release). The default branch still contains earlier application code. This is not a stable release.

| Platform | Package |
| :--- | :--- |
| Windows desktop | **[Download Windows installer](https://thatboer.github.io/Boer-Buddy/downloads/windows.html?download=1)** · [Installer test run](https://github.com/Thatboer/Boer-Buddy/actions/runs/51451456602) · [GitHub provenance](https://github.com/Thatboer/Boer-Buddy/attestations/86064215) |
| CrowPanel ESP32-S3 | **[Download firmware ZIP](https://thatboer.github.io/Boer-Buddy/downloads/BOER-Buddy-CrowPanel-35.zip)** · [CI archive](https://github.com/Thatboer/Boer-Buddy/actions/runs/51433388467/artifacts/17703853501) |
| Build status and all artifacts | [Build #35 — all three jobs passed](https://github.com/Thatboer/Boer-Buddy/actions/runs/51433388467) |
| Newer builds | [Browse test-branch builds](https://github.com/Thatboer/Boer-Buddy/actions?query=branch%3Afeature%2Fboer-next-test-release) |

The project website starts direct verified installer and firmware downloads, without a repository page, with [SHA256 checksums](https://thatboer.github.io/Boer-Buddy/downloads/SHA256SUMS.txt); no login required. GitHub CI archives may require sign-in and expire. The older binaries in `release/` are not the current build.

### Get started on Windows

1. Download and run the **BOER Buddy Windows installer**. No extracting is needed.
2. Open **BOER Buddy** from Start. It is a fixed 800 × 480 frameless window; drag the header to move it and use the in-app close button.
3. Explore in demo mode. Open PC Manager in Buddy's settings to connect the CrowPanel, configure AI, Spotify, the Deck and optional screen awareness.
4. Whisper and all seven Pocket conversational voices are already included. Alba and Whisper are selected on a fresh profile; previous preferences remain. Choose or preview voices in **Settings → Voice & PC link → Voices**. No separate voice pack or subscription required. [Voice setup](https://thatboer.github.io/Boer-Buddy/guides/local-voice.html).
5. To update, close Buddy and run the new installer. The existing installation and user settings are retained.

**Unsigned development preview:** Windows may warn or block the installer. Keep security enabled. The GitHub build provenance attestation verifies the installer came from our CI, not that Windows has trusted the publisher or that there are no vulnerabilities. Check [build verification](https://thatboer.github.io/Boer-Buddy/guides/verification.html) and run `gh attestation verify BOER-Buddy-Setup-35.exe --repo Thatboer/Boer-Buddy` to independently verify provenance.

## Features

<div align="center">
  <img src="https://raw.githubusercontent.com/Thatboer/Boer-Buddy/16bbb2b59655c4753fde9500b331c8a1212040f8/docs/next-test-preview-v4.jpg" alt="New LVGL screens showing the desk characters, focus scrubber, customizable clock, Music, and Deck" width="800" />
  <br /><sub>Real screens rendered by the new headless LVGL simulator — not concept renders.</sub>
</div>

| Your desk | Your controls |
| :--- | :--- |
| **Personality** — 11 expressive robot-style companions or imported Java Minecraft skin rendered as a compact Minecraft Drops-inspired avatar on Windows or synchronized to the paired CrowPanel. | **Quick Deck** — eight shortcuts configured on the PC, including authenticated OBS and local app launch. |
| **AI chat** — keyboard and opt-in microphone; ChatGPT, Gemini, Claude or your own OpenAI-compatible model. | **Music** — album art, playback control, player switching, and native Spotify volume (no mixer fallback). |
| **Focus** — whole-surface draggable ten-second dial, focus/break intervals and adjustable gentle chime. | **PC monitor** — CPU, RAM and storage at a glance. |
| **Make it yours** — 12 distinct rainbow-ordered themes, independent desk and screensaver clocks plus five rooms, day/night rain and snow, fog, storm and more. | **Ask about your screen** — review a single frame on Windows or the connected CrowPanel; local vision only. |

### Latest revision

- **Panel-first controls:** select or preview any of the seven included Pocket voices from Buddy. Preview does not alter the saved voice or microphone settings.
- **USB-only clock:** synchronize current PC time and timezone without Wi-Fi or internet, while preserving manual timezone control.
- **CrowPanel custom skin:** import and save a Minecraft PNG on Windows, then sync it from Characters → Custom skin on the paired panel. The exact RGBA atlas uses the same native renderer in PSRAM; reconnecting to the PC restores it after reboot.

- **Everyday experience:** the desk shows the active focus countdown or playing song with a one-tap shortcut; focus and break presets are remembered separately, and an expiring local PC activity hint keeps Buddy alert without collecting inputs or screenshots.

- **Living companion:** varied natural blinks, glances and idle movements; visible reactions to music, focus, timer completion, connecting to the PC and returning after inactivity. The same native renderer runs on Windows, CrowPanel and in the web demo. No spontaneous speech or screenshot monitoring.

- **Local speech:** bundled CPU-only Whisper Base English recognition and seven selected conversational Pocket voices (Alba, Anna, Mary, Vera, Charles, Michael, George). Alba is recommended. Eight Kokoro voices and John / LJ Speech Piper remain optional, alongside Windows fallback. Voice-mode replies use warm, concise conversational phrasing while typed chat remains unchanged. No cloud speech account or permanently loaded model required; Windows speech remains available. [Local voice setup guide](https://thatboer.github.io/Boer-Buddy/guides/local-voice.html).

<div align="center">
  <img src="https://thatboer.github.io/Boer-Buddy/assets/minecraft-drops-preview.png" alt="Minecraft Drops skin renderer examples" width="350" />
  <img src="https://thatboer.github.io/Boer-Buddy/assets/rainbow-theme-preview.png" alt="Actual rainbow theme picker and palette previews" width="350" />
</div>

- **Microphone:** waits for the packaged Windows helper to become ready before starting capture. Releasing before readiness cancels safely; clear diagnostics distinguish old helper, disconnected service and missing default input.
- **Creator identity:** BOER Buddy identifies its app creator as Jesse Bohmer, while naming the connected AI model or provider accurately when asked.
- **Minecraft Drops:** clean oversized upright head, shaded right side, tiny body, accurate skin pixels and transparent overlays; classic/slim and legacy formats. [Actual skin renderer preview](https://github.com/Thatboer/Boer-Buddy/blob/85f155de8dd1df56576ab4d90aa1e383685c252b/docs/minecraft-drops-preview.png).
- **Themes:** rainbow-ordered swatches, distinct electric cyan, preserved theme IDs and readable accent colors.

- **Touch-first focus:** drag anywhere across the moving tick dial, without hunting for a tiny handle.
- **Desk scenes:** full illuminated windows; rain and snow day/night variants, animated fog and clouds, thunderstorms and sunrise; coastal study and space observatory join three existing rooms.
- **Companions:** 11 built-in robots with expressive species details, plus a UV-accurate Minecraft Drops-inspired pixel avatar renderer with an upright oversized head, shaded side and compact animated body.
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

- [Hardware and flashing guide](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/HARDWARE.md)
- [Wired USB PC link](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/USB-LINK.md)
- [Pairing your PC and panel](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/CROWPANEL-PAIRING.md)

## Development

BOER Buddy uses **C++17 / LVGL** for the UI, **PlatformIO** for firmware, and **Python** for Windows companion integrations.

| Documentation | Purpose |
| --- | --- |
| [Setup & controls](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/GETTING-STARTED.md) | Full configuration, AI, music, focus and deck instructions |
| [PC Manager / OBS / Spotify](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/INTEGRATIONS.md) | Optional integrations and deck tile setup |
| [USB PC link](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/USB-LINK.md) | Plug the CrowPanel into Windows and check the connection |
| [Local voice packs](https://thatboer.github.io/Boer-Buddy/guides/local-voice.html) | Included Whisper recognition and seven Pocket voices, optional Kokoro/Piper and voice preview |
| [AI providers](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/AI-PROVIDERS.md) | Gemini, Claude and local model configuration |
| [Screen awareness](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/SCREEN-AWARENESS.md) | Explicit reviewed local-only snapshots |
| [PC companion](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/COMPANION.md) | Windows media, pairing and helper configuration |
| [Build workflow](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/.github/workflows/boer-buddy-control-center.yml) | Compiler, firmware and automated verification |

```sh
git clone https://github.com/Thatboer/Boer-Buddy.git
cd Boer-Buddy
git switch --track origin/feature/boer-next-test-release
```

**Verification:** Build 35 passed native firmware, simulator, packaged Windows and installer upgrade tests. The prior Build 33 also passed 12 repeated full native UI runs; 111 local Python tests; AddressSanitizer and UndefinedBehaviorSanitizer checks (leak detection disabled); actual frozen Windows helper avatar/clock/presence/voice-choice routes; firmware compilation and image checks, headless LVGL UI, network and bridge tests, Python voice, provider and manager regression tests, simulated USB transport, packaged PC manager smoke test and actual Windows media-session tests, packaged voice endpoint check (runner has no microphone), expanded skin and all twelve theme-selection regressions, verified bundled voice-model integrity and offline availability in a fresh Windows profile, actual packaged synthesis-to-Whisper transcription for all approved Pocket voices plus separate optional voice regression. Real CrowPanel operation and USB driver, live microphone, Spotify consent, Gemini/Claude authorization, OBS streaming and a real local vision model still need device-level testing. BOER Buddy itself is free; cloud providers may have separate account/API requirements. Native Spotify volume requires Premium.

### License and privacy

Original BOER Buddy source code is available under the [MIT License](LICENSE). Third-party components and model assets retain their own licenses. See the [privacy policy](docs/PRIVACY.md). Independent Windows signing is being investigated; currently published installers remain unsigned.

### Privacy and limitations

Demo mode requires no AI account. Voice and screen capture are explicit opt-ins; the screen preview sends a reviewed frame only to the configured local vision backend. Weather lookup sends the chosen city to Open-Meteo. Paired panel traffic is unencrypted on the LAN, so never expose the PC helper to the internet.

Media control depends on what the player exposes, custom skin files are stored on Windows and synchronized to the paired panel's PSRAM (offline power-cycle storage is not yet implemented), and native wake detection requires an external voice service. Full operating details are in the [setup guide](https://github.com/Thatboer/Boer-Buddy/blob/feature/boer-next-test-release/docs/GETTING-STARTED.md).

---

<div align="center">
  <strong>BOER Buddy</strong><br />
  <sub>Built for the desk. Made to feel personal.</sub><br />
  <a href="https://github.com/Thatboer/Boer-Buddy/issues">Report a bug or suggest a feature</a>
</div>
