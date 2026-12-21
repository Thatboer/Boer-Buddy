# BOER AI build report

## Result

The release contains a working Windows x64 simulator, the shared LVGL 9.2.2 C++ source, a PlatformIO board definition and two ESP32-S3 images. Both targets built again from clean copies of the packaged source. The Windows executable was exercised under Wine. Physical Windows, CrowPanel and production BoerGPT testing remain open.

[Launch guide](README.md) · [20-second simulator capture](docs/Simulator.mp4) · [Hardware and flashing](docs/HARDWARE.md) · [PC companion](docs/COMPANION.md) · [Checksums](release/SHA256SUMS.txt)

## Scope and implementation

The available workspace contained the request and reference recording. The existing Windows simulator source and BoerGPT endpoint were unavailable. Work took place in a separate project. No existing simulator, production server, repository, API key or device was changed. There is an optional CMake integration helper for an existing LVGL target.

The recording shows persistent tabs near 00:36, an expressive assistant at 00:43, a desk scene around 00:57, and a focus/break timer near 01:04. BOER uses a new violet night scene, robot shell, animated eyes and antenna, touch controls and five destinations. The rendering code generates the scene without loading any external artwork.

| Area | Implemented behavior |
| --- | --- |
| Display | Native 800 × 480 RGB565, touch-sized controls, animated tab indicator, six selectable assistant states, chat avatar and animated desk |
| Conversation | Configurable base, live model list or manual ID, SSE and JSON, recent chats, history, new chat, on-screen keyboard, offline status and automatic re-probe |
| Desk tools | Clock, date, focus and break timer, adjustable brightness, network form, display sleep, moving-clock saver, diagnostics |
| PC service | Host metrics, media keys, VLC and playerctl adapters, optional fixed-upstream chat relay |
| Voice | PC push-to-talk, local speech API, WAV playback, British voice selection, optional Vosk wake detection. Requires separate models and PC audio devices |
| Device | ESP-IDF RGB driver, GT911 input, optional V3 expander sequence, LEDC, NTP, Preferences and Wi-Fi reconnect |

The application runs LVGL on one thread. A separate worker uses WinHTTP or the ESP HTTP client and delivers events through a bounded queue. The controller limits how much history goes into each request. Chat data lives in RAM. Server configuration, display settings, model selection and network preferences persist across restarts. Configuration changes invalidate stale network results.

## Verification

| Check | Outcome and limits |
| --- | --- |
| Windows build | Passed MinGW-w64 cross-compilation, including a fresh build from the ZIP source. The executable imports only Windows system DLLs. A separate CMake harness linked the attachment helper against an existing prebuilt LVGL 9.2.2 target. |
| Simulator startup | Launched the x64 binary under Wine 10 and Xvfb. Window inspection reported an 800 × 480 client. Used mouse events and keyboard input, connected to a local test server, relaunched with the saved live setting, and received a response. [Capture](docs/Fixture.png) |
| Navigation | Passed the headless LVGL test using pointer events and the actual shared rendering code. Visited all 17 destinations including the editor, model picker, history, diagnostics, sleep and saver. Checked flush boundaries and inspected rendered screens. |
| Animation | Six state captures produced distinct character regions. The desk targets 20 updates per second with a 50 ms interval. A desktop release run processed 200 simulated animation ticks plus LVGL in 17 ms of host compute time. This measures headless execution with a virtual clock. Panel FPS and scanout stability require hardware. |
| API | Direct and relay tests recovered from an initial HTTP 503, discovered a model, read an early partial response before completion, preserved conversational context, accepted JSON fallback and flagged a truncated stream. No production request was sent. |
| Persistence and wake | Verified serialized settings including model, SSID and brightness, checked simulated display-off and wake restoration, and confirmed Win32 live-mode persistence under Wine. NVS power-cycle testing remains open. |
| Companion | Displayed live host readings. Three integration tests passed for metrics and all five VLC commands, voice and wake-event handling, and client restrictions. The tests used a local VLC substitute, generated PCM, in-memory audio devices and fake speech endpoints. They did not assess physical playback, wake accuracy or accent quality. |
| Runtime instrumentation | The clean Linux UI and network suites completed under AddressSanitizer and UndefinedBehaviorSanitizer without reported errors. |
| Firmware | PlatformIO 6.2.0, Espressif32 6.10.0 and Arduino-ESP32 2.0.17 built successfully. The compiled partition table was decoded and checked. Esptool reported a valid image checksum and hash. The four input files matched their bytes at the intended merged offsets. |

The clean Windows rebuild differed only in PE timestamp/checksum fields. The firmware rebuild differed in the embedded ELF digest and the resulting image checksum and hash. The release manifest corresponds to the distributed files.

## Size and resource budget

| Measurement | Result |
| --- | ---: |
| PlatformIO application flash | 1,353,841 / 3,145,728 bytes (43.0%) |
| PlatformIO static RAM | 54,036 / 327,680 bytes (16.5%) |
| Merged binary at 0x0000 | 1,419,744 bytes |
| App-only binary at 0x10000 | 1,354,208 bytes |
| Windows executable | 1,225,728 bytes |

The panel requests one 768,000-byte RGB framebuffer, 672,000 bytes for the background, working scene and expanded image, and a 38,400-byte LVGL transfer strip. Those allocations total 1,478,400 bytes. Dynamic network buffers, widgets, queues, transcript text, task stacks, Wi-Fi and allocator overhead are additional. Static link metrics cannot predict free heap at runtime. Diagnostics exposes live values on the board.

## Important limitations

- Confirm the physical DIS07050H revision, boot mode, touch orientation, stable display timings and power supply before regular use. The merged image overwrites saved preferences. Follow the [backup steps](docs/HARDWARE.md).
- Live service compatibility depends on your API route, model IDs and authentication policy. The optional relay can keep the key on the PC. The panel link is plaintext and requires an isolated trusted network.
- The app uses the PC for audio. No panel microphone or speaker is assumed. Wake detection and voice playback require local software, models and real audio verification. Media keys offer estimated play state unless a player integration supplies it.
- The simulator uses a Win32 window and WinHTTP. Its original counterpart was unavailable. The optional helper has not been run inside the user's project.
- Windows-only integration, real Wi-Fi behavior, NVS retention and panel resource usage are listed in [ROADMAP.md](ROADMAP.md).
