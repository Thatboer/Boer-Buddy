# PC companion

The optional Python service provides machine readings, media controls, a fixed BoerGPT relay and PC-based voice. Direct chat works without it. All optional services are local. No paid account is required.

## Run on Windows

Open PowerShell in the extracted BOER-AI folder. Use Python 3.11 or 3.12.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r companion\requirements.txt
.\.venv\Scripts\python.exe companion\boer_pc.py
```

The default address is `http://127.0.0.1:8765`. Check it with `Invoke-RestMethod http://127.0.0.1:8765/status`. In the simulator enter the same address without `/status` in **Settings → Voice & PC link → Address**. Set **BoerGPT → Connection mode** to Live. Open System or Music. Use Ctrl+C in the terminal to stop the service.

On the physical panel, substitute real static or reserved private IPs in this example. The PC has address 192.168.1.20. The panel has address 192.168.1.42.

```powershell
.\.venv\Scripts\python.exe companion\boer_pc.py --bind 192.168.1.20 --allow 192.168.1.42
```

Set the panel's companion address to `http://192.168.1.20:8765`. The server accepts the named source IP and loopback, rejects browser Origin headers and requires JSON for POST. Binding to a specific LAN address means you must reach the service at that address. Limit any host firewall rule to the panel IP on a trusted private network. There is no TLS or cryptographic client authentication on this leg. A source-IP check alone cannot protect a shared or hostile LAN. Avoid public Wi-Fi, port forwarding and public exposure. Use loopback whenever possible.

## Optional BoerGPT relay

Use this when inference is listening on the PC's loopback interface or when the upstream requires a server-side key. The switch enables only model discovery and streaming text chat with the single configured API base. The panel cannot select another upstream through the relay. Upstream redirects are disabled.

```powershell
.\.venv\Scripts\python.exe companion\boer_pc.py --bind 192.168.1.20 --allow 192.168.1.42 --boer-api http://127.0.0.1:1234/v1
```

Set **BoerGPT → API base** on the panel to `http://192.168.1.20:8765/v1`. The companion address has no `/v1` suffix. With an authenticated upstream, supply the service process variable `BOER_BRIDGE_KEY` through your secret manager. The upstream must then use HTTPS or loopback. Avoid entering keys into chat, URLs or source files. The relay forwards message content, role and optional model ID. It does not forward arbitrary headers, tools, or upstream error pages. The panel-to-PC connection still carries cleartext prompts and answers.

## Monitoring and music

- The existing status summary includes a session-local active/idle/unknown presence hint on Windows. It uses the operating system's last-input timing and sends only the coarse classification; no actual input, timestamps, window titles or screenshots are recorded or provided. The display expires a stale hint and retains existing explicit screen-awareness permissions.

- The System tab requests PC CPU utilization, memory use and the usage of the drive holding the user's home directory. Connected polling is approximately every 2.5 seconds while a relevant screen is open.
- On Windows, the default controls emit system media keys. The active player decides how to handle them. Play/pause state is estimated. The Music slider and deck volume actions are Spotify-only; configure the native Spotify integration as described in [INTEGRATIONS.md](INTEGRATIONS.md). Other legacy PC service endpoints are separate.
- For track metadata and player-reported state on Windows or Linux, enable VLC's web interface with a password and limit access to loopback. Set `BOER_VLC_PASSWORD` for the companion process and start it with `--vlc-port 8080`, using the actual port. VLC handles its own playback and volume. No music is bundled.
- On Linux without VLC integration, the service supports an installed `playerctl` and a compatible running MPRIS player.

## Push to talk and speech

Use a PC microphone and headphones or speakers. A USB headset is sufficient. The panel and the Windows simulator send control messages. Audio capture and playback take place on the companion PC. The panel needs no microphone, amplifier or speaker for this route.

The packaged Windows helper uses the default Windows microphone and built-in speech. A custom speech service is optional and needs a local OpenAI-compatible speech base providing multipart `POST /audio/transcriptions` and JSON `POST /audio/speech`. The speech API can be a separate local service. No deployment is installed or modified by this project.

