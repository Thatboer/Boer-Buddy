"""Exercise the real companion routes with memory audio and loopback STT, TTS and VLC."""

import io
import os
import json
import sys
import threading
import unittest
import wave
import tempfile
from unittest.mock import Mock
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
from boer_pc import Media, Service, serve, classify_pc_activity, pc_activity, clock_status
from audio import Audio, SpeechServer, AudioError
from local_voice import LocalSpeech, POCKET_VOICES


class Backend(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data):
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.server.commands.append(self.path)
        self.reply(
            b'{"state":"playing","information":{"category":{"meta":{"title":"Track 1","artist":"Test"}}}}'
        )

    def do_POST(self):
        payload = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/v1/audio/transcriptions":
            self.server.audio = payload
            self.reply(b'{"text":"hello"}')
        elif self.path == "/v1/audio/speech":
            self.server.speech = json.loads(payload)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setparams((1, 2, 16000, 0, "NONE", ""))
                w.writeframes(b"\x04\x00" * 8000)
            self.reply(buf.getvalue())
        else:
            self.send_error(404)


class Sound:
    played = 0

    class RawInputStream:
        def __init__(self, **kw):
            self.callback = kw["callback"]

        def start(self):
            self.callback(bytes(8000), 4000, None, None)

        def stop(self):
            pass

        def close(self):
            pass

    class RawOutputStream:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def write(self, data):
            Sound.played += len(data)


