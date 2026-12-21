"""PC audio adapters. Audio stays in memory and goes only to the configured speech service."""

from __future__ import annotations

from array import array
import io
import json
import os
import re
import secrets
import sys
import threading
import time
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.parse import urlsplit
import wave

RATE = 16000
MAX_SECONDS = 15


def normalize_wake_phrase(phrase):
    if not isinstance(phrase, str) or len(phrase) > 32 or not re.fullmatch(r"[A-Za-z]+(?: [A-Za-z]+)*", phrase):
        raise ValueError("Wake phrase must contain 1-32 letters and single spaces")
    return phrase.lower()


def wake_aliases(phrase):
    return ["boer", "bore"] if phrase == "boer" else [phrase]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class SpeechServer:
    def __init__(self, base, voice, stt, tts):
        url = urlsplit(base)
        if (
            url.scheme not in ("http", "https")
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("Use a local API base without embedded credentials")
        self.key = os.getenv("BOER_SPEECH_KEY", "")
        if (
            self.key
            and url.scheme != "https"
            and url.hostname not in ("127.0.0.1", "localhost", "::1")
        ):
            raise ValueError("Speech keys require HTTPS or loopback")
        self.base, self.voice, self.stt, self.tts = base.rstrip("/"), voice, stt, tts

    def post(self, route, body, content_type):
        headers = {"Content-Type": content_type}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        req = Request(self.base + route, data=body, headers=headers)
        with build_opener(NoRedirect).open(req, timeout=25) as response:
            data = response.read(12 * 1024 * 1024 + 1)
            if len(data) > 12 * 1024 * 1024:
                raise ValueError("Audio response too long")
            return data

    def transcribe(self, samples):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as out:
            out.setparams((1, 2, RATE, 0, "NONE", ""))
            out.writeframes(samples)
        tag = secrets.token_hex(16)
        body = (
            (
                f'--{tag}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{self.stt}\r\n'
                f'--{tag}\r\nContent-Disposition: form-data; name="file"; filename="boer.wav"\r\n'
                "Content-Type: audio/wav\r\n\r\n"
            ).encode()
            + buf.getvalue()
            + f"\r\n--{tag}--\r\n".encode()
        )
        return json.loads(
            self.post(
                "/audio/transcriptions", body, "multipart/form-data; boundary=" + tag
            )
        )["text"].strip()[:768]

    def synthesize(self, text):
        body = {
            "model": self.tts,
            "voice": self.voice,
            "input": text[:1200],
            "response_format": "wav",
        }
        return self.post("/audio/speech", json.dumps(body).encode(), "application/json")


class Audio:
    """Adapters only need start, stop, speak and wake. The panel never acquires audio pins."""

    def __init__(self, speech, wake_model=None):
        import sounddevice as sd

        self.sd, self.server = sd, speech
        self.lock = threading.RLock()
        self.record = None
        self.sample_rate = RATE
        self.mic = None
        self.playing = False
        self.pending = ("", 0)
        self.lease = 0
        self.timer = None
        self.wake_enabled = bool(wake_model)
        self.wake_phrase = "boer"
        self.detector_phrase = "boer"
        if wake_model:
            from vosk import Model, KaldiRecognizer

            self.detector = KaldiRecognizer(
                Model(wake_model), RATE, '["boer", "bore", "[unk]"]'
            )
            threading.Thread(target=self.detect, daemon=True).start()

    def start(self):
        with self.lock:
            if self.record is not None or self.playing:
                raise RuntimeError("Audio busy")
            self.record = bytearray()

            def capture(data, frames, timing, status):
                if self.record is not None:
                    room = MAX_SECONDS * self.sample_rate * 2 - len(self.record)
                    if room > 0:
                        self.record.extend(bytes(data)[:room])

            try:
                # Some Windows USB devices reject 16 kHz. Try their native default rate.
                rates = [RATE]
                try:
                    native = int(self.sd.query_devices(kind="input")["default_samplerate"])
                    if 8000 <= native <= 192000 and native != RATE:
                        rates.append(native)
                except Exception:
                    pass
                for rate in rates:
                    self.sample_rate = rate
                    try:
                        self.mic = self.sd.RawInputStream(
                            samplerate=rate, channels=1, dtype="int16", callback=capture
                        )
                        self.mic.start()
                        break
                    except Exception:
                        if self.mic:
                            self.mic.close()
                        self.mic = None
                        self.record.clear()
                        if rate == rates[-1]:
                            raise
            except Exception:
                self.record = None
                self.mic = None
                raise
            self.timer = threading.Timer(MAX_SECONDS, self.finish)
            self.timer.daemon = True
            self.timer.start()

    def finish(self):
        with self.lock:
            if self.mic is not None:
                self.mic.stop()
                self.mic.close()
                self.mic = None

    def stop(self):
        with self.lock:
            if self.record is None:
                raise RuntimeError("No recording")
            self.timer.cancel()
            self.finish()
            data = bytes(self.record)
            rate = self.sample_rate
            self.record = None
        if rate != RATE and data:
            # The packaged Windows helper uses Python 3.12; the pure-Python fallback
            # keeps source deployments on newer versions usable.
            try:
                from audioop import ratecv
                data = ratecv(data, 2, 1, rate, RATE, None)[0]
            except ImportError:
                samples = array("h")
                samples.frombytes(data)
                data = array("h", (samples[min(len(samples)-1, i*rate//RATE)]
                                  for i in range(len(samples)*RATE//rate))).tobytes()
        return self.server.transcribe(data[:MAX_SECONDS*RATE*2]) if len(data) > 3200 else ""

    def speak(self, text):
        with self.lock:
            if self.playing or self.record is not None:
                raise RuntimeError("Audio busy")
            self.playing = True
        try:
            data = self.server.synthesize(text)
            with wave.open(io.BytesIO(data), "rb") as src:
                if src.getsampwidth() != 2 or src.getnchannels() not in (1, 2):
                    raise ValueError("Expected 16-bit PCM WAV")
                with self.sd.RawOutputStream(
                    samplerate=src.getframerate(),
                    channels=src.getnchannels(),
                    dtype="int16",
                ) as out:
                    while chunk := src.readframes(2048):
                        out.write(chunk)
        finally:
            self.playing = False

    def wake(self, phrase=None):
        if not self.wake_enabled:
            raise ValueError("Start companion with --wake-model")
        with self.lock:
            if phrase is not None:
                normalized = normalize_wake_phrase(phrase)
                if normalized != self.wake_phrase:
                    self.wake_phrase = normalized
                    self.pending = ("", 0)
            self.lease = time.monotonic() + 5
            text, expiry = self.pending
            self.pending = ("", 0)
            return text if time.monotonic() < expiry else ""

    def detect(self):
        # A wake listener is active only while the panel renews its lease.
        while True:
            time.sleep(0.15)
            if (
                time.monotonic() >= self.lease
                or self.playing
                or self.record is not None
            ):
                continue
            try:
                with self.lock:
                    phrase = self.wake_phrase
                if self.detector_phrase != phrase:
                    self.detector.SetGrammar(json.dumps(wake_aliases(phrase) + ["[unk]"]))
                    self.detector_phrase = phrase
                self.detector.Reset()
                audio = bytearray()
                with self.sd.RawInputStream(
                    samplerate=RATE, channels=1, dtype="int16"
                ) as mic:
                    while (
                        time.monotonic() < self.lease
                        and self.record is None
                        and not self.playing
                        and self.wake_phrase == phrase
                    ):
                        data = bytes(mic.read(1600)[0])
                        if self.detector.AcceptWaveform(data):
                            word = json.loads(self.detector.Result()).get("text", "")
                            if word in wake_aliases(phrase):
                                # Allow a pause after BOER, then capture up to six seconds.
                                silence = 0
                                for _ in range(60):
                                    if (
                                        time.monotonic() >= self.lease
                                        or self.record is not None
                                        or self.playing
                                        or self.wake_phrase != phrase
                                    ):
                                        audio.clear()
                                        break
                                    block = bytes(mic.read(1600)[0])
                                    audio.extend(block)
                                    silence = (
                                        silence + 1
                                        if max(map(abs, array("h", block))) < 800
                                        else 0
                                    )
                                    if len(audio) > RATE * 4 and silence >= 10:
                                        break
                                break
                if audio:
                    text = self.server.transcribe(bytes(audio))
                    with self.lock:
                        if self.wake_phrase == phrase and time.monotonic() < self.lease:
                            self.pending = (text, time.monotonic() + 8)
            except Exception:
                print(
                    "Wake audio unavailable. Check microphone and local speech API.",
                    file=sys.stderr,
                )
                time.sleep(3)

