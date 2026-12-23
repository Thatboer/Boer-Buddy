# Bundled voice component credits and licenses

BOER Buddy redistributes the unmodified upstream Windows CPU executables and pinned offline model files listed below. No third-party provider is affiliated with or endorses BOER Buddy. The local config was adapted to reference package files only, with no custom voice-cloning inputs exposed. Synthetic voice replies are not recordings of the actors or speakers.

## Pocket TTS (Kyutai)

- Runtime: official Pocket TTS v4.0.1 Windows x64 release (binary archive label 3.3.0), https://github.com/kyutai-labs/pocket-tts/releases/tag/v4.0.1, MIT. Its original LICENSE is included in the extracted runtime directory.
- Model and tokenizer: Kyutai Pocket TTS English 2026-10, no-cloning-only edition, https://huggingface.co/kyutai/pocket-tts-without-voice-cloning/tree/a7056f505a4a8ca72d8b5fb1440071d6f1a35739, Creative Commons Attribution 4.0 International (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/. Files are included unchanged; local config changes paths only, and runtime may quantize in memory.
- Alba: character voice-acted by Alba MacKenna, casual preset, CC BY 4.0. Kyutai voice source: https://huggingface.co/kyutai/tts-voices/tree/main/alba-mackenna.
- Anna, Mary, Vera, Charles, Michael, George: Kyutai's predefined processed VCTK speaker embeddings, CC BY 4.0. Kyutai voice credits: https://huggingface.co/kyutai/tts-voices/blob/main/README.md. Corpus citation: Junichi Yamagishi, Christophe Veaux, Kirsten MacDonald (2019), CSTR VCTK Corpus: English Multi-speaker Corpus for CSTR Voice Cloning Toolkit (version 0.92), University of Edinburgh, Centre for Speech Technology Research, https://doi.org/10.7488/ds/2645. Source VCTK speaker IDs for the six respective presets: p228, p333, p229, p254, p360, p315. The processed embeddings are unchanged from the pinned Kyutai no-cloning model repository.
- CC BY 4.0 full license: https://creativecommons.org/licenses/by/4.0/legalcode. Distribution must retain appropriate attribution, license links, and notice of changes.
- Respect the model card's responsible-use guidance. Do not use synthetic audio for impersonation, unauthorized voice cloning, misleading recordings or unlawful abuse.

### Pocket TTS MIT license (upstream v4.0.1)

Permission is hereby granted, free of charge, to any
person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the
Software without restriction, including without
limitation the rights to use, copy, modify, merge,
publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software
is furnished to do so, subject to the following
conditions:

The above copyright notice and this permission notice
shall be included in all copies or substantial portions
of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF
ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED
TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT
SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY
CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR
IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.


## Whisper

- whisper.cpp v1.8.3 CPU x64 runtime, https://github.com/ggml-org/whisper.cpp/releases/tag/v1.8.3 (MIT).
- OpenAI Whisper Base English Speech Recognition weights (MIT), https://github.com/openai/whisper; ggml quantization by whisper.cpp, model ggml-base.en-q5_1.bin, https://huggingface.co/ggerganov/whisper.cpp/tree/5359861c739e955e79d9a303bcbc70fb988958b1. Upstream quantized file included unchanged.

### whisper.cpp MIT license (upstream v1.8.3)

MIT License

Copyright (c) 2023-2024 The ggml authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.


### OpenAI Whisper MIT license

MIT License

Copyright (c) 2022 OpenAI

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

