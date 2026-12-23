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


class AudioError(RuntimeError):
    """A safe, actionable error intended for the companion UI, never raw OS output."""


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
        self.status_lock = threading.Lock()
        self.record = None
        self.capture_id = 0
        self.sample_rate = RATE
        self.channels = 1
        self.mic = None
        self.input_error = ""
        self.probe_result = None
        self.probe_signature = None
        self.probe_at = 0
        self.probing = False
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

    def _input_options(self):
        """Use Windows' default WASAPI endpoint, then the OS default input.

        Host-API default endpoints are not the same as enumerating arbitrary
        microphones: no additional device is selected without a user choice.
        """
        candidates = []
        if sys.platform == "win32" and hasattr(self.sd, "query_hostapis"):
            try:
                for api in self.sd.query_hostapis():
                    device_id = api.get("default_input_device", -1)
                    if "wasapi" in api.get("name", "").lower() and device_id >= 0:
                        candidates.append(device_id)
                        break
            except Exception:
                pass
        candidates.append(None)
        options = []
        for device_id in candidates:
            try:
                device = self.sd.query_devices(device_id, kind="input") if device_id is not None else self.sd.query_devices(kind="input")
                native = int(device["default_samplerate"])
                channels = int(device.get("max_input_channels", 1))
                if channels < 1:
                    continue
                valid_native = 8000 <= native <= 192000
                formats = [(RATE, 1)]
                if valid_native and native != RATE:
                    formats.append((native, 1))
                if channels >= 2:
                    if valid_native:
                        formats.append((native, 2))
                    formats.append((RATE, 2))
                if 2 < channels <= 8 and valid_native:
                    formats.append((native, channels))
                for rate, count in formats:
                    option = device_id, rate, count
                    if option not in options:
                        options.append(option)
            except AttributeError:
                # Test/manual adapters may supply just stream methods.
                options.append((None, RATE, 1))
            except Exception:
                continue
        if not options:
            raise AudioError("No default microphone; check Windows Sound input")
        return options

    @staticmethod
    def _device_args(device_id):
        return {} if device_id is None else {"device": device_id}

    def _probe_speech(self, signature=None):
        # Installed speech language/voice checks can take seconds. Never block
        # the media polling thread or acquire the physical microphone to check.
        try:
            probe = self.server.probe()
            issue = "" if probe.get("recognizers") else "Install a Windows speech language"
        except AudioError as error:
            issue = str(error)
        except Exception:
            issue = "Windows speech unavailable; check speech language"
        with self.status_lock:
            self.probing=False
            if signature==self.probe_signature:
                self.probe_result=issue
                self.probe_at = time.monotonic() + 30
            else:
                self.probe_at=0

    def status(self):
        try:
            options = self._input_options()
            if self.mic is None and hasattr(self.sd, "check_input_settings"):
                for device_id, rate, channels in options:
                    try:
                        self.sd.check_input_settings(samplerate=rate, channels=channels, dtype="int16", **self._device_args(device_id))
                        break
                    except Exception:
                        pass
                else:
                    raise AudioError("Microphone format unsupported; check Windows Sound")
        except AudioError as error:
            return {"voice_ready": False, "voice_error": str(error)}
        # Successful capture is the only proof that desktop mic permissions
        # allow recording. Keep transient failure text visible for a short time,
        # but allow another try without requiring restart.
        error = self.input_error
        if hasattr(self.server, "probe"):
            signature=tuple(sorted(self.server.selection().items())) if hasattr(self.server,"selection") else None
            with self.status_lock:
                if signature!=self.probe_signature:
                    self.probe_signature=signature;self.probe_result=None;self.probe_at=0
                if not self.probing and time.monotonic() >= self.probe_at:
                    self.probing = True
                    threading.Thread(target=self._probe_speech, args=(signature,), daemon=True).start()
                if self.probe_result is None:
                    return {"voice_ready": True, "voice_error": error, "voice_checking": True}
                if self.probe_result:
                    return {"voice_ready": False, "voice_error": self.probe_result}
        return {"voice_ready": True, "voice_error": error}

    def _close_stream(self):
        # Always close even if a driver throws on stop (for example unplugging
        # a USB mic during recording).
        mic, self.mic = self.mic, None
        if mic is not None:
            try:
                mic.stop()
            except Exception:
                pass
            try:
                mic.close()
            except Exception:
                pass

    def start(self):
        with self.lock:
            if self.record is not None and self.mic is None:
                # A previous button-up request may have been lost. Its stream
                # expired; discard the abandoned audio instead of permanently
                # blocking the next explicitly requested capture.
                if self.timer:
                    self.timer.cancel()
                self.record = None
            if self.record is not None or self.playing:
                raise AudioError("Microphone is busy; try again shortly")
            formats = self._input_options()
            self.record = bytearray()
            self.capture_id += 1
            capture_id = self.capture_id

            def capture(data, frames, timing, status):
                if self.record is not None and self.capture_id == capture_id:
                    room = MAX_SECONDS * self.sample_rate * self.channels * 2 - len(self.record)
                    if room > 0:
                        self.record.extend(bytes(data)[:room])

            for device_id, rate, channels in formats:
                self.sample_rate, self.channels = rate, channels
                try:
                    self.mic = self.sd.RawInputStream(
                        samplerate=rate, channels=channels, dtype="int16", callback=capture, **self._device_args(device_id)
                    )
                    self.mic.start()
                    break
                except Exception:
                    self._close_stream()
                    self.record.clear()
            else:
                self.record = None
                self.input_error = "Check microphone privacy and default input; retry"
                raise AudioError(self.input_error)
            self.input_error = ""
            self.timer = threading.Timer(MAX_SECONDS, self.finish)
            self.timer.daemon = True
            self.timer.start()

    def finish(self):
        with self.lock:
            self._close_stream()
            # If the app exits or no release arrives, erase the buffered audio
            # after a short grace period. Capture itself already stopped.
            capture_id = self.capture_id
            if self.record is not None:
                def expire():
                    with self.lock:
                        if self.capture_id == capture_id and self.mic is None:
                            self.record = None
                cleanup = threading.Timer(30, expire)
                cleanup.daemon = True
                cleanup.start()

    def stop(self):
        with self.lock:
            if self.record is None:
                raise AudioError("No recording; hold and speak again")
            if self.timer:
                self.timer.cancel()
            self._close_stream()
            data = bytes(self.record)
            rate, channels = self.sample_rate, self.channels
            self.record = None
        if channels > 1 and data:
            samples = array("h")
            samples.frombytes(data[:len(data)-len(data)%(channels*2)])
            data = array("h", (sum(samples[i:i+channels])//channels
                             for i in range(0,len(samples),channels))).tobytes()
        if rate != RATE and data:
            # Python 3.12 can use audioop; newer runtimes get an in-memory fallback.
            try:
                from audioop import ratecv
                data = ratecv(data, 2, 1, rate, RATE, None)[0]
            except ImportError:
                samples = array("h")
                samples.frombytes(data)
                data = array("h", (samples[min(len(samples)-1, i*rate//RATE)]
                                  for i in range(len(samples)*RATE//rate))).tobytes()
        try:
            return self.server.transcribe(data[:MAX_SECONDS*RATE*2]) if len(data) > 3200 else ""
        except AudioError:
            raise
        except Exception as error:
            if hasattr(self.server, "probe"):
                raise AudioError("Windows speech recognition failed; check installed speech language") from error
            raise AudioError("Speech recognition failed; check selected speech service") from error

    def speak(self, text, engine=None, strict=False):
        with self.lock:
            if self.playing or self.record is not None:
                raise AudioError("Audio is busy; try again shortly")
            self.playing = True
        try:
            speaker=engine or self.server
            data = speaker.synthesize(text)
            if strict and getattr(speaker,"last_error",""):
                raise AudioError("Preview failed; check the selected voice files")
            # Native Windows playback avoids PortAudio sample-rate restrictions
            # and follows the actual default Windows playback endpoint.
            if hasattr(speaker, "play_audio"):
                speaker.play_audio(data)
            else:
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
        except AudioError:
            raise
        except Exception as error:
            raise AudioError("Speech playback failed; check speakers and speech voice") from error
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