```powershell
.\.venv\Scripts\python.exe -m pip install -r companion\voice-requirements.txt
.\.venv\Scripts\python.exe companion\boer_pc.py --speech http://127.0.0.1:9000/v1 --stt whisper-1 --tts kokoro --voice bf_emma
```

Use your speech server's model IDs. The default `bf_emma` selects a British English Kokoro voice on compatible servers. The server must have that voice and support 16-bit PCM WAV output, mono or stereo. Voice models and weights are not included. For an authenticated speech endpoint set `BOER_SPEECH_KEY` in the service environment. An authenticated connection requires HTTPS or loopback. Linux may need the system PortAudio library. The Python audio package uses the default input and output devices.

1. Configure the PC address first. Changing it resets the voice and wake switches.
2. Select Live mode, then **Settings → Voice & PC link → Push to talk → On**. Grant the PC process microphone access through the operating system if needed.
3. Hold the microphone control, wait briefly for capture to start, speak and release. The service captures up to 15 seconds of mono 16 kHz PCM in memory. Release after talking to submit the recording.
4. The service returns a transcript. BOER sends it to the selected chat model, displays the reply and requests playback of up to 1,200 characters through the speech service. Typed messages stay silent.

### Optional BOER wake word

Install `vosk` in the companion environment and obtain an English model from the [Vosk model list](https://alphacephei.com/vosk/models). Pass the extracted directory to `--wake-model` together with `--speech`. Add the private bind and allow options when using the physical panel. Options for the relay, player and audio can be combined in one invocation.

```powershell
.\.venv\Scripts\python.exe -m pip install vosk
.\.venv\Scripts\python.exe companion\boer_pc.py --speech http://127.0.0.1:9000/v1 --wake-model C:\Models\vosk-model-small-en-us-0.15
```

Enable **BOER wake events** on the device. The listener runs locally on the PC while the device renews a five-second listening lease. Say **BOER**, pause, then speak a short request. The detector accepts “boer” or the phonetic alternative “bore” and captures up to six seconds for transcription. The next device poll consumes the result. A local microphone and room-specific testing are required. This is a grammar-based detector and can mishear nearby speech.

**Privacy.** Wake detection can continue while the display is asleep. Turning off wake events stops renewal. Stop the companion to close the listener immediately. The service keeps audio in RAM and suppresses HTTP request logs. Check your chat and speech servers' retention policies separately. Use push to talk if others in the room have not agreed to a wake listener.

## Interfaces for future hardware

| Method and route | Response or effect |
| --- | --- |
| GET /status | CPU, memory, disk, track, artist, playing, coarse presence and clock |
| GET /avatar/skin | Returns only the bounded saved Minecraft avatar atlas and name/arm style |
| POST /media/{command} | Accepts toggle, previous, next, quieter and louder |
| POST /voice/start | Opens PC capture if explicitly enabled |
| POST /voice/stop | Transcribes and returns a text field |
| POST /voice/speak | Accepts a text field and waits for playback |
| GET /voice/preferences | Returns readiness and current selection for seven bundled voices, only with the local helper |
| POST /voice/preferences | Selects a ready bundled voice or plays one fixed explicitly requested sample; preserves recognizer |
| GET /voice/wake | Renews the listening lease and consumes a pending transcript |
| GET /v1/models | Relays model discovery if enabled |
| POST /v1/chat/completions | Relays a streamed conversation if enabled |

The `Audio` adapter in [audio.py](../companion/audio.py) separates capture, playback and wake detection from the `SpeechServer` HTTP client. The device controller consumes the same events regardless of the audio provider. A future on-board adapter must implement the audio path and validate its own I²S wiring.

## Optional local voice packs

Use the PC Manager Voice tab to select included Whisper and Pocket replies without an account, or install optional Kokoro/Piper voices. See [Local voice setup](LOCAL-VOICE.md). The helper keeps the chosen microphone source; explicit external voice services can still be configured separately.
