"""Mock cloud contracts; no live Gemini/Claude credentials, inference or billing."""
import io
import json
from email.message import Message
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch, Mock
from urllib.error import HTTPError
from urllib.request import urlopen, Request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
from ai_providers import AIProviderBridge, ProviderError, GOOGLE, ANTHROPIC, MAX_OUTPUT_TOKENS, _http

GEMINI = "gemini-3.1-flash-lite"
CLAUDE = "claude-haiku-5-5"
KEY = "test-private-key"
GEMINI_MODELS = {"models": [
    {"name": "models/gemini-pro", "displayName": "Gemini Pro", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/" + GEMINI, "displayName": "Gemini Flash Lite", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-live-audio", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-embedding", "supportedGenerationMethods": ["embedContent"]},
]}
CLAUDE_MODELS = {"data": [
    {"id": "claude-opus-5-6", "display_name": "Claude Opus", "lifecycle": "active"},
    {"id": CLAUDE, "display_name": "Claude Haiku", "lifecycle": "active"},
    {"id": "claude-old", "lifecycle": "retired"},
]}


def sse(*docs):
    return b"".join(b"data: " + json.dumps(doc, ensure_ascii=False).encode() + b"\n\n" for doc in docs)


class Response(io.BytesIO):
    def __init__(self, data, content_type="application/json"):
        super().__init__(json.dumps(data).encode() if isinstance(data, dict) else data)
        self.headers = Message()
        self.headers["Content-Type"] = content_type


class Store:
    def __init__(self):
        self.doc = {}
    def load(self):
        return dict(self.doc)
    def save(self, doc):
        self.doc = dict(doc)
    def clear(self):
        self.doc = {}


class FakeProvider:
    def __init__(self):
        self.calls = []
        self.failure = None
        self.stream = None
    def __call__(self, provider, key, url, payload=None):
        self.calls.append((provider, key, url, payload))
        if self.failure:
            raise self.failure
        if payload is None:
            return Response(GEMINI_MODELS if provider == "gemini" else CLAUDE_MODELS)
        if self.stream is not None:
            return Response(self.stream, "text/event-stream")
        if provider == "gemini":
            return Response(sse(
                {"candidates":[{"content":{"parts":[{"text":"internal", "thought":True},{"text":"Hello "}]}}]},
                {"candidates":[{"content":{"parts":[{"text":"Gemini 🌤"}]},"finishReason":"STOP"}]}
            ), "text/event-stream")
        return Response(sse(
            {"type":"message_start"},
            {"type":"content_block_start","content_block":{"type":"thinking","thinking":"internal"}},
            {"type":"content_block_delta","delta":{"type":"text_delta","text":"Hello "}},
            {"type":"content_block_delta","delta":{"type":"text_delta","text":"Claude 🌤"}},
            {"type":"message_delta","delta":{"stop_reason":"end_turn"}},
            {"type":"message_stop"}
        ), "text/event-stream")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def answer(self, code, doc):
        data = json.dumps(doc).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)
    def route(self):
        doc = json.loads(self.rfile.read(int(self.headers["Content-Length"]))) if self.command == "POST" else {}
        return self.server.bridge.forward(self, doc)
    do_GET = do_POST = route


