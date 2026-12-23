# Better speech and natural voices (Windows)

BOER Buddy has optional offline speech engines. They run only when processing speech, with no permanent heavy AI process, account, GPU requirement or cloud audio upload. The default Windows speech adapter still works without any installation. Demo mode never captures. Physical CrowPanel uses the paired Windows PC for speech.

## Setup

1. Extract the entire current Windows ZIP; exit older Buddy and PC Manager tray apps before opening the new one. Do not terminate unrelated processes.
2. Open **BOER-Integrations.exe → Voice** (or Buddy **Settings → Voice & PC link → PC Manager / Voice**).
3. Choose **Whisper Base English (local)** and a **Kokoro** natural voice such as **Heart** (US female), **Echo** (US male), or **George** (UK male). Other options include Bella, Nova, Michael, Onyx, Emma, and the previous Piper voices John and LJ Speech. Choose **Install & use** and confirm the displayed download size.
4. It downloads pinned code/model files once and checks exact byte sizes and SHA-256. Allow setup to finish. Select **Preview selected voice** to hear an installed choice without changing the saved voice. Change the choices and **Use selected installed packs** without another download if already installed.
5. In Buddy, make sure the Windows default microphone is selected and use Hold to talk. Wait for Listening. Release after speaking. You can also select ordinary Windows speech or its voice separately.

Whisper uses the English quantized Base model, CPU only, up to four threads. It receives a single bounded recording of at most 15 seconds via an in-memory WAV pipe and exits when the transcript completes. Very short input and near-silence are discarded before inference; no transcription engine can guarantee perfect recognition in noise. Kokoro (recommended) and Piper receive brief response text and produces a temporary local WAV output that is removed after use. No microphone recording is written to disk. Text is forwarded to the selected AI backend only under the normal explicit Chat/voice behavior; the local speech engines themselves do not contact an AI provider. Models are stored in the current user's AppData/BOER-AI/voice-packs.

Initial sizes: Whisper engine + model approximately **64 MB** download. Kokoro engine + shared int8 model approximately **156 MB**; all eight curated voices are included in this single download, so switching voices needs no extra disk or internet. Installing Whisper and Kokoro together starts around **220 MB**. The extracted Kokoro engine and model occupy about **253 MB** combined. Piper remains an optional previous choice (approximately **86 MB** for engine + one voice, another **64 MB** per extra voice). The extracted engines require some extra disk. No pack is included in the initial ZIP or downloaded automatically. One or both engines can remain Windows-only. Actual speed depends on hardware; no always-on Whisper, Kokoro or Piper process or model cache occupies RAM.

If Whisper is not installed or fails, Buddy reports a local-voice diagnostic; select Windows recognition in PC Manager if you want to use it instead. Kokoro or Piper playback failures fall back to the built-in Windows speech synthesizer with a diagnostic. Microphone permissions, default audio input, and actual quality depend on the user's PC. An explicitly configured external speech service is not changed by local voice settings.

## Source and license information

The installer obtains separate upstream unmodified runtimes and models at explicit user request. The BOER Buddy ZIP does not redistribute those third-party binaries or models. Runtimes and model files have pinned integrity hashes in the installer. Voice cards are saved beside each downloaded voice.

- **Whisper.cpp 1.8.3** (MIT): https://github.com/ggml-org/whisper.cpp/releases/tag/v1.8.3
- **OpenAI Whisper Base English weights**, converted to GGML quantized format: https://huggingface.co/ggerganov/whisper.cpp and https://github.com/openai/whisper (MIT)
- **Kokoro-82M v1.0** (Apache 2.0): https://huggingface.co/hexgrad/Kokoro-82M — open-weight model, ONNX int8 pack from https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models. Speaker mapping and examples: https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html.
- **sherpa-onnx 1.12.39 Windows CPU runtime** (Apache 2.0, third-party terms including eSpeak NG and ONNX Runtime): https://github.com/k2-fsa/sherpa-onnx/releases/tag/v1.12.39. Text is provided as a local subprocess argument, not a shell command; Windows process inspection may see it while synthesis runs. No response text or audio is uploaded by the engine.
- **Piper archived Windows runtime** 2023.11.14-2: https://github.com/rhasspy/piper/releases/tag/2023.11.14-2 (project MIT; included third-party dependency terms remain applicable, including eSpeak NG GPL and ONNX Runtime). The runtime executes as an independent subprocess, rather than linked into Buddy.
- **John (US English)**: https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/john/medium (model card describes public-domain LibriVox recordings and training by Bryce Beattie).
- **LJ Speech (US English)**: https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/ljspeech/medium (model card describes public-domain LJ Speech dataset and training by Bryce Beattie).
- Current voice-project model licensing guidance: https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md and https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md. Each model's card is the source of its own license/provenance; do not assume all Piper voices have equivalent terms.

Automated tests validate downloads, archive safety, local selection, subprocess arguments, silence gating, and actual packaged offline synthesis with each listed voice + Whisper recognition of a synthetic test phrase. A physical microphone and recognition quality with real speakers still need hands-on testing.
