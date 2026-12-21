"""Exercise the real companion routes with memory audio and loopback STT, TTS and VLC."""

import io
import json
import sys
import threading
import unittest
import wave
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
from boer_pc import Media, Service, serve
from audio import Audio, SpeechServer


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
        self.assertEqual(self.call("/media/status")["protocol"], 2)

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


