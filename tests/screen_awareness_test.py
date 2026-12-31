"""Screen awareness fixture tests: no live desktop or external provider access."""
from __future__ import annotations
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, build_opener

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
from screen_awareness import (ScreenAwareness, ScreenError, DEFAULT_BASE, WIDTH, HEIGHT,
                              PREVIEW_BYTES, EXPIRES_IN, MAX_JPEG_BYTES, MAX_ANSWER,
                              load_config, save_config, normalize_base, local_vision_answer,
                              local_vision_status, encode_frame, DetailedReview, LocalTextReview)


class MemoryStore:
    def __init__(self, doc=None):
        self.doc = doc or {}
    def load(self):
        return dict(self.doc)
    def save(self, doc):
        self.doc = dict(doc)


class FakeTimer:
    def __init__(self, interval, callback, args):
        self.interval, self.callback, self.args = interval, callback, args
        self.started, self.cancelled = False, False
    def start(self):
        self.started = True
    def cancel(self):
        self.cancelled = True
    def fire(self):
        if self.started and not self.cancelled:
            self.callback(*self.args)


class Tests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.store = MemoryStore()
        self.captures = 0
        self.questions = []
        self.timers = []
        def grab():
            self.captures += 1
            return Image.new("RGB", (1920, 1080), (255, 0, 0))
        def answer(base, model, question, jpg):
            self.questions.append((base, model, question, jpg))
            return "The primary display is red."
        def timer(*args, **kwargs):
            t = FakeTimer(*args, **kwargs)
            self.timers.append(t)
            return t
        self.screen = ScreenAwareness(self.store, grab, answer, lambda: self.now, timer)

    def enable(self):
        return save_config(True, DEFAULT_BASE, "fixture-vision", self.store)

    def capture(self):
        code, body = self.screen.handle("POST", "/screen/capture", {})
        self.assertEqual(code, 200, body)
        self.assertRegex(body["handle"], "^[0-9a-f]{32}$")
        self.assertEqual(body["expires_in"], EXPIRES_IN)
        self.assertEqual((body["width"], body["height"]), (WIDTH, HEIGHT))
        return body["handle"]

    def preview(self, handle):
        return self.screen.handle("GET", f"/screen/preview/{handle}", {})

    def ask(self, handle, reviewed=True, question="What do you see?"):
        return self.screen.handle("POST", "/screen/ask", {"handle": handle,
                                                        "question": question,
                                                        "reviewed": reviewed})

    def test_disabled_default_and_status_never_capture(self):
        self.assertEqual(load_config(self.store)["enabled"], False)
        self.assertEqual(self.screen.status(), {"enabled": False, "ready": False,
                                              "width": WIDTH, "height": HEIGHT})
        self.assertEqual(self.screen.handle("POST", "/screen/capture", {})[0], 403)
        self.assertEqual(self.captures, 0)
        self.enable()
        self.assertEqual(self.screen.status()["ready"], True)
        self.assertEqual(self.captures, 0)
        self.assertEqual(self.screen.handle("GET", "/status", {}), None)
        self.assertEqual(self.screen.handle("GET", "/screen/capture", {})[0], 404)
        self.assertEqual(self.captures, 0)

    def test_capture_review_then_single_use_question(self):
        cfg = self.enable()
        handle = self.capture()
        self.assertEqual(self.captures, 1)
        self.assertEqual(self.ask(handle)[0], 409) # preview not delivered
        self.assertEqual(self.ask(handle, False)[0], 400)
        code, preview = self.preview(handle)
        self.assertEqual(code, 200)
        self.assertEqual(len(preview), PREVIEW_BYTES)
        # Full red primary display, RGB565 little-endian (slight black letterbox).
        i = (HEIGHT // 2 * WIDTH + WIDTH // 2) * 2
        self.assertEqual(preview[i:i+2], b"\x00\xf8")
        self.assertEqual(self.ask(handle),
                         (200, {"answer": "The primary display is red."}))
        self.assertEqual(len(self.questions), 1)
        base, model, question, jpeg = self.questions[0]
        self.assertEqual((base, model), (cfg["base"], cfg["model"]))
        self.assertEqual(question, "What do you see?")
        self.assertLessEqual(len(jpeg), MAX_JPEG_BYTES)
        with Image.open(BytesIO(jpeg)) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.size, (WIDTH, HEIGHT))
            self.assertGreater(image.getpixel((10,10))[0], 250)
        self.assertIsNone(self.screen._snapshot)
        self.assertEqual(self.preview(handle)[0], 410)
        self.assertEqual(self.ask(handle)[0], 410)
        self.assertEqual(len(self.questions), 1)
        self.assertTrue(self.timers[0].cancelled)

    def test_explicit_display_selection_and_review_boundary(self):
        self.enable()
        selected=[]
        def grab(target):
            selected.append(target)
            return Image.new("RGB",(1400,700),(0,0,255))
        self.screen.grab_display=grab
        for target in ("active","all"):
            code, response=self.screen.handle("POST","/screen/capture",{"target":target})
            self.assertEqual(code,200,response)
            self.assertEqual(response["target"],target)
            handle=response["handle"]
            self.assertEqual(self.ask(handle)[0],409)
            _,preview=self.preview(handle)
            self.assertEqual(len(preview),PREVIEW_BYTES)
            self.assertEqual(self.ask(handle)[0],200)
            self.assertEqual(Image.open(BytesIO(self.questions[-1][3])).size,(WIDTH,HEIGHT))
        self.assertEqual(selected,["active","all"])
        for invalid in ("other",[],1,{"redirect":"secret"}):
            self.assertEqual(self.screen.handle("POST","/screen/capture",{"target":invalid})[0],400)
        self.assertEqual(selected,["active","all"])

    def test_same_review_pixels_produce_same_model_image(self):
        # These high-resolution frames may differ below RGB565 precision.
        # Model input must never contain hidden pixels/details at source size.
        a=Image.new("RGB",(1920,1080),(248,0,0))
        b=Image.new("RGB",(1920,1080),(249,0,0))
        try:
            preview_a,jpeg_a=encode_frame(a)
            preview_b,jpeg_b=encode_frame(b)
            self.assertEqual(preview_a,preview_b)
            self.assertEqual(jpeg_a,jpeg_b)
            with Image.open(BytesIO(jpeg_a)) as image:
                self.assertEqual(image.size,(WIDTH,HEIGHT))
        finally:
            a.close();b.close()

    def test_detailed_review_uses_exact_gui_jpeg_and_is_single_use(self):
        self.enable()
        seen=[]
        def grab(target):
            seen.append(target)
            return Image.new("RGB",(1920,1080),(0,255,0))
        def timer(*args,**kwargs):
            t=FakeTimer(*args,**kwargs)
            self.timers.append(t)
            return t
        review=DetailedReview(self.store,grab,lambda *args:self.questions.append(args) or "Green.",lambda:self.now,timer)
        review.capture("active")
        with self.assertRaises(ScreenError):review.ask("Q",True)
        jpeg=review.preview()
        self.assertEqual(Image.open(BytesIO(jpeg)).size,(1920,1080))
        with self.assertRaises(ScreenError):review.ask("Q",False)
        self.assertEqual(review.ask("Q",True),"Green.")
        self.assertEqual(self.questions[-1][3],jpeg)
        with self.assertRaises(ScreenError):review.ask("Q",True)
        self.assertEqual(seen,["active"])
        review.capture("all");review.preview();self.now+=61
        with self.assertRaises(ScreenError):review.ask("Q",True)
        self.assertEqual(len(self.questions),1)

    def test_detailed_review_invalidated_by_configuration_change(self):
        self.enable()
        review=DetailedReview(self.store,lambda target:Image.new("RGB",(100,100)),lambda *_:"no")
        self.addCleanup(review.clear)
        review.capture("primary");review.preview()
        save_config(False,DEFAULT_BASE,"",self.store)
        with self.assertRaises(ScreenError):review.ask("Q",True)

    def test_expiry_clears_without_polling_and_handle_cant_be_reused(self):
        self.enable()
        old = self.capture()
        timer = self.timers[-1]
        self.assertTrue(timer.daemon)
        self.assertEqual(timer.interval, EXPIRES_IN)
        self.now += EXPIRES_IN
        timer.fire() # cleanup even if panel stops communicating
        self.assertIsNone(self.screen._snapshot)
        self.assertEqual(self.preview(old)[0], 410)
        new = self.capture()
        self.assertNotEqual(old, new)
        self.assertEqual(self.preview(old)[0], 404)
        self.assertEqual(self.screen.handle("POST", "/screen/discard", {"handle": old}),
                         (200, {"discarded": True}))
        self.assertEqual(self.preview(new)[0], 200)
        self.screen.handle("POST", "/screen/discard", {"handle": new})
        self.assertIsNone(self.screen._snapshot)

    def test_expiry_also_enforced_if_timer_not_fired(self):
        self.enable()
        handle = self.capture()
        self.assertEqual(self.preview(handle)[0], 200)
        self.now += EXPIRES_IN + 1
        self.assertEqual(self.ask(handle)[0], 410)
        self.assertEqual(self.questions, [])
        self.assertIsNone(self.screen._snapshot)

    def test_disable_and_reconfigure_invalidate_snapshot(self):
        self.enable()
        handle = self.capture()
        self.preview(handle)
        save_config(False, DEFAULT_BASE, "", self.store)
        self.assertEqual(self.ask(handle)[0], 403)
        self.assertIsNone(self.screen._snapshot)
        self.enable()
        handle = self.capture()
        self.preview(handle)
        save_config(True, "http://127.0.0.1:11434/v1", "second-model", self.store)
        self.assertEqual(self.ask(handle)[0], 410)
        self.assertEqual(self.questions, [])

    def test_reject_route_injection_and_malformed_body(self):
        self.enable()
        handle = self.capture()
        self.assertEqual(self.screen.handle("POST", "/screen/capture", {"source":"other"})[0], 400)
        self.assertEqual(self.preview(handle + "?evil=1")[0], 404)
        self.assertEqual(self.preview("x"*32)[0], 404)
        self.assertEqual(self.ask(handle, question="x"*1501)[0], 400)
        self.assertEqual(self.ask(handle, reviewed=1)[0], 400)
        self.assertEqual(self.screen.handle("POST", "/screen/ask",
                                          {"handle":handle,"question":"Hi","reviewed":True,
                                           "base":"https://evil.example/v1"})[0], 400)
        self.assertEqual(self.captures, 1)
        self.assertEqual(self.questions, [])

    def test_failure_never_leaks_internal_content(self):
        self.enable()
        self.screen.grab = lambda: (_ for _ in ()).throw(RuntimeError("secret-screen-data"))
        code, body = self.screen.handle("POST", "/screen/capture", {})
        self.assertEqual(code, 503)
        self.assertNotIn("secret-screen-data", body["error"])
        self.screen.grab = lambda: Image.new("RGB", (100,100))
        handle = self.capture()
        self.preview(handle)
        self.screen.answer = lambda *x: (_ for _ in ()).throw(ScreenError(503, "Load a vision model"))
        self.assertEqual(self.ask(handle), (503, {"error": "Load a vision model"}))
        self.assertIsNone(self.screen._snapshot)

    def test_strict_local_model_config(self):
        self.assertEqual(normalize_base("http://localhost:11434/v1/"),
                         "http://127.0.0.1:11434/v1")
        for base in ("https://example.org/v1", "http://192.168.1.2:1234/v1",
                     "http://127.0.0.1:8768/v1", "http://127.0.0.1:8766/v1",
                     "http://127.0.0.1:1234/v1?x=y", "http://127.0.0.1:1234/else",
                     "http://user@127.0.0.1:1234/v1", "http://127.0.0.1.example:1234/v1",
                     "http://127.0.0.1:1234/v1#redirect"):
            with self.subTest(base=base), self.assertRaises(ValueError):
                save_config(True, base, "fixture", self.store)
        with self.assertRaises(ValueError):
            save_config(True, DEFAULT_BASE, "", self.store)
        self.store.doc = {"enabled": True, "base": "https://example.org/v1", "model": "fixture"}
        self.assertFalse(load_config(self.store)["enabled"])
        self.enable()
        saved = save_config(False, "bad endpoint", "bad model name", self.store)
        self.assertFalse(saved["enabled"])
        self.assertFalse(load_config(self.store)["enabled"])


