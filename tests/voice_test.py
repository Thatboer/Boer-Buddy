"""Offline microphone format, capability and companion error regressions."""
import io
import json
import threading
import sys
import time
import types
import unittest
import wave
from array import array
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"companion"))
from audio import Audio, AudioError
from boer_pc import Media, Service, serve
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from windows_speech import WindowsSpeech


class FakeMic:
    def __init__(self):
        self.attempted = []
        self.closed = 0
        self.allowed = (48000,2)
        self.available = True

    def query_devices(self, *, kind):
        if not self.available:
            raise RuntimeError("private device name")
        return {"default_samplerate":48000, "max_input_channels":2}

    def check_input_settings(self, *, samplerate, channels, dtype):
        if (samplerate,channels) != self.allowed:
            raise RuntimeError("unsupported format")

    def RawInputStream(self, *, samplerate, channels, dtype, callback):
        self.attempted.append((samplerate,channels))
        if (samplerate,channels) != self.allowed:
            raise RuntimeError("unsupported format")
        fake = self

        class Stream:
            def start(self):
                # One second of stereo. Averaging channels produces 1000 PCM.
                callback(array("h",[900,1100] * samplerate).tobytes(),samplerate,None,None)
            def stop(self):
                raise RuntimeError("USB endpoint removed")
            def close(self):
                fake.closed += 1
        return Stream()


class Speech:
    def __init__(self):
        self.samples = None
    def transcribe(self, data):
        self.samples = data
        return "hello"
    def synthesize(self, text):
        return b"synthetic test"