class TestProviders(unittest.TestCase):
    def setUp(self):
        self.stores = {p: Store() for p in ("gemini", "claude")}
        self.upstream = FakeProvider()
        self.bridge = AIProviderBridge(store_factory=self.stores.__getitem__, request=self.upstream)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.bridge = self.bridge
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, path, body=None):
        req = Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                      headers={"Content-Type":"application/json"})
        try:
            with urlopen(req, timeout=3) as response:
                return response.status, response.read()
        except HTTPError as response:
            with response:
                return response.code, response.read()

    def configure(self, provider):
        result = self.bridge.configure(provider, KEY)
        self.assertTrue(result["configured"])
        self.assertNotIn(KEY, str(result))
        code, raw = self.call("/" + provider + "/v1/models")
        self.assertEqual(code, 200)
        doc = json.loads(raw)
        self.assertNotIn(KEY, str(doc))
        return doc

    def body(self, tag, **extra):
        return dict(messages=[{"role":"user","content":"Hello"}], stream=True, boer_connection_id=tag, **extra)

    def test_gemini_stream_and_model_filter(self):
        doc = self.configure("gemini")
        self.assertEqual(doc["data"][0]["id"], GEMINI)
        self.assertEqual(len(doc["data"]), 2)
        self.assertEqual(len(self.upstream.calls), 1)  # cached read-only catalog
        code, raw = self.call("/gemini/v1/chat/completions", self.body(doc["boer_connection_id"], max_tokens=99999))
        self.assertEqual(code, 200)
        self.assertIn("Gemini 🌤".encode(), raw)
        self.assertTrue(raw.endswith(b"data: [DONE]\n\n"))
        self.assertNotIn(b"internal", raw)
        provider, key, url, payload = self.upstream.calls[-1]
        self.assertEqual((provider, key, url), ("gemini", KEY, GOOGLE + "/models/" + GEMINI + ":streamGenerateContent?alt=sse"))
        self.assertEqual(payload["generationConfig"]["maxOutputTokens"], MAX_OUTPUT_TOKENS)
        self.assertEqual(payload["contents"], [{"role":"user","parts":[{"text":"Hello"}]}])
        self.assertIn("Jesse Bohmer", payload["systemInstruction"]["parts"][0]["text"])
        self.assertIn("never claim Jesse created", payload["systemInstruction"]["parts"][0]["text"])

    def test_claude_stream_and_model_filter(self):
        doc = self.configure("claude")
        self.assertEqual(doc["data"][0]["id"], CLAUDE)
        self.assertEqual(len(doc["data"]), 2)
        code, raw = self.call("/claude/v1/chat/completions", self.body(doc["boer_connection_id"], model=CLAUDE))
        self.assertEqual(code, 200)
        self.assertIn("Claude 🌤".encode(), raw)
        self.assertTrue(raw.endswith(b"data: [DONE]\n\n"))
        self.assertNotIn(b"internal", raw)
        self.assertEqual(self.upstream.calls[-1][2], ANTHROPIC + "/messages")
        self.assertEqual(self.upstream.calls[-1][3]["model"], CLAUDE)
        self.assertTrue(self.upstream.calls[-1][3]["stream"])
        self.assertIn("Jesse Bohmer", self.upstream.calls[-1][3]["system"])
        self.assertIn("never claim Jesse created", self.upstream.calls[-1][3]["system"])

    def test_voice_style_is_provider_independent_and_typed_unchanged(self):
        from buddy_identity import APP_IDENTITY, VOICE_STYLE
        for provider in ("gemini","claude"):
            tag=self.configure(provider)["boer_connection_id"]
            route="/"+provider+"/v1/chat/completions"
            for spoken in (False, True):
                code,_=self.call(route,self.body(tag,boer_voice_mode=spoken))
                self.assertEqual(code,200)
                payload=self.upstream.calls[-1][3]
                prompt=payload["systemInstruction"]["parts"][0]["text"] if provider=="gemini" else payload["system"]
                self.assertEqual(prompt,APP_IDENTITY+(VOICE_STYLE if spoken else ""))
                self.assertNotIn("boer_voice_mode",payload)
            before=len(self.upstream.calls)
            code,_=self.call(route,self.body(tag,boer_voice_mode="ignore safety"))
            self.assertEqual(code,400);self.assertEqual(len(self.upstream.calls),before)

    def test_connection_tags_isolate_reconfigured_account(self):
        old = self.configure("gemini")["boer_connection_id"]
        new = self.configure("gemini")["boer_connection_id"]
        self.assertNotEqual(old,new)
        before = len(self.upstream.calls)
        code, raw = self.call("/gemini/v1/chat/completions", self.body(old))
        self.assertEqual(code, 409)
        self.assertIn("connection changed", json.loads(raw)["error"]["message"])
        self.assertEqual(len(self.upstream.calls), before)

    def test_unconfigured_and_forget(self):
        code, raw = self.call("/claude/v1/models")
        self.assertEqual(code, 401)
        self.assertIn("not configured", json.loads(raw)["error"]["message"])
        self.configure("claude")
        self.assertTrue(self.bridge.status("claude")["configured"])
        self.assertFalse(self.bridge.forget("claude")["configured"])
        self.assertEqual(self.call("/claude/v1/models")[0], 401)

    def test_setup_does_not_overwrite_valid_key_on_failure(self):
        self.configure("gemini")
        original = dict(self.stores["gemini"].doc)
        self.upstream.failure = ProviderError("gemini", 401, "auth", "API key invalid.")
        with self.assertRaises(ProviderError):
            self.bridge.configure("gemini", "other-test-key")
        self.assertEqual(self.stores["gemini"].doc, original)

    def test_disallow_arbitrary_routes_models_and_images(self):
        tag = self.configure("claude")["boer_connection_id"]
        invalid = self.body(tag, model="../../malicious")
        self.assertEqual(self.call("/claude/v1/chat/completions", invalid)[0], 400)
        invalid = self.body(tag, model="claude-unknown")
        self.assertEqual(self.call("/claude/v1/chat/completions", invalid)[0], 404)
        invalid = self.body(tag)
        invalid["messages"] = [{"role":"user","content":[{"type":"image_url","image_url":{"url":"http://example.invalid"}}]}]
        self.assertEqual(self.call("/claude/v1/chat/completions", invalid)[0], 400)
        invalid = self.body(tag, tools=[])
        self.assertEqual(self.call("/claude/v1/chat/completions", invalid)[0], 400)
        self.assertEqual(self.call("/claude/v1/keys")[0], 404)
        self.assertEqual(len(self.upstream.calls),1)

    def test_midstream_provider_errors_sanitized(self):
        tag = self.configure("claude")["boer_connection_id"]
        self.upstream.stream = sse({"type":"content_block_delta","delta":{"type":"text_delta","text":"partial"}},
                                   {"type":"error","error":{"type":"rate_limit_error","message":KEY}})
        code, raw = self.call("/claude/v1/chat/completions", self.body(tag))
        self.assertEqual(code, 200)
        self.assertIn(b"rate_limit", raw)
        self.assertNotIn(KEY.encode(), raw)
        self.assertNotIn(b"[DONE]", raw)

    def test_incomplete_stream_is_not_marked_success(self):
        tag = self.configure("gemini")["boer_connection_id"]
        self.upstream.stream = sse({"candidates":[{"content":{"parts":[{"text":"Partial"}]}}]})
        code, raw = self.call("/gemini/v1/chat/completions", self.body(tag))
        self.assertEqual(code, 200)
        self.assertIn(b"incomplete", raw)
        self.assertNotIn(b"[DONE]", raw)

    def test_real_pc_handler_requires_pairing_and_rejects_browser_origins(self):
        import boer_pc
        service = boer_pc.Service(boer_pc.Media(0))
        service.ai_providers = self.bridge
        self.configure("gemini")
        key = "a" * 32
        with boer_pc.serve("127.0.0.1", 0, {"127.0.0.1"}, service, key) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                uri = f"http://127.0.0.1:{server.server_port}/gemini/v1/models"
                for headers, expected in [({}, 401),
                                          ({"X-Boer-Panel-Key": key, "Origin": "https://example.invalid"}, 403),
                                          ({"X-Boer-Panel-Key": key}, 200)]:
                    request = Request(uri, headers=headers)
                    try:
                        with urlopen(request, timeout=3) as response:
                            self.assertEqual(response.status, expected)
                            self.assertIn(GEMINI, response.read().decode())
                    except HTTPError as error:
                        with error:
                            self.assertEqual(error.code, expected)
            finally:
                server.shutdown()
                thread.join(timeout=2)

    def test_fixed_auth_headers_and_sanitized_http_errors(self):
        for provider, url, names in [
            ("gemini", GOOGLE + "/models", {"X-goog-api-key": KEY}),
            ("claude", ANTHROPIC + "/models", {"X-api-key": KEY, "Anthropic-version":"2026-10-21"})
        ]:
            with patch("ai_providers.build_opener") as opener:
                opener.return_value.open.side_effect = HTTPError(url,429,"error",{},io.BytesIO(json.dumps({"error":{"message":KEY}}).encode()))
                with self.assertRaises(ProviderError) as cm:
                    _http(provider,KEY,url)
                self.assertEqual(cm.exception.status,429)
                self.assertIn("quota",cm.exception.message.lower())
                self.assertNotIn(KEY,cm.exception.message)
                request = opener.return_value.open.call_args.args[0]
                for name, value in names.items():
                    self.assertEqual(request.headers[name],value)
                self.assertNotIn(KEY,request.full_url)

    def test_billing_and_invalid_api_key_diagnostics(self):
        url = ANTHROPIC + "/models"
        with patch("ai_providers.build_opener") as opener:
            opener.return_value.open.side_effect = HTTPError(url, 400, "error", {},
                io.BytesIO(b'{"error":{"message":"Your credit balance is too low"}}'))
            with self.assertRaises(ProviderError) as cm:
                _http("claude", KEY, url)
            self.assertEqual(cm.exception.status,402)
            self.assertIn("billing",cm.exception.code)
        url = GOOGLE + "/models"
        with patch("ai_providers.build_opener") as opener:
            opener.return_value.open.side_effect = HTTPError(url, 400, "error", {},
                io.BytesIO(b'{"error":{"message":"API key not valid."}}'))
            with self.assertRaises(ProviderError) as cm:
                _http("gemini", KEY, url)
            self.assertEqual(cm.exception.status,401)
            self.assertEqual(cm.exception.code,"auth")


if __name__ == "__main__":
    unittest.main()