class LocalTextReviewTests(unittest.TestCase):
    def test_review_expiry_and_exact_image(self):
        now=[100.]
        seen=[]
        review=LocalTextReview(grab=lambda _target: Image.new("RGB",(640,480),"white"),
          recognize=lambda jpg: seen.append(jpg) or "Fixture text",
          clock=lambda:now[0],timer_factory=FakeTimer)
        self.addCleanup(review.clear)
        review.capture("active")
        with self.assertRaises(ScreenError): review.ask("",True)
        exact=review.preview()
        with self.assertRaises(ScreenError): review.ask("",False)
        self.assertEqual(seen,[])
        self.assertEqual(review.ask("",True),"Fixture text")
        self.assertEqual(seen,[exact])
        with self.assertRaises(ScreenError): review.ask("",True)
        review.capture("primary");review.preview();now[0]+=EXPIRES_IN
        with self.assertRaises(ScreenError): review.ask("",True)
        self.assertEqual(seen,[exact])

    def test_no_provider_or_screen_route(self):
        with patch("screen_awareness.load_config",side_effect=AssertionError("No model config")), \
             patch("screen_awareness.build_opener",side_effect=AssertionError("No network")):
            review=LocalTextReview(grab=lambda _:Image.new("RGB",(500,200),"white"),
                recognize=lambda _:"Fixture text",timer_factory=FakeTimer)
            review.capture("all");review.preview()
            self.assertEqual(review.ask("",True),"Fixture text")
        self.assertIsNone(ScreenAwareness().handle("GET","/ocr",{}))


