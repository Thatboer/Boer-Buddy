# Boer-Buddy

**BOER AI** is a touch-operated desk assistant for Windows x64 and the Elecrow CrowPanel 5.0-inch HMI. Both builds use the same 800 × 480 LVGL 9.2.2 interface. A local BoerGPT server handles inference.

[**Download the complete ZIP**](https://github.com/Thatboer/Boer-Buddy/archive/refs/heads/main.zip) · [Windows app](release/BOER-AI.exe) · [20-second tour](docs/Simulator.mp4) · [Test report](FINAL_REPORT.md)

![BOER AI desk screen showing the clock, animated assistant and touch controls](docs/Desk.png)

## Choose a starting point

| Goal | What you need | Instructions |
| --- | --- | --- |
| Try the app on a PC | Windows x64. No server or board required | [Windows quick start](#windows-quick-start) |
| Get real AI answers | An OpenAI-compatible BoerGPT endpoint | [Connect BoerGPT](#connect-boergpt) |
| See CPU and memory or control music | Python 3.11 or 3.12 on the PC | [PC companion](#pc-companion) |
| Talk to BOER | PC microphone, speakers or headphones, and local speech models | [Voice setup](#voice-setup) |
| Install on hardware | CrowPanel **DIS07050H, ESP32-S3-WROOM-1-N4R8**, USB-C data cable | [CrowPanel installation](#crowpanel-installation) |
| Modify or rebuild | C++17 and CMake for Windows, PlatformIO for the ESP32-S3 | [Developer setup](#developer-setup) |

> [!IMPORTANT]
> The Windows executable was cross-compiled and run under Wine. Both firmware images passed offline build and image checks. A native Windows machine, the physical panel, real audio devices and your production BoerGPT deployment still need verification.

## Development preview: characters and connections

This branch contains new source changes. The packaged `release/BOER-AI.exe` and firmware images are still from the previous release; rebuild before testing new features. Do not flash older binaries expecting these changes.

- Open Settings → Characters to choose the original BOER robot, Yellow Duck, or Violet Cat. The selection is saved and applies to desk and chat.
- Open Settings → Companion → Wake word to enter an English wake phrase (1–32 letters; single spaces). The local Vosk listener uses this phrase while wake detection is enabled. Update both the companion and firmware/simulator together; recognition depends on the speech model and requires actual microphone testing.
- Open Settings → AI connections → Backend to choose BoerGPT, LM Studio, Ollama, the existing PC relay, or a custom compatible local endpoint. Confirm the API base address and then select Live. On the panel, replace the example IP with the reachable local server address.
- Consumer chat subscriptions are not interchangeable with API credentials. The Windows-only ChatGPT plan connection preview is described below. Other direct cloud account sign-ins are not implemented. Integrations must use official provider-supported authorization and comply with age eligibility and safety requirements; no password, session-cookie or browser scraping is used.

## Polished Windows preview

- Resize or maximize the simulator while preserving the CrowPanel's exact 800 × 480 logical layout.
- Settings → Characters has touch-friendly portrait cards and a live expression preview. The yellow duck has a new feather tuft and speaking animation.
- Chat has starter prompts. They fill the editor without sending a request automatically.
- Account controls reopen the existing connection helper rather than starting duplicates; interrupted sign-in can be cancelled.
- ChatGPT model choices show the account-provided display names. Manual model IDs are unavailable for ChatGPT; local backends still support manual IDs.
- Account changes, revoked grants and outdated helpers are handled without sending previous account conversations. No silent fallback or additional billing route.

The physical ESP32 firmware has not been rebuilt or tested; this ZIP is a Windows preview only. Live authorization requires an eligible account and user consent.

## Sign in with ChatGPT (Windows preview)

The ChatGPT preview uses the official Sign in with ChatGPT personal/local client flow. Keep `BOER-AI.exe` and `BOER-ChatGPT.exe` in the same folder. From the new simulator, open **Settings → AI connections → Backend → Continue with ChatGPT**. In the connection window, select Continue with ChatGPT, complete authorization in your default browser and approve eligible plan usage. If under 18, obtain parent or guardian permission before proceeding. OpenAI controls eligibility, authorization, usage limits and account restrictions. No password, cookies, personal API key or existing conversation access is required.

The helper uses Windows user-scoped encrypted storage and an authenticated loopback-only connection on port 8766. Leave the helper window open when chatting. In Settings → AI connections → Model, choose a model listed by your authorized account. **Manage usage** opens ChatGPT's usage settings. Disconnect stops local requests and attempts to revoke the renewable session; if revocation cannot be confirmed, disconnect the app in ChatGPT settings. Closing the helper stops the relay but retains the encrypted connection for the next launch. A signed-in model runs in the cloud. It does not automatically share past chats or memory with BOER Buddy. This preview is not an approved substitute for parental or provider controls.

This is a Windows-only local preview, not a new ESP32 firmware. The existing firmware and release files are unchanged. The live sign-in and a real account response must be tested on your own eligible account; the automated tests use mocked data and never authenticate or consume a plan allowance.

## Windows quick start

1. Sign in to GitHub with access to this private repository. Choose **Code → Download ZIP** or use the [complete ZIP](https://github.com/Thatboer/Boer-Buddy/archive/refs/heads/main.zip). A single file can also be downloaded from its GitHub page using **Download raw file**.
2. In File Explorer, right-click the ZIP and choose **Extract All**. Open the extracted folder containing `README.md`, `release` and `platformio.ini`. For the main branch this folder is usually `Boer-Buddy-main`.
3. Open **release → BOER-AI.exe**. The unsigned x64 application uses Windows system libraries. Simulation requires no installer, account with an AI provider, Python or network connection.
4. Look for **Simulation** in the top bar. Tap **Ask BOER**, enter `Help me focus` and select **Send**. A sample reply should appear in Chat. A mouse click acts as a touch. Drag the conversation to scroll. Enter submits a message, Escape cancels and Ctrl+V pastes printable ASCII.
5. Press and hold **Hold to talk**, then release. In Simulation this runs a sample voice interaction with the microphone off. To cycle through all six visual states open **Settings → Diagnostics → Test assistant states**.

Simulation provides sample conversations, music, PC readings and Wi-Fi controls. The clock and focus timer use real time. Use fictional Wi-Fi details in the simulator. Windows manages the actual network connection.

### Check your downloads

Open PowerShell **in the folder containing this README** for all Windows commands below. You can type `powershell` into that folder's File Explorer address bar and press Enter. To verify the three downloaded binaries, compare their hashes to [the release manifest](release/SHA256SUMS.txt).

```powershell
Get-Content .\release\SHA256SUMS.txt | ForEach-Object {
    $expected, $name = $_ -split '\s+', 2
    $file = Join-Path '.\release' $name
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) {
        throw "Checksum mismatch for $name"
    }
    Write-Output "Verified $name"
}
```

Expect three verified filenames. If any hash differs, stop and download a fresh copy from the same version. The manifest applies to the packaged binaries. Local rebuilds can have different timestamps and checksums.

## Connect BoerGPT

Use the API base for your existing server. Replace example IPs, ports and paths with those of your setup. The app appends `/models` and `/chat/completions` automatically.

| Connection | BoerGPT → API base | Companion → Address |
| --- | --- | --- |
| Simulator and server on the same PC | `http://127.0.0.1:1234/v1` | Optional `http://127.0.0.1:8765` |
| Panel with a LAN-accessible server | `http://192.168.1.20:1234/v1` | Optional `http://192.168.1.20:8765` |
| Panel through the PC relay | `http://192.168.1.20:8765/v1` | `http://192.168.1.20:8765` |

1. Confirm that the service is running. For an unauthenticated local service you can test discovery in PowerShell with `(Invoke-RestMethod 'http://127.0.0.1:1234/v1/models').data.id`. This should list available model IDs if the server implements discovery.
2. On the panel, connect to **Settings → Wi-Fi** first. Use the PC's reachable LAN address. The address `127.0.0.1` on the panel points back to the panel itself.
3. Tap **Simulation** in the header or open **Settings → BoerGPT**. Choose **API base**, enter the address including its version path and select **Apply**. Leave off the final `/chat/completions`.
4. Tap **Connection mode** to select **Live**. Switching modes or changing the API base clears recent chats so previous conversations stay separate.
5. Open **Model**. Choose a listed model to save it. The app lists up to 24 models and automatically tries the first if none was selected. If discovery returns 404 or 405, choose **Enter model ID** and enter the exact name supplied by your server.
6. Open **Chat → New chat** and send a short test. A streamed reply should appear progressively. Standard single JSON replies also work. If a connection is lost, BOER retries discovery. Tap **Connection** for a manual check. Failed messages are never resent automatically.

### Credentials and privacy

Windows supports plain HTTP and system-validated HTTPS through WinHTTP. For authenticated HTTPS, provide `BOER_TRUSTED_BASE` and `BOER_API_KEY` through your secret manager in the process environment before launching BOER. The trusted base must exactly match the configured HTTPS API base without a trailing slash. The key is sent only to the matching model and chat routes. Never put credentials in a URL, screenshot, source file or Git commit.

The panel uses plain HTTP on a trusted isolated network. A PC relay can hold an upstream token and provide HTTPS to the server. Traffic between the panel and PC remains unencrypted. Keep the service off public networks and avoid port forwarding.

## PC companion

This optional service supplies system statistics, music controls, a BoerGPT relay and PC audio. Direct chat works without the service. The commands below create an isolated Python environment.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r companion\requirements.txt
.\.venv\Scripts\python.exe companion\boer_pc.py
```

Leave this terminal open. In a second PowerShell window, run `Invoke-RestMethod http://127.0.0.1:8765/status`. You should see CPU, memory and disk percentages. In BOER, set **Settings → Companion → Address** to `http://127.0.0.1:8765`, choose Live mode, then open **System** or **Music**. Start playback in a media player before trying the controls. Windows media keys provide an estimated play state. See [VLC and playerctl instructions](docs/COMPANION.md#monitoring-and-music) for player-reported metadata.

### Connect a physical panel through the relay

Stop any existing companion with Ctrl+C. Use `ipconfig` on the PC to find its private IPv4 address and **Settings → Diagnostics** on the panel to find its address. This example assumes PC `192.168.1.20`, panel `192.168.1.42`, and BoerGPT listening on the PC at port 1234.

```powershell
.\.venv\Scripts\python.exe companion\boer_pc.py --bind 192.168.1.20 --allow 192.168.1.42 --boer-api http://127.0.0.1:1234/v1
```

Use the relay row in the address table above. For authenticated upstream access, set `BOER_BRIDGE_KEY` on the PC through a secret manager. This requires a loopback or HTTPS upstream. Restrict inbound firewall access to the panel IP on your private network. The allowlist alone cannot protect traffic on an untrusted LAN. Full details are in the [companion guide](docs/COMPANION.md).

## Voice setup

Audio capture and playback happen on the **companion PC**. Use a headset or a microphone and speakers. The panel needs no wired audio hardware for this route. You need a separate running service that implements `/audio/transcriptions` and `/audio/speech` with 16-bit PCM WAV output. Models and weights are separate downloads.

1. Complete the PC companion setup and stop its running process with Ctrl+C.
2. Install the voice dependencies and restart with your real speech service address and model IDs. The example selects Kokoro's British English `bf_emma` voice.

```powershell
.\.venv\Scripts\python.exe -m pip install -r companion\voice-requirements.txt
.\.venv\Scripts\python.exe companion\boer_pc.py --speech http://127.0.0.1:9000/v1 --stt whisper-1 --tts kokoro --voice bf_emma
```

3. For a panel, include the same `--bind`, `--allow` and optional `--boer-api` flags in this command. Set the companion address first. Changing the address turns off voice and wake options.
4. Select **Live** and **Settings → Companion → Push to talk → On**. Allow microphone access for the PC process if prompted. Hold the mic button, speak, then release. The PC records up to 15 seconds. BOER displays the transcript and requests speech for up to 1,200 characters of the reply. Typed chats stay silent.
5. For hands-free **BOER** activation, [install Vosk and an English wake model](docs/COMPANION.md#optional-boer-wake-word). Add `--wake-model` to the command and enable **BOER wake events** on the device. Wake detection can continue during display sleep. Stop the companion to end listening immediately.

## CrowPanel installation

> [!WARNING]
> Confirm **Elecrow DIS07050H**, **ESP32-S3-WROOM-1-N4R8**, **4 MB flash**, **8 MB octal PSRAM** and **800 × 480 capacitive RGB**. This build targets the standard 5.0-inch panel. Other models including CrowPanel Pro require a separate wiring review. The full image overwrites the bootloader, application and saved preferences. Back up your board before writing anything.

| File | Flash offset | Use |
| --- | --- | --- |
| [BOER-CrowPanel5-full.bin](release/BOER-CrowPanel5-full.bin) | `0x0000` | First BOER installation including bootloader, partition table and boot metadata |
| [BOER-CrowPanel5-app.bin](release/BOER-CrowPanel5-app.bin) | `0x10000` | Later updates on the matching BOER partition layout only |

### Back up and identify the board

Read the [wiring, revision and recovery guide](docs/HARDWARE.md). Connect the panel using a USB-C data cable. Find the port in Windows Device Manager under **Ports (COM & LPT)**. Close any serial monitor. Replace `COM5` below and keep this PowerShell session open.

```powershell
$port = 'COM5'
py -3 -m venv .flash
.\.flash\Scripts\python.exe -m pip install "esptool>=4.7,<5"
.\.flash\Scripts\python.exe -m esptool --chip esp32s3 --port $port flash_id
```

Continue only for a standard unlocked ESP32-S3 with **4 MB** reported. If secure boot or flash encryption is enabled, use your board's provisioning process. Back up the original contents outside the repository.

```powershell
$backup = Join-Path $HOME ("original-crowpanel-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + ".bin")
.\.flash\Scripts\python.exe -m esptool --chip esp32s3 --port $port read_flash 0x0 0x400000 $backup
if ($LASTEXITCODE -ne 0 -or (Get-Item $backup).Length -ne 4194304) { throw "Backup failed" }
Write-Output "Backup saved to $backup"
```

Store the backup securely. It can contain Wi-Fi credentials. Use the checksum check above on the downloaded images.

### Flash the full image once

```powershell
$image = '.\release\BOER-CrowPanel5-full.bin'
.\.flash\Scripts\python.exe -m esptool --chip esp32s3 --port $port --baud 460800 write_flash 0x0 $image
if ($LASTEXITCODE -ne 0) { throw "Write failed" }
.\.flash\Scripts\python.exe -m esptool --chip esp32s3 --port $port verify_flash 0x0 $image
```

After successful verification, press RESET. Expect the simulated desk. Test all four touch corners, brightness and wake. Connect to a 2.4 GHz network using **Settings → Wi-Fi → SSID → Wi-Fi password → Connect**. Check the IP and detected display hardware in **Diagnostics**. Then follow [Connect BoerGPT](#connect-boergpt).

For later app-only updates use the [0x10000 instructions](docs/HARDWARE.md#later-app-update). Do not flash the app-only binary at zero.

### Rebuild the firmware

A board is unnecessary for compilation. PlatformIO downloads the free toolchain on first use. Run the merge script only when you want to replace the two files in `release` with your own build.

```powershell
py -3 -m venv .pioenv
.\.pioenv\Scripts\python.exe -m pip install platformio==6.2.0
.\.pioenv\Scripts\pio.exe run -e crowpanel5
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
.\.pioenv\Scripts\python.exe tools\merge.py
```

See [platformio.ini](platformio.ini), the [board definition](boards/crowpanel5-n4r8.json) and [partition table](partitions.csv) for exact settings. Rebuilt binaries require fresh checksums.

## Everyday controls

| Control | What it does |
| --- | --- |
| Desk | Shows the animated room, clock and date. Tap the robot to return to chat. |
| Chat | Use History to reopen a conversation or New chat to start another. |
| Focus | Select Focus or Break, adjust with minus and plus, then start, pause or reset. The timer continues across tabs. |
| Music | Sends previous, toggle, next and volume commands through the PC companion. |
| System | Shows CPU, memory and disk usage and links to device diagnostics. |
| Moon | Turns the display off. Tap the panel to wake. This is display sleep, with the processor still running. |
| Settings → Display and clock | Adjust brightness, screen saver delay and UTC offset. Zero minutes disables the saver. The simulator defaults to PC local time. The panel starts in UTC and needs NTP for the clock. |

The app keeps up to five chats with six recent exchanges each in RAM. Closing or rebooting clears them. The context budget is 11 messages and 16 KiB of content. Input is limited to 768 characters, and output to 6,144 bytes per response. The built-in Montserrat fonts are primarily for Latin text. Some Unicode characters will be missing.

Windows settings live in `%LOCALAPPDATA%\BOER-AI\settings.json`. To reset, close BOER and rename that file. Firmware uses NVS. Wi-Fi credentials on the device require physical protection. Use **Forget** before transferring the panel to someone else.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Always getting the same answer | Check the header. In Simulation, replies come from the built-in demo. Select Live and confirm the model ID. |
| Server unreachable | Check the server port and version path. Test model discovery from the PC. On a panel replace loopback with a reachable LAN address or use the relay. |
| Access denied | Check the upstream's authentication method. Restart the app or service after changing environment variables. Never paste a key into the address field. |
| Manual model | Discovery returned 404 or 405. Use **Model → Enter model ID** and try a new chat. |
| PC monitor disconnected | Keep the companion terminal open. Check the address without `/v1`, the allowed panel IP and the private firewall rule. |
| No sound | Confirm Live mode and the push-to-talk switch. Typed messages stay silent. Test the PC default microphone and output device, then check the speech model IDs and WAV support. |
| No serial port or upload times out | Try a USB data cable and check the USB-to-UART driver. On V1 hold BOOT, press and release RESET, then release BOOT while connecting. Retry at 115200 baud. |
| Blank or unresponsive panel | Verify the model and power supply. Check serial logs at 115200 baud for PSRAM status and GT911 at 0x5D or 0x14. Follow the [hardware checklist](docs/HARDWARE.md#bring-up-checklist). |
| Wrong time | On the panel check Wi-Fi and NTP access, then set the UTC offset under **Display and clock**. |

## Developer setup

Clone the private repository with a GitHub account that has access, or use the downloaded ZIP. LVGL 9.2.2 and ArduinoJson 7.3.1 sources are included.

```sh
git clone https://github.com/Thatboer/Boer-Buddy.git
cd Boer-Buddy
```

| Location | Purpose |
| --- | --- |
| [src/app.cpp](src/app.cpp), [widgets.cpp](src/widgets.cpp), [scene.cpp](src/scene.cpp) | Shared screens, controls, pixel artwork and animation |
| [src/assistant.cpp](src/assistant.cpp), [net.cpp](src/net.cpp), [transport.cpp](src/transport.cpp) | Conversation state, streaming parser, network queue and HTTP adapters |
| [src/windows.cpp](src/windows.cpp), [board.cpp](src/board.cpp) | Win32 and ESP32-S3 display, input, settings and hardware support |
| [companion](companion) | Optional local PC, audio, media and relay services |
| [tests](tests) | Headless UI and local API, relay and audio tests |

### Build the Windows simulator

The prebuilt EXE is the fastest way to run. For a free source rebuild, use the MSYS2 UCRT64 shell with the 64-bit GCC, CMake and Ninja packages.

```sh
pacman -S --needed mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-cmake mingw-w64-ucrt-x86_64-ninja
cmake -S . -B build-win -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build-win
./build-win/BoerAI.exe
```

Run the build commands in the directory containing this README. The ZIP includes the required LVGL and ArduinoJson source. Linux cross-builds use `-DCMAKE_TOOLCHAIN_FILE=tools/mingw.cmake` with the POSIX variant of MinGW-w64. The native Windows shell commands have not been run on a physical Windows machine.

### Reuse a CMake LVGL project

Use a separate working copy. If your project exports a compatible LVGL 9.2.2 library target, add the following **after** that target is defined. Replace the example path and target name as needed.

```cmake
include("C:/BOER/Boer-Buddy/tools/attach.cmake")
boer_add_simulator(lvgl::lvgl)
```

Build target `BoerAI` alongside the original executable. This helper creates its own Win32 window and entry point and reuses the supplied library. Use CMake 3.18+, C++17, RGB565, the same LVGL configuration across all translation units, Montserrat 14/16/20/24/32/48, LVGL image, label, keyboard and text area widgets. Compare [include/lv_conf.h](include/lv_conf.h) with your current configuration before attaching. Make sure the target exports its configuration and include paths. A mismatch can cause an ABI error. If settings differ, keep the standalone build.

To keep a custom simulator's own window, exclude `src/windows.cpp`, provide the functions in `include/platform.hpp`, reuse `src/transport.cpp`, call `App::start()` after LVGL display and input initialization, then call `App::tick()` before `lv_timer_handler()`. Forward pointer activity to `App::activity()`, characters to `App::key()` and call `Net::shutdown()` on exit. Initialize LVGL only once.

### Run the automated tests

Read [HARDWARE.md](docs/HARDWARE.md) before writing a binary. The application-only image and merged image use different offsets. No hardware flash was performed.

On Linux with a C++17 compiler, CMake, Ninja, libcurl development headers and Python 3.10+, run the shared UI test, local OpenAI protocol fixture and optional companion tests from the project root.

```sh
cmake -S . -B build-tests -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build-tests
ctest --test-dir build-tests --output-on-failure
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r companion/requirements.txt
python3 tests/fixture.py --test ./build-tests/BoerAI
python3 tests/bridge_test.py ./build-tests/BoerAI
python3 tests/companion_test.py -v
```

The Linux target is a headless LVGL test harness. It writes PPM captures to its working directory. For a manual Windows API test, run `py tests/fixture.py` on a PC where port 1234 is free. Set the live API base to `http://127.0.0.1:1234/v1` and use the **fixture** model. Send `hello`, then `again`, then `truncate` to check streaming, context and error handling. This server produces deterministic test output. Stop it with Ctrl+C before using your actual server.

[Third-party software](docs/THIRD_PARTY.md) · [Build and test details](FINAL_REPORT.md)



## Skin and media preview
Open Settings > Avatars > Custom skin and select a local PNG. Standard Java 64x64 and 64x32 legacy textures, plus integer-scaled versions through 1024px wide, are supported. Choose Classic or Slim arms, then Use this avatar. This is a custom miniature block-art renderer, not a full Minecraft model. Textures are stored on this PC only, in the BOER-AI local app data directory. Arbitrary Bedrock geometry is not supported. The Windows preview does not yet transfer imports to ESP32 firmware.

Open Music to start the PC link automatically. If needed, select Reconnect PC link. The packaged simulator uses a dedicated localhost port 8767 independent of AI and voice settings. If the native projection fails, the companion tries the Windows PowerShell media bridge; if neither works it identifies media-key-only mode rather than claiming metadata is live. The bundled PC service binds only to localhost by default. Windows media sessions provide real track title, artist, playback status and track controls for supported apps. If multiple sessions exist, Switch player cycles between them. Play/pause and skip support depends on each app. Volume controls change Windows system volume. Music works while the AI is in simulation mode too. For the ESP32, run the companion on your private LAN with explicit panel IP allowlisting.


### Chibi avatar refinement
Imported Java skins now render as short, oversized-head block avatars with a broad shaded side,
small body, and grounded feet. The source UV pixels and transparent skin overlays are preserved.
The gallery and skin editor render a native-resolution portrait. Name your custom avatar in
the skin preview, choose Classic or Slim arms, then apply. Existing saved skins still load.
The skin reacts to listening, processing, speaking, disconnection, and errors. The original
duck, cat, robot, settings, music, and AI backends are unchanged.



### Music artwork preview
Windows media thumbnails are decoded locally on the PC to a bounded 220x220 RGB565 frame. The simulator requests a thumbnail only when its content changes, and clears the old cover immediately on track or source changes. When a player does not publish a thumbnail, the purple placeholder remains. No remote artwork lookup or account credentials are required. The physical ESP32 build has not been verified for this feature; this is the Windows preview.

### Voice and media refinement (Windows preview)

The new simulator-owned PC helper uses localhost port 8768 and exits with the simulator
(Windows job object plus parent-process watchdog). It does not terminate older helper
instances or third-party applications. Close an old standalone helper separately if needed.

In Settings > Voice & PC link, select Windows microphone (offline), enable Push to talk,
then hold the button until Listening and speak. Release to transcribe locally using the
installed Windows System.Speech dictation language. Replies use an installed Windows voice
(prefer en-GB if present). No external speech API or speech credentials are needed for
this option. AI inference itself still uses the selected AI provider. Simulation mode never
records. Allow desktop apps to access the microphone in Windows Settings; select a valid
default microphone and install a compatible Windows speech recognition language. The
Windows option does not provide continuous wake detection. Choose a custom companion
address to use an external speech service with an installed wake model.

The Windows Network page opens Windows Settings instead of accepting simulated Wi-Fi
credentials. The avatar preview labels unsaved edits and explicitly says Save & use avatar.
The previous custom voice settings are retained until you choose Windows microphone.
Physical panel firmware and real microphone hardware are not verified by Windows CI.
