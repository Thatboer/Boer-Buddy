"""On-device Windows speech using installed System.Speech recognizers and voices.

No microphone access here; Audio is responsible for explicit push-to-talk capture.
No cloud calls, model downloads, audio files, or credentials.
"""
from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path
import subprocess
import wave

from audio import RATE, MAX_SECONDS

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Speech
$req = [Console]::In.ReadToEnd() | ConvertFrom-Json
if ($req.action -eq 'synthesize') {
    $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $out = New-Object System.IO.MemoryStream
    try {
        $british = $speaker.GetInstalledVoices() | Where-Object {
            $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'en-GB'
        } | Select-Object -First 1
        if ($british) { $speaker.SelectVoice($british.VoiceInfo.Name) }
        $speaker.SetOutputToWaveStream($out)
        $speaker.Speak([string]$req.text)
        $speaker.SetOutputToNull()
        @{wav=[Convert]::ToBase64String($out.ToArray())} | ConvertTo-Json -Compress
    } finally { $speaker.Dispose(); $out.Dispose() }
} elseif ($req.action -eq 'transcribe') {
    $recognizers = @([System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers())
    if ($recognizers.Count -eq 0) { throw 'No installed Windows speech recognition language' }
    $culture = [System.Globalization.CultureInfo]::CurrentUICulture.Name
    $recognizer = $recognizers | Where-Object {$_.Culture.Name -eq $culture} | Select-Object -First 1
    if (!$recognizer) { $recognizer = $recognizers | Where-Object {$_.Culture.Name -like 'en-*'} | Select-Object -First 1 }
    if (!$recognizer) { $recognizer = $recognizers[0] }
    $engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new($recognizer)
    $audio = New-Object System.IO.MemoryStream
    try {
        $bytes = [Convert]::FromBase64String([string]$req.wav)
        $audio.Write($bytes, 0, $bytes.Length)
        $audio.Position = 0
        $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
        $engine.SetInputToWaveStream($audio)
        $engine.InitialSilenceTimeout = [TimeSpan]::FromSeconds(3)
        $engine.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(1000)
        $engine.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromMilliseconds(1200)
        # A single Recognize call stops at the first sentence or pause. Keep
        # subsequent phrases in the user's bounded memory recording.
        $parts = New-Object System.Collections.Generic.List[string]
        for ($i=0; $i -lt 8; $i++) {
            $result = $engine.Recognize()
            if (!$result) { break }
            if ($result.Text -and $result.Confidence -ge 0.20) { $parts.Add([string]$result.Text) }
            if ($audio.Position -ge $audio.Length) { break }
        }
        @{text=[string]::Join(" ",$parts)} | ConvertTo-Json -Compress
    } finally { $engine.Dispose(); $audio.Dispose() }
} elseif ($req.action -eq 'probe') {
    $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
    try {
        @{recognizers=@([System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() | ForEach-Object {$_.Culture.Name}); voices=@($speaker.GetInstalledVoices() | Where-Object {$_.Enabled} | ForEach-Object {$_.VoiceInfo.Name})} | ConvertTo-Json -Compress
    } finally { $speaker.Dispose() }
} else { throw 'Unknown speech action' }
"""


class WindowsSpeech:
    def run(self, action, **payload):
        exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        encoded = base64.b64encode(SCRIPT.encode("utf-16-le")).decode("ascii")
        result = subprocess.run(
            [str(exe), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            input=json.dumps(dict(action=action, **payload), ensure_ascii=True).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=8 if action == "probe" else 28, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        doc = json.loads(result.stdout.decode("utf-8-sig"))
        if not isinstance(doc, dict):
            raise ValueError("Invalid Windows speech result")
        return doc

    def probe(self):
        return self.run("probe")

    def transcribe(self, samples):
        if not 0 < len(samples) <= RATE * MAX_SECONDS * 2 or len(samples) % 2:
            raise ValueError("Invalid recording length")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as out:
            out.setparams((1, 2, RATE, 0, "NONE", ""))
            out.writeframes(samples)
        result = self.run("transcribe", wav=base64.b64encode(buf.getvalue()).decode("ascii"))
        return str(result.get("text") or "").strip()[:768]

    def synthesize(self, text):
        result = self.run("synthesize", text=text[:400])
        data = base64.b64decode(result["wav"], validate=True)
        if not 44 <= len(data) <= 12 * 1024 * 1024:
            raise ValueError("Invalid synthesized WAV")
        return data

    def play_audio(self, data):
        # Windows MM audio can consume the synthesized WAV straight from memory,
        # independent of PortAudio output format support.
        with wave.open(io.BytesIO(data), "rb") as src:
            if src.getsampwidth() != 2 or src.getnchannels() not in (1, 2) or not src.getnframes():
                raise ValueError("Expected 16-bit PCM WAV")
        import winsound
        winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