class HTTPFixture(BaseHTTPRequestHandler):
    seen = []
    reply = {"choices": [{"message": {"content": "x" * (MAX_ANSWER + 30)}}]}
    redirect = False
    http_status = 200
    def do_GET(self):
        type(self).seen.append((self.path,None))
        if self.redirect:
            self.send_response(307)
            self.send_header("Location","/never-forward")
            self.end_headers()
            return
        payload=json.dumps({"data":[{"id":"fixture-vision"}]}).encode()
        self.send_response(200);self.send_header("Content-Length",str(len(payload)));self.end_headers();self.wfile.write(payload)
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        type(self).seen.append((self.path, json.loads(body)))
        if self.redirect:
            self.send_response(307)
            self.send_header("Location", "/never-forward")
            self.end_headers()
            return
        if self.http_status != 200:
            self.send_response(self.http_status)
            self.end_headers()
            self.wfile.write(b"secret provider echo")
            return
        encoded = json.dumps(self.reply).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)
    def log_message(self,*args):
        pass


class LocalModelTests(unittest.TestCase):
    def setUp(self):
        HTTPFixture.seen.clear()
        HTTPFixture.redirect = False
        HTTPFixture.http_status = 200
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), HTTPFixture)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}/v1"

    def test_model_list_check_stays_local_and_sends_no_image(self):
        self.assertIn("Local model is listed",local_vision_status(self.base,"fixture-vision"))
        self.assertIn("not listed",local_vision_status(self.base,"different"))
        self.assertEqual(HTTPFixture.seen,[("/v1/models",None),("/v1/models",None)])
        HTTPFixture.redirect=True
        self.assertIn("declined",local_vision_status(self.base,"fixture-vision"))
        self.assertEqual(HTTPFixture.seen[-1],("/v1/models",None))

    def test_loopback_only_image_request_and_bounded_reply(self):
        with patch.dict("os.environ", {"HTTP_PROXY": "http://127.0.0.1:1",
                                       "ALL_PROXY": "http://127.0.0.1:1",
                                       "NO_PROXY": ""}):
            answer = local_vision_answer(self.base,"fixture-model","Inspect this",b"fixture-jpeg")
        self.assertEqual(len(answer), MAX_ANSWER)
        path, body = HTTPFixture.seen[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(body["model"], "fixture-model")
        self.assertFalse(body["stream"])
        content = body["messages"][0]["content"]
        self.assertEqual(content[0]["text"], "Inspect this")
        self.assertEqual(content[1]["image_url"]["url"],
                         "data:image/jpeg;base64," + base64.b64encode(b"fixture-jpeg").decode())

    def test_redirect_never_forwards_screenshot(self):
        HTTPFixture.redirect = True
        with self.assertRaises(ScreenError):
            local_vision_answer(self.base, "fixture-model", "Q", b"fixture")
        self.assertEqual([path for path,_ in HTTPFixture.seen], ["/v1/chat/completions"])

    def test_provider_error_never_returns_echo(self):
        HTTPFixture.http_status = 400
        with self.assertRaises(ScreenError) as ctx:
            local_vision_answer(self.base, "fixture-model", "Q", b"fixture")
        self.assertNotIn("secret", str(ctx.exception))
        self.assertIn("vision-capable", str(ctx.exception))


class PairedServiceTest(unittest.TestCase):
    def test_http_handler_authorizes_capture_and_binary_preview(self):
        from boer_pc import Media, Service, serve
        service = Service(Media())
        store = MemoryStore()
        save_config(True, DEFAULT_BASE, "fixture-vision", store)
        calls = []
        def grab():
            calls.append(True)
            return Image.new("RGB", (400, 200), (0, 255, 0))
        service.screen = ScreenAwareness(store, grab, lambda *_: "Green screen")
        self.addCleanup(service.screen.clear)
        key = "abc1" * 8
        server = serve("127.0.0.1", 0, {"127.0.0.1"}, service, panel_key=key)
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        opener = build_opener(ProxyHandler({}))

        def request(path, body=None, authorized=True, origin=None):
            headers = {"Accept": "*/*"}
            if authorized:
                headers["X-Boer-Panel-Key"] = key
            if origin:
                headers["Origin"] = origin
            data = None
            if body is not None:
                data = json.dumps(body).encode()
                headers["Content-Type"] = "application/json"
            return opener.open(Request(base+path, data=data, headers=headers), timeout=5)

        with self.assertRaises(HTTPError) as bad:
            request("/screen/capture", {}, authorized=False)
        self.assertEqual(bad.exception.code, 401)
        bad.exception.close()
        with self.assertRaises(HTTPError) as origin:
            request("/screen/capture", {}, origin="https://untrusted.example")
        self.assertEqual(origin.exception.code, 403)
        origin.exception.close()
        self.assertEqual(calls, [])
        with request("/screen/status") as reply:
            self.assertTrue(json.load(reply)["ready"])
        self.assertEqual(calls, [])
        with request("/screen/capture", {}) as reply:
            handle = json.load(reply)["handle"]
        self.assertEqual(len(calls), 1)
        with self.assertRaises(HTTPError) as review:
            request("/screen/ask", {"handle":handle, "question":"Q", "reviewed":True})
        self.assertEqual(review.exception.code, 409)
        review.exception.close()
        with request(f"/screen/preview/{handle}") as reply:
            self.assertEqual(reply.headers.get_content_type(), "application/octet-stream")
            self.assertEqual(reply.headers["Cache-Control"], "no-store")
            pixels = reply.read()
        self.assertEqual(len(pixels), PREVIEW_BYTES)
        i=(HEIGHT//2*WIDTH+WIDTH//2)*2
        self.assertEqual(pixels[i:i+2], b"\xe0\x07")
        with request("/screen/ask", {"handle":handle,"question":"Q","reviewed":True}) as reply:
            self.assertEqual(json.load(reply), {"answer":"Green screen"})
        with self.assertRaises(HTTPError) as expired:
            request(f"/screen/preview/{handle}")
        self.assertEqual(expired.exception.code, 410)
        expired.exception.close()


if __name__ == "__main__":
    unittest.main()
