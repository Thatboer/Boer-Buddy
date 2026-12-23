# Better speech and natural voices (Windows)

## Choose your voice right on Buddy

Open **Settings → Voice & PC link → Voices** on the Windows simulator or a paired CrowPanel. All seven included voices are shown; select one and tap **Preview** to play a short sample through your PC, or **Use selected voice** to save it. Preview does not change your current voice, and changing the voice preserves your selected speech recognizer. If the PC helper is starting, the page checks again; refresh if needed. A full current Windows ZIP with the included models must be extracted, and the PC helper must be connected by USB or paired private Wi-Fi. External speech services and optional legacy voice packs are still managed in PC Manager. No extra voice download, microphone use, or account is required to preview an included voice.


BOER Buddy includes Whisper recognition and all seven Pocket reply voices in the complete Windows ZIP. No separate model setup or download is required for these voices. They run only when processing speech, with no permanent heavy AI process, account, GPU requirement or cloud audio upload. The Windows speech adapter remains available as a fallback. Demo mode never captures. Physical CrowPanel uses the paired Windows PC for speech.

## Use the included voices

1. Extract the entire current Windows ZIP; exit older Buddy and PC Manager tray apps before opening the new one. Do not terminate unrelated processes.
2. Open Buddy; on a fresh profile Whisper Base English and Alba (Pocket) are selected automatically. Existing saved recognition and reply preferences remain unchanged.
3. Open **BOER-Integrations.exe → Voice** (or Buddy **Settings → Voice & PC link → PC Manager / Voice**) to select another included voice: Anna, Mary, Vera, Charles, Michael or George.
4. Use **Preview selected voice** to hear any included choice without changing your saved choice, then **Use selected installed packs** to select it. No download is required.
5. In Buddy, make sure the Windows default microphone is selected and use Hold to talk in Live mode. Wait for Listening, speak, then release.
6. Keep the included voice-packs folder beside the executables. If files are missing, re-extract the complete ZIP. PC Manager's explicit Install & use can repair missing packs in AppData if necessary; it never downloads in the background. Optional Kokoro/Piper voices may still require explicit installation.

Whisper uses the English quantized Base model, CPU only, up to four threads. It receives a single bounded recording of at most 15 seconds via an in-memory WAV pipe and exits when the transcript completes. Very short input and near-silence are discarded before inference; no transcription engine can guarantee perfect recognition in noise. Pocket, Kokoro and Piper receive brief response text and produces a temporary local WAV output that is removed after use. No microphone recording is written to disk. Text is forwarded to the selected AI backend only under the normal explicit Chat/voice behavior; the local speech engines themselves do not contact an AI provider. Included models run directly from the extracted ZIP’s voice-packs folder, without duplication in AppData. User preferences and optional packs live under AppData/BOER-AI/voice-packs.

Pocket uses official Kyutai English 2026-10 no-cloning-only weights and the standalone native CPU runtime. All seven approved Pocket presets and their shared model are included, along with Whisper. There is no per-voice download. Existing saved choices are not overwritten. No account, subscription, custom reference recordings, or voice cloning functionality is provided. Memory is released when the subprocess exits. Preview and select a built-in voice explicitly.

Optional downloads: Kokoro engine + shared int8 model approximately **156 MB**; all eight curated voices are included in this single download, so switching voices needs no extra disk or internet. Whisper is already included. The extracted Kokoro engine and model occupy about **253 MB** combined. Piper remains an optional previous choice (approximately **86 MB** for engine + one voice, another **64 MB** per extra voice). The extracted engines require some extra disk. No optional pack downloads automatically. One or both engines can remain Windows-only. Actual speed depends on hardware; no always-on Whisper, Pocket, Kokoro or Piper process or model cache occupies RAM.

If Whisper is not installed or fails, Buddy reports a local-voice diagnostic; select Windows recognition in PC Manager if you want to use it instead. Pocket, Kokoro or Piper playback failures fall back to the built-in Windows speech synthesizer with a diagnostic. Microphone permissions, default audio input, and actual quality depend on the user's PC. An explicitly configured external speech service is not changed by local voice settings.

## Source and license information

The complete Windows ZIP includes independently licensed Pocket and Whisper runtimes/models. See [bundled component licenses and credits](VOICE-LICENSES.md). Other engines are only downloaded on explicit request. Runtimes and model files have pinned integrity hashes in the installer. Optional Piper voice cards are saved beside each downloaded voice.

- **Whisper.cpp 1.8.3** (MIT): https://github.com/ggml-org/whisper.cpp/releases/tag/v1.8.3
- **OpenAI Whisper Base English weights**, converted to GGML quantized format: https://huggingface.co/ggerganov/whisper.cpp and https://github.com/openai/whisper (MIT)
- **Kyutai Pocket TTS**: official v4.0.1 runtime (MIT), https://github.com/kyutai-labs/pocket-tts/releases/tag/v4.0.1. English 2026-10 no-cloning-only model CC BY 4.0, https://huggingface.co/kyutai/pocket-tts-without-voice-cloning (pinned release revision). Alba: character voice-acted by Alba MacKenna (CC BY 4.0); Anna, Mary, Vera, Charles, Michael and George are vendor-defined presets from the VCTK speech corpus (CC BY 4.0). Source voice provenance: https://huggingface.co/kyutai/tts-voices. Synthetic outputs are not genuine recordings of these speakers. No voice cloning or other reference recording input exposed. Configuration derived from official English YAML with local paths; reply text is passed as a local process argument.
- **Kokoro-82M v1.0** (Apache 2.0): https://huggingface.co/hexgrad/Kokoro-82M — open-weight model, ONNX int8 pack from https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models. Speaker mapping and examples: https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html.
- **sherpa-onnx 1.12.39 Windows CPU runtime** (Apache 2.0, third-party terms including eSpeak NG and ONNX Runtime): https://github.com/k2-fsa/sherpa-onnx/releases/tag/v1.12.39. Text is provided as a local subprocess argument, not a shell command; Windows process inspection may see it while synthesis runs. No response text or audio is uploaded by the engine.
- **Piper archived Windows runtime** 2023.11.14-2: https://github.com/rhasspy/piper/releases/tag/2023.11.14-2 (project MIT; included third-party dependency terms remain applicable, including eSpeak NG GPL and ONNX Runtime). The runtime executes as an independent subprocess, rather than linked into Buddy.
- **John (US English)**: https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/john/medium (model card describes public-domain LibriVox recordings and training by Bryce Beattie).
- **LJ Speech (US English)**: https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/ljspeech/medium (model card describes public-domain LJ Speech dataset and training by Bryce Beattie).
- Current voice-project model licensing guidance: https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md and https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md. Each model's card is the source of its own license/provenance; do not assume all Piper voices have equivalent terms.

Automated tests validate downloads, archive safety, local selection, subprocess arguments, silence gating, and actual packaged offline synthesis with each listed voice + Whisper recognition of a synthetic test phrase. A physical microphone and recognition quality with real speakers still need hands-on testing.

Only explicit voice requests receive a brief conversational response instruction across all supported AI providers and local models. The full response stays visible in chat; spoken rendering removes common Markdown, raw URLs, fenced code and excessive length. Typed chat keeps the previous response style.