class Tests(unittest.TestCase):
    def test_saved_avatar_route_bounded(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"LOCALAPPDATA":directory}):
            root=Path(directory)/"BOER-AI";root.mkdir()
            pixels=bytes([20,50,80,255])*64*64
            (root/"avatar.skin").write_bytes(b"BSK1"+bytes([64])+pixels)
            (root/"settings.json").write_text(json.dumps({"skinName":"Jesse Test","skinSlim":True}))
            with urlopen(self.base+"/avatar/skin",timeout=4) as response:
                self.assertEqual(response.headers["Content-Type"],"application/octet-stream")
                self.assertEqual(response.read(),b"BSK2"+bytes([64,1,10])+b"Jesse Test"+pixels)
            with self.assertRaises(HTTPError):urlopen(self.base+"/avatar/skin?file=settings.json",timeout=4)
            with self.assertRaises(HTTPError):self.call("/avatar/skin",{"path":"settings.json"})
            (root/"avatar.skin").write_bytes(b"BSK1"+bytes([64])+pixels+b"too long")
            with self.assertRaises(HTTPError):urlopen(self.base+"/avatar/skin",timeout=4)

    def test_panel_voice_preferences(self):
        # Real HTTP routes, isolated settings and a fake audio sink. No mic or
        # network downloads. External providers do not expose these controls.
        self.assertEqual(self.call("/voice/preferences"),{"supported":False})
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            local=LocalSpeech(root=root)
            old=self.host.service.audio.server
            self.host.service.audio.server=local
            try:
                with patch("local_voice.tts_available",return_value=True), patch("local_voice.whisper_available",return_value=True), patch("local_voice.download_file",side_effect=AssertionError("Unexpected voice download")):
                    from local_voice import save_selection,load_selection
                    save_selection("whisper","pocket_alba",root)
                    data=self.call("/voice/preferences")
                    self.assertTrue(data["supported"])
                    self.assertEqual(data["selected"],"pocket_alba")
                    self.assertEqual([v["id"] for v in data["voices"]],list(POCKET_VOICES))
                    with self.assertRaises(HTTPError):
                        self.call("/voice/preferences",{"action":"select","voice":"../../custom"})
                    with self.assertRaises(HTTPError):
                        self.call("/voice/preferences",{"action":"preview","voice":"pocket_alba","text":"arbitrary"})
                    self.assertEqual(self.call("/voice/preferences",{"action":"select","voice":"pocket_anna"})["selected"],"pocket_anna")
                    self.assertEqual(load_selection(root),{"stt":"whisper","tts":"pocket_anna"})
                    with patch.object(self.host.service.audio,"speak") as speak:
                        result=self.call("/voice/preferences",{"action":"preview","voice":"pocket_george"})
                        self.assertEqual(result["previewed"],"pocket_george")
                        self.assertEqual(result["selected"],"pocket_anna")
                        self.assertEqual(speak.call_args.kwargs["engine"].selection()["tts"],"pocket_george")
                        self.assertTrue(speak.call_args.kwargs["strict"])
                    self.assertEqual(load_selection(root)["tts"],"pocket_anna")
                    with patch("local_voice.tts_available",return_value=False):
                        with self.assertRaises(HTTPError):
                            self.call("/voice/preferences",{"action":"select","voice":"pocket_mary"})
            finally:
                self.host.service.audio.server=old

    def test_strict_preview_never_plays_fallback(self):
        engine=Mock()
        engine.last_error="Pocket voice failed"
        engine.synthesize.return_value=b"not real audio"
        with self.assertRaises(AudioError):
            self.audio.speak("fixed sample", engine=engine,strict=True)
        engine.play_audio.assert_not_called()
        self.assertFalse(self.audio.playing)

    def test_pc_clock_status(self):
        with patch("boer_pc.time.time",return_value=1798000000):
            data=clock_status()
            self.assertEqual(data["clock_epoch"],1798000000)
            self.assertGreaterEqual(data["clock_offset_minutes"],-720)
            self.assertLessEqual(data["clock_offset_minutes"],840)
        with patch("boer_pc.time.time",return_value=0):
            self.assertEqual(clock_status(),{})
        status=self.call("/status")
        self.assertIn("clock_epoch",status)
        self.assertIn("clock_offset_minutes",status)

    def test_pc_activity_classification(self):
        self.assertEqual(classify_pc_activity(60000, 59999), "active")
        self.assertEqual(classify_pc_activity(60001, 1), "idle")
        self.assertEqual(classify_pc_activity(30, 0xfffffff0), "active")
        self.assertEqual(classify_pc_activity(10, 20), "unknown")
        with patch("sys.platform","linux"):
            self.assertEqual(pc_activity(),"unknown")
        with patch("boer_pc.pc_activity",return_value="active"):
            status=self.call("/status")
        self.assertEqual(status["pc_activity"],"active")
        self.assertNotIn("last_input", status)

    def start(self, server):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}"

    def setUp(self):
        self.backend = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
        self.backend.commands = []
        url = self.start(self.backend)
        with patch.dict(sys.modules, sounddevice=Sound), patch.dict(
            "os.environ", {"BOER_VLC_PASSWORD": "fixture", "BOER_SPEECH_KEY": ""}
        ):
            speech = SpeechServer(url + "/v1", "bf_emma", "whisper-1", "kokoro")
            self.audio = Audio(speech)
            media = Media(self.backend.server_port)
        self.host = serve("127.0.0.1", 0, {"127.0.0.1"}, Service(media, self.audio))
        self.base = self.start(self.host)

    def call(self, path, body=None, **headers):
        req = Request(
            self.base + path,
            headers={"Content-Type": "application/json", **headers},
            data=None if body is None else json.dumps(body).encode(),
        )
        with urlopen(req, timeout=4) as result:
            return json.load(result)

    def test_paired_listener_requires_key_before_side_effects(self):
        key = "0123456789abcdef" * 2
        self.host.panel_key = key
        for headers in ({}, {"X-Boer-Panel-Key": "f"*32},
                        {"X-Boer-Panel-Key": "é"*32},
                        {"X-Boer-Panel-Key": key, "Origin": "http://example.com"}):
            before = list(self.backend.commands)
            with self.assertRaises(HTTPError) as result:
                self.call("/media/next", {}, **headers)
            self.assertIn(result.exception.code, (401, 403))
            self.assertEqual(before, self.backend.commands)
        self.assertEqual(self.call("/status", **{"X-Boer-Panel-Key": key})["track"], "Track 1")
        self.assertTrue(self.call("/media/next", {}, **{"X-Boer-Panel-Key": key})["playing"])
        with self.assertRaises(ValueError):
            serve("192.168.1.1", 0, set(), self.host.service)

    def test_gentle_focus_chime(self):
        from focus_chime import chime_wave
        with wave.open(io.BytesIO(chime_wave(0))) as w:
            self.assertEqual(w.getframerate(),22050)
            self.assertEqual(set(w.readframes(w.getnframes())),{0})
        with wave.open(io.BytesIO(chime_wave(28))) as w:
            from array import array
            self.assertAlmostEqual(w.getnframes()/w.getframerate(), 2.2)
            pcm=array("h",w.readframes(w.getnframes()))
            self.assertGreater(len(set(pcm)), 100)
            self.assertLess(max(map(abs, pcm)), 5000)
            self.assertEqual(pcm[0],0)
            self.assertEqual(pcm[-1],0)
        self.host.panel_key="a"*32
        with patch("focus_chime.play_chime") as play:
            with self.assertRaises(HTTPError): self.call("/focus/chime",{"volume":28})
            play.assert_not_called()
            self.assertTrue(self.call("/focus/chime",{"volume":28},**{"X-Boer-Panel-Key":"a"*32})["played"])
            play.assert_called_once_with(28)
            with self.assertRaises(HTTPError): self.call("/focus/chime",{"volume":101},**{"X-Boer-Panel-Key":"a"*32})

    def test_weather_opt_in_and_cache(self):
        from weather import Weather
        with patch.object(Weather,"fetch",side_effect=[
            {"results":[{"name":"Fixture","country_code":"US","latitude":45,"longitude":-90}]},
            {"current":{"weather_code":61,"temperature_2m":47.1,"is_day":1}},
        ]) as fetch:
            with self.assertRaises(HTTPError): self.call("/weather/current",{"city":""})
            fetch.assert_not_called()
            result=self.call("/weather/current",{"city":"Fixture"})
            self.assertEqual(result,{"place":"Fixture, US","temp_f":47,"condition":"Rain","background":7})
            self.assertEqual(self.call("/weather/current",{"city":"Fixture"}),result)
            self.assertEqual(fetch.call_count,2)

    def test_live_snow_uses_animated_snow_scene(self):
        from weather import Weather
        with patch.object(Weather,"fetch",side_effect=[
            {"results":[{"name":"Fixture","country_code":"US","latitude":45,"longitude":-90}]},
            {"current":{"weather_code":73,"temperature_2m":26.1,"is_day":1}},
        ]):
            self.assertEqual(Weather().current("Fixture"),
                {"place":"Fixture, US","temp_f":26,"condition":"Snow","background":9})

    def test_per_app_volume_only(self):
        from app_volume import apply_sessions, executable_for_source
        from types import SimpleNamespace
        class Volume:
            def __init__(self, value): self.value=value;self.calls=[]
            def GetMasterVolume(self): return self.value
            def SetMasterVolume(self,value,context): self.value=value;self.calls.append(value)
        vlc, vlc2, spotify = Volume(.35),Volume(.45),Volume(.8)
        sessions=[SimpleNamespace(Process=SimpleNamespace(name=lambda:"VLC.exe"),SimpleAudioVolume=vlc),
                  SimpleNamespace(Process=SimpleNamespace(name=lambda:"vlc.exe"),SimpleAudioVolume=vlc2),
                  SimpleNamespace(Process=SimpleNamespace(name=lambda:"spotify.exe"),SimpleAudioVolume=spotify)]
        source="vlc.exe"
        spotify_source="SpotifyAB.SpotifyMusic_abcd!Spotify"
        self.assertEqual(executable_for_source(spotify_source),"spotify.exe")
        self.assertEqual(apply_sessions(sessions,source),40)
        self.assertEqual(apply_sessions(sessions,source,5),45)
        self.assertEqual(vlc.calls,[.45]);self.assertEqual(vlc2.calls,[.45]);self.assertEqual(spotify.calls,[])
        self.assertEqual(apply_sessions(sessions,source,-100),0)
        self.assertIsNone(apply_sessions(sessions,"unmatched"))
        self.assertIsNone(apply_sessions(sessions,spotify_source,5))
        self.assertEqual(spotify.calls,[])
        media=Media()
        with patch("boer_pc.sys.platform","win32"),patch.object(media,"windows_media",return_value={"source":source,"media_ready":True,"result":""}),patch("app_volume.windows_app_volume",return_value=None) as vol,patch.object(media,"media_key") as keys:
            self.assertEqual(media.status("louder",source)["result"],"App volume unavailable")
            vol.assert_not_called();keys.assert_not_called()
            vol.reset_mock()
            # Use a fresh response: the status dict receives the result.
            media.windows_media.return_value={"source":source,"media_ready":True,"result":""}
            self.assertEqual(media.status("quieter","other.exe")["result"],"Player changed; try again")
            vol.assert_not_called();keys.assert_not_called()

    def test_deck_launch_disabled_and_whitelist(self):
        media=Media()
        with patch("boer_pc.sys.platform","win32"),patch.object(media,"windows_media",return_value={"source":"","media_ready":False}),patch("boer_pc.subprocess.Popen") as launch:
            self.assertEqual(media.status("calculator")["result"],"PC app launching is not enabled")
            launch.assert_not_called()
            media.deck_apps=True
            self.assertEqual(media.status("notepad")["result"],"Opened notepad")
            self.assertTrue(str(launch.call_args.args[0][0]).lower().endswith("system32/notepad.exe") or str(launch.call_args.args[0][0]).lower().endswith("system32\\notepad.exe"))
            self.assertFalse(launch.call_args.kwargs["shell"])
            with self.assertRaises(ValueError):media.status("powershell")
            
    def test_accounting(self):
        status = self.call("/status")
        self.assertEqual(status["track"], "Track 1")
        for k in ("cpu", "memory", "disk"):
            self.assertTrue(0 <= status[k] <= 100)
        for command in Media.commands:
            self.assertTrue(self.call("/media/" + command, {})["playing"])
            self.assertIn(Media.commands[command], self.backend.commands[-1])

    def test_media_status_alias(self):
        self.assertEqual(self.call("/media/status")["track"], "Track 1")
        self.assertEqual(self.call("/media/status")["protocol"], 4)

    def test_voice_capabilities(self):
        self.assertTrue(self.call("/voice/status")["voice_ready"])
        self.assertFalse(self.call("/voice/status")["wake_ready"])
        self.assertEqual(self.call("/status")["voice_backend"], "external")
        self.host.service.audio = None
        self.assertFalse(self.call("/voice/status")["voice_ready"])
        self.assertFalse(self.call("/status")["voice_ready"])

    def test_windows_speech_adapter(self):
        from windows_speech import WindowsSpeech
        from audio import RATE
        import base64
        speech = WindowsSpeech()
        with patch.object(speech, "run", return_value={"text":" hello "}) as call:
            self.assertEqual(speech.transcribe(b"\x00\x00"*RATE), "hello")
            action, = call.call_args.args
            self.assertEqual(action, "transcribe")
            raw=base64.b64decode(call.call_args.kwargs["wav"])
            with wave.open(io.BytesIO(raw)) as src:
                self.assertEqual(src.getframerate(), RATE)
                self.assertEqual(src.getnchannels(), 1)
                self.assertEqual(src.getnframes(), RATE)
        buf=io.BytesIO()
        with wave.open(buf,"wb") as out:
            out.setparams((1, 2, RATE, 0, "NONE", ""))
            out.writeframes(b"\x00\x00"*100)
        with patch.object(speech,"run",return_value={"wav":base64.b64encode(buf.getvalue()).decode()}):
            self.assertEqual(speech.synthesize("test phrase"),buf.getvalue())
        with self.assertRaises(ValueError):
            speech.transcribe(b"")

    def test_native_rate_recording_fallback(self):
        class NativeSound(Sound):
            @staticmethod
            def query_devices(**kw):
                return {"default_samplerate":48000}
            class RawInputStream(Sound.RawInputStream):
                def __init__(self, **kw):
                    if kw["samplerate"] == 16000:
                        raise RuntimeError("Unsupported sample rate")
                    super().__init__(**kw)
                def start(self):
                    self.callback(bytes(48000*2),48000,None,None)
        with patch.dict(sys.modules,sounddevice=NativeSound):
            audio=Audio(self.audio.server)
        audio.start()
        self.assertEqual(audio.sample_rate,48000)
        self.assertEqual(audio.stop(),"hello")
        self.assertIn(b"RIFF",self.backend.audio)

    def test_media_fallback_and_uncertain_control(self):
        media = Media()
        response = {"track": "Live track", "playing": True, "media_ready": True}
        async def broken(command):
            raise ImportError("projection missing")
        with patch.object(media, "windows_status", broken), patch.object(media, "windows_fallback", return_value=response) as fallback:
            self.assertEqual(media.windows_media("")["track"], "Live track")
            self.assertEqual(media.backend, "powershell")
            media.windows_media("next")
            self.assertEqual(fallback.call_args_list[-1].args, ("next",))
            fallback.side_effect = RuntimeError("uncertain")
            self.assertEqual(media.windows_media("next")["result"], "Control not confirmed")
            self.assertEqual(fallback.call_count, 3)

    def test_media_key_fallback(self):
        media = Media()
        async def broken(command):
            raise ImportError("projection missing")
        with patch.object(media, "windows_status", broken), patch.object(media, "windows_fallback", side_effect=RuntimeError("unavailable")), patch.object(media, "media_key") as key:
            self.assertFalse(media.windows_media("")["media_ready"])
            state = media.windows_media("next")
            self.assertEqual(state["result"], "Media key sent (unconfirmed)")
            key.assert_called_once_with("next")

    def test_artwork_conversion_and_route(self):
        from artwork import panel_artwork, BYTE_COUNT
        from PIL import Image
        import hashlib
        buf = io.BytesIO()
        Image.new("RGB", (40, 40), (255, 0, 0)).save(buf, format="PNG")
        pixels = panel_artwork(buf.getvalue())
        self.assertEqual(len(pixels), BYTE_COUNT)
        self.assertEqual(pixels[:2], b"\x00\xf8")
        artwork_id = hashlib.sha256(pixels).hexdigest()
        media = self.host.service.media
        media.artwork_pixels, media.artwork_id = pixels, artwork_id
        with urlopen(self.base + "/media/artwork/" + artwork_id, timeout=4) as result:
            self.assertEqual(result.headers.get_content_type(), "application/octet-stream")
            self.assertEqual(result.read(), pixels)
        media.clear_artwork()
        with self.assertRaises(HTTPError) as missing:
            urlopen(self.base + "/media/artwork/" + artwork_id, timeout=4)
        self.assertEqual(missing.exception.code, 404)
        with self.assertRaises(Exception):
            panel_artwork(b"not an image")

    def test_windows_disk_path_type(self):
        import psutil
        actual = psutil.disk_usage
        def require_string(path):
            self.assertIsInstance(path, str)
            return actual(path)
        with patch("psutil.disk_usage", require_string):
            status = self.call("/status")
        self.assertEqual(status["track"], "Track 1")
        self.assertTrue(0 <= status["disk"] <= 100)

    def test_voice(self):
        self.assertTrue(self.call("/voice/start", {})["recording"])
        self.assertEqual(self.call("/voice/stop", {})["text"], "hello")
        self.assertIn(b"RIFF", self.backend.audio)
        self.assertTrue(self.call("/voice/speak", {"text": "Good day"})["played"])
        self.assertEqual(Sound.played, 16000)
        self.assertEqual(self.backend.speech["voice"], "bf_emma")
        self.audio.wake_enabled = True
        self.audio.pending = ("test wake", float("inf"))
        self.assertEqual(self.call("/voice/wake")["text"], "test wake")
        self.assertEqual(self.call("/voice/wake")["text"], "")

    def test_custom_wake(self):
        self.audio.wake_enabled = True
        self.audio.pending = ("old phrase", float("inf"))
        self.assertEqual(self.call("/voice/wake", {"phrase": "Hey Duck"})["text"], "")
        self.assertEqual(self.audio.wake_phrase, "hey duck")
        self.audio.pending = ("new phrase", float("inf"))
        self.assertEqual(self.call("/voice/wake", {"phrase": "HEY DUCK"})["text"], "new phrase")
        with self.assertRaises(HTTPError):
            self.call("/voice/wake", {"phrase": "bad  phrase!"})
        self.assertEqual(self.audio.wake_phrase, "hey duck")

    def test_permissions(self):
        with self.assertRaises(HTTPError) as err:
            self.call("/voice/start", {}, Origin="http://example.org")
        self.assertEqual(err.exception.code, 403)
        self.host.allowed.clear()
        with self.assertRaises(HTTPError) as err:
            self.call("/status")
        self.assertEqual(err.exception.code, 403)


if __name__ == "__main__":
    unittest.main()