class VoiceTests(unittest.TestCase):
    def make(self, speech=None):
        mic=FakeMic()
        speech=speech or Speech()
        with patch.dict(sys.modules,sounddevice=mic):
            adapter=Audio(speech)
        return adapter,mic,speech

    def test_native_stereo_fallback_downmix_resample_and_cleanup(self):
        audio,mic,speech=self.make()
        self.assertTrue(audio.status()["voice_ready"])
        audio.start()
        self.assertEqual(mic.attempted,[(16000,1),(48000,1),(48000,2)])
        self.assertEqual(audio.stop(),"hello")
        self.assertEqual(len(speech.samples),32000)
        pcm=array("h",speech.samples)
        self.assertEqual(set(pcm),{1000})
        self.assertEqual(mic.closed,1)
        self.assertIsNone(audio.record)
        self.assertIsNone(audio.mic)

    def test_windows_default_wasapi_works_when_generic_default_missing(self):
        audio,mic,speech=self.make()
        mic.query_hostapis=lambda: [{"name":"Windows WASAPI","default_input_device":42}]
        def query(device=None, *, kind):
            if device!=42:
                raise RuntimeError("generic default unavailable")
            return {"default_samplerate":48000, "max_input_channels":2}
        mic.query_devices=query
        check,stream=mic.check_input_settings,mic.RawInputStream
        mic.check_input_settings=lambda device, **kwargs: check(**kwargs) if device==42 else None
        mic.RawInputStream=lambda device, **kwargs: stream(**kwargs) if device==42 else None
        with patch("audio.sys.platform","win32"):
            self.assertTrue(audio.status()["voice_ready"])
            audio.start()
            self.assertEqual(audio.stop(),"hello")
        self.assertEqual(mic.attempted,[(16000,1),(48000,1),(48000,2)])
        self.assertEqual(len(speech.samples),32000)

    def test_pending_language_probe_does_not_block_explicit_hold_to_talk(self):
        audio,mic,speech=self.make()
        continue_probe=threading.Event()
        speech.probe=lambda: (continue_probe.wait(1) and {"recognizers":["en-US"]}) or {"recognizers":[]}
        try:
            status=audio.status()
            self.assertTrue(status["voice_ready"])
            self.assertTrue(status["voice_checking"])
            self.assertFalse(mic.attempted)
            audio.start()
            self.assertEqual(audio.stop(),"hello")
        finally:
            continue_probe.set()

    def test_no_input_and_safe_recording_error(self):
        audio,mic,_=self.make()
        mic.available=False
        self.assertFalse(audio.status()["voice_ready"])
        self.assertNotIn("private device",audio.status()["voice_error"])
        with self.assertRaisesRegex(AudioError,"default microphone"):
            audio.start()
        mic.available=True
        mic.allowed=(8000,1)
        with self.assertRaisesRegex(AudioError,"privacy"):
            audio.start()
        self.assertIsNone(audio.record)
        self.assertIsNone(audio.mic)
        mic.allowed=(48000,2)
        audio.start()
        self.assertEqual(audio.stop(),"hello")

    def test_installed_language_probe_never_records(self):
        audio,mic,speech=self.make()
        speech.probe=lambda: {"recognizers":[]}
        audio.status()
        until=time.monotonic()+1
        while audio.probe_result is None and time.monotonic()<until:
            time.sleep(.01)
        state=audio.status()
        self.assertFalse(state["voice_ready"])
        self.assertEqual(state["voice_error"],"Install a Windows speech language")
        self.assertFalse(mic.attempted)
        speech.probe=lambda: {"recognizers":["en-US"]}
        audio.probe_at=0
        audio.status()
        until=time.monotonic()+1
        while audio.probing and time.monotonic()<until:
            time.sleep(.01)
        self.assertTrue(audio.status()["voice_ready"])

    def test_abandoned_capture_can_recover(self):
        audio,mic,_=self.make()
        audio.start()
        audio.finish()
        self.assertIsNone(audio.mic)
        self.assertIsNotNone(audio.record)
        audio.start()
        self.assertEqual(audio.stop(),"hello")
        self.assertEqual(mic.closed,2)

    def test_native_playback_does_not_need_portaudio(self):
        audio,mic,speech=self.make()
        speech.play_audio=Mock()
        audio.speak("hello")
        speech.play_audio.assert_called_once_with(b"synthetic test")
        self.assertFalse(audio.playing)

    def test_status_routes_keep_voice_backend_distinct_from_media(self):
        audio,mic,_=self.make()
        service=Service(Media(),audio,audio_backend="windows")
        self.assertEqual(service.handle("GET","/voice/status",{})["backend"],"windows")
        self.assertEqual(service.handle("GET","/voice/status",{})["voice_protocol"],3)
        self.assertTrue(service.handle("GET","/voice/status",{})["voice_ready"])
        mic.available=False
        state=service.handle("GET","/voice/status",{})
        self.assertFalse(state["voice_ready"])
        self.assertEqual(state["voice_backend"],"windows")
        self.assertIn("microphone",state["voice_error"])

    def test_http_voice_error_is_actionable_and_safe(self):
        audio,mic,_=self.make()
        mic.available=False
        server=serve("127.0.0.1",0,{"127.0.0.1"},Service(Media(),audio,audio_backend="windows"))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            request=Request(f"http://127.0.0.1:{server.server_port}/voice/start",data=b"{}",
                            headers={"Content-Type":"application/json"})
            with self.assertRaises(HTTPError) as failure:
                urlopen(request,timeout=3)
            self.assertEqual(failure.exception.code,503)
            detail=json.load(failure.exception)["error"]
            self.assertIn("microphone",detail)
            self.assertNotIn("private device",detail)
        finally:
            server.shutdown()
            server.server_close()

    def test_status_start_stop_and_unavailable_helper_routes(self):
        audio,mic,speech=self.make()
        service=Service(Media(),audio,audio_backend="windows")
        self.assertTrue(service.handle("GET","/voice/status",{})["voice_ready"])
        self.assertFalse(mic.attempted)  # readiness never opens the input
        self.assertTrue(service.handle("POST","/voice/start",{})["recording"])
        self.assertEqual(service.handle("POST","/voice/stop",{})["text"],"hello")
        self.assertIsNone(audio.mic)
        disabled=Service(Media(),None,audio_backend="windows",voice_error="Windows audio unavailable; check microphone permissions")
        self.assertFalse(disabled.handle("GET","/voice/status",{})["voice_ready"])
        with self.assertRaisesRegex(AudioError,"Windows audio unavailable"):
            disabled.handle("POST","/voice/start",{})

    def test_windows_memory_playback_validates_wave(self):
        buf=io.BytesIO()
        with wave.open(buf,"wb") as w:
            w.setparams((1,2,16000,0,"NONE",""))
            w.writeframes(b"\x01\x00"*1000)
        play=Mock()
        fake=types.SimpleNamespace(PlaySound=play,SND_MEMORY=4,SND_NODEFAULT=2)
        with patch.dict(sys.modules,winsound=fake):
            WindowsSpeech().play_audio(buf.getvalue())
        play.assert_called_once_with(buf.getvalue(),6)


if __name__=="__main__":
    unittest.main()
