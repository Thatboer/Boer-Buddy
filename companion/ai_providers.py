"""Text-only Gemini / Claude gateway for the authenticated Buddy PC link.

Provider secrets stay in per-user DPAPI storage. The panel gets fixed model and
chat routes, not credentials, arbitrary upstream URLs, tools or image uploads.
"""
from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import re
import secrets
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from integration_store import ProtectedStore
from buddy_identity import APP_IDENTITY, instructions_for_voice

NAMES = {"gemini": "Gemini", "claude": "Claude"}
GOOGLE = "https://generativelanguage.googleapis.com/v1beta"
ANTHROPIC = "https://api.anthropic.com/v1"
ANTHROPIC_VERSION = "2026-10-21"
MAX_INPUT_BYTES = 32768
MAX_REPLY_BYTES = 6000  # Keep below Buddy's 6144-byte text limit.
MAX_OUTPUT_TOKENS = 1536
MAX_MODELS = 24
MAX_UPSTREAM_BYTES = 2 * 1024 * 1024
MAX_EVENT_BYTES = 65536
MODEL_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,126}")
CACHE_SECONDS = 180


class ProviderError(Exception):
    """Only fixed, safe messages are exposed; never reveal upstream bodies/keys."""
    def __init__(self, provider, status, code, detail):
        self.provider = provider
        self.status = status
        self.code = code
        self.message = NAMES.get(provider, "AI") + " " + detail
        super().__init__(self.message)

    def document(self):
        return {"error": {"message": self.message, "code": self.code,
                          "status": self.status, "provider": self.provider}}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _error(provider, status, body=None):
    # Inspect provider codes and diagnostic markers only to classify the error.
    # Nothing from the original message, including an accidental key, leaves here.
    marker = json.dumps(body or {}, ensure_ascii=True).lower()[:32768]
    if status == 402 or any(x in marker for x in (
            "credit balance is too low", "billing_error", "billing_not_enabled",
            "insufficient credits", "payment required", "billing disabled",
            "billing is not enabled", "insufficient_quota")):
        return ProviderError(provider, 402, "billing", "API billing or credits need attention.")
    if status == 401 or any(x in marker for x in (
            "api_key_invalid", "api key not valid", "invalid api key",
            "authentication_error", "unauthenticated", "access_token_type_unsupported")):
        return ProviderError(provider, 401, "auth", "API key invalid. Reconnect in BOER PC.")
    if status == 403 or "permission_denied" in marker:
        return ProviderError(provider, 403, "permission", "API access denied. Check key, project and permissions.")
    if status == 429 or "resource_exhausted" in marker or "rate_limit_error" in marker:
        return ProviderError(provider, 429, "rate_limit", "API rate or quota limit reached. Check provider limits.")
    if status == 404:
        return ProviderError(provider, 404, "model", "model unavailable. Select a listed model.")
    if status == 413:
        return ProviderError(provider, 413, "size", "request too large. Start a shorter chat.")
    if status in (408, 504):
        return ProviderError(provider, 504, "timeout", "request timed out. Try again.")
    if status in (503, 529) or "overloaded_error" in marker:
        return ProviderError(provider, 503, "overloaded", "service is busy. Try again later.")
    if status == 400:
        return ProviderError(provider, 400, "request", "request rejected. Check model and API setup.")
    return ProviderError(provider, 502, "upstream", "API unavailable or returned an invalid response.")


def _key(provider, value):
    if (not isinstance(value, str) or not 8 <= len(value) <= 512
            or not value.isascii() or any(ord(c) < 33 or ord(c) > 126 for c in value)):
        raise ProviderError(provider, 400, "key_format", "API key format invalid.")
    return value


def _decode_json(response, provider):
    try:
        body = response.read(MAX_UPSTREAM_BYTES + 1)
        if len(body) > MAX_UPSTREAM_BYTES:
            raise ValueError
        result = json.loads(body)
    except (ValueError, OSError, UnicodeError, http.client.HTTPException):
        raise _error(provider, 502) from None
    if not isinstance(result, dict):
        raise _error(provider, 502)
    return result


def _http(provider, key, url, payload=None):
    expected = GOOGLE + "/" if provider == "gemini" else ANTHROPIC + "/"
    if provider not in NAMES or not url.startswith(expected):
        raise _error(provider, 502)
    headers = {"Accept": "application/json, text/event-stream"}
    if provider == "gemini":
        headers["x-goog-api-key"] = key
    else:
        headers.update({"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION})
    if payload is not None:
        headers["Content-Type"] = "application/json"
    try:
        request = Request(url, data=None if payload is None else
                          json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=headers)
        return build_opener(NoRedirect).open(request, timeout=40 if payload is not None else 8)
    except HTTPError as error:
        try:
            raw = error.read(32768)
            doc = json.loads(raw)
        except (OSError, UnicodeError, ValueError):
            doc = {}
        finally:
            error.close()
        raise _error(provider, error.code, doc) from None
    except (TimeoutError, URLError, OSError, ValueError, http.client.HTTPException):
        raise ProviderError(provider, 503, "connection", "API connection failed. Check internet access.") from None


def _model_ids(provider, key, request):
    result, seen = [], set()
    token = None
    for _ in range(3):
        if provider == "gemini":
            query = {"pageSize": 100}
            if token:
                query["pageToken"] = token
            url = GOOGLE + "/models?" + urlencode(query)
        else:
            query = {"limit": 100}
            if token:
                query["after_id"] = token
            url = ANTHROPIC + "/models?" + urlencode(query)
        with request(provider, key, url) as response:
            doc = _decode_json(response, provider)
        rows = doc.get("models" if provider == "gemini" else "data", [])
        if not isinstance(rows, list):
            raise _error(provider, 502)
        for item in rows:
            if not isinstance(item, dict):
                continue
            if provider == "gemini":
                name = item.get("name", "")
                if not isinstance(name, str) or not name.startswith("models/"):
                    continue
                model = name.removeprefix("models/")
                methods = item.get("supportedGenerationMethods", [])
                if not isinstance(methods, list) or "generateContent" not in methods:
                    continue
                # The gateway handles text only, so omit specialty playback,
                # image, voice, embedding and native-live models.
                lower = model.lower()
                if (not lower.startswith("gemini-")
                        or any(part in lower for part in ("-image", "-tts", "-audio", "-live", "embedding", "robotics"))):
                    continue
                label = item.get("displayName", model)
            else:
                model = item.get("id", "")
                if (not isinstance(model, str) or not model.startswith("claude-")
                        or item.get("lifecycle") == "retired"):
                    continue
                label = item.get("display_name", model)
            if not MODEL_ID.fullmatch(model) or model in seen:
                continue
            seen.add(model)
            label = label if isinstance(label, str) and len(label) < 128 and label.isprintable() else model
            result.append({"id": model, "display_name": label})
        next_token = doc.get("nextPageToken") if provider == "gemini" else (doc.get("last_id") if doc.get("has_more") is True else None)
        if not isinstance(next_token, str) or not next_token or len(next_token) > 1024 or next_token == token:
            break
        token = next_token
    # Prefer quick/less expensive model families when the user leaves the
    # selection automatic. Actual pricing is controlled by their provider.
    def preference(item):
        value = item["id"].lower()
        terms = ("flash-lite", "flash", "helium") if provider == "gemini" else ("haiku", "sonnet")
        return next((i for i, term in enumerate(terms) if term in value), len(terms))
    result.sort(key=preference)
    if not result:
        raise ProviderError(provider, 404, "model", "no compatible text model found for this key.")
    return result[:MAX_MODELS]


def _validate_chat(provider, body):
    if not isinstance(body, dict):
        raise _error(provider, 400)
    # Refuse settings that imply we would execute tools, open arbitrary model
    # routes, transfer images, or override the bounded inference budget.
    if set(body).difference({"model", "messages", "stream", "max_tokens", "boer_connection_id", "boer_voice_mode"}):
        raise ProviderError(provider, 400, "unsupported", "chat supports text only; tools and extra options are unavailable.")
    try:instructions_for_voice(APP_IDENTITY,body)
    except ValueError:raise _error(provider,400) from None
    messages = body.get("messages")
    if not isinstance(messages, list) or not 1 <= len(messages) <= 11:
        raise _error(provider, 400)
    result, count = [], 0
    for item in messages:
        if (not isinstance(item, dict) or set(item) != {"role", "content"}
                or item.get("role") not in ("user", "assistant")):
            raise _error(provider, 400)
        content = item.get("content")
        if not isinstance(content, str):
            raise ProviderError(provider, 400, "text_only", "uses text only; choose a reviewed local vision model for images.")
        try:
            count += len(content.encode("utf-8"))
        except UnicodeError:
            raise _error(provider, 400) from None
        if count > MAX_INPUT_BYTES:
            raise _error(provider, 413)
        if not content.strip():
            raise _error(provider, 400)
        result.append({"role": item["role"], "content": content})
    if result[0]["role"] != "user" or result[-1]["role"] != "user":
        raise _error(provider, 400)
    model = body.get("model", "")
    if not isinstance(model, str) or (model and not MODEL_ID.fullmatch(model)):
        raise _error(provider, 400)
    requested_limit = body.get("max_tokens", MAX_OUTPUT_TOKENS)
    if type(requested_limit) is not int or requested_limit < 1:
        raise _error(provider, 400)
    if body.get("stream", True) is not True:
        # The device always requests SSE.
        raise ProviderError(provider, 400, "stream_required", "requires the Buddy streaming chat mode.")
    tag = body.get("boer_connection_id")
    if not isinstance(tag, str) or not re.fullmatch(r"[0-9a-f]{32}", tag):
        raise ProviderError(provider, 409, "account_changed", "connection changed. Refresh your model list.")
    return model, result, min(requested_limit, MAX_OUTPUT_TOKENS), tag


def _event_documents(provider, response):
    """Read bounded SSE events, preserving UTF-8 and multi-line event data."""
    fields, amount, event_bytes = [], 0, 0
    deadline = time.monotonic() + 90
    while True:
        if time.monotonic() > deadline:
            raise _error(provider, 504)
        try:
            line = response.readline(MAX_EVENT_BYTES + 1)
        except (OSError, ValueError, TimeoutError, http.client.HTTPException):
            raise ProviderError(provider, 502, "interrupted", "reply interrupted. Try again.") from None
        if not line:
            return
        amount += len(line)
        if amount > MAX_UPSTREAM_BYTES or len(line) > MAX_EVENT_BYTES:
            raise _error(provider, 502)
        line = line.rstrip(b"\r\n")
        if not line:
            if fields:
                try:
                    doc = json.loads(b"\n".join(fields))
                except (ValueError, UnicodeError):
                    raise _error(provider, 502) from None
                if not isinstance(doc, dict):
                    raise _error(provider, 502)
                yield doc
            fields, event_bytes = [], 0
        elif line.startswith(b"data:"):
            field = line[5:].lstrip(b" ")
            event_bytes += len(field)
            if event_bytes > MAX_EVENT_BYTES:
                raise _error(provider, 502)
            fields.append(field)


def _sse(doc):
    return b"data: " + json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n\n"


def _reply_stream(provider, response):
    total, finished, seen_text = 0, False, False

    def content_frames(text):
        nonlocal total, seen_text
        if not isinstance(text, str):
            return
        try:
            size = len(text.encode("utf-8"))
        except UnicodeError:
            raise _error(provider, 502) from None
        if total + size > MAX_REPLY_BYTES:
            raise ProviderError(provider, 413, "size", "reply too long for Buddy. Ask for a shorter answer.")
        total += size
        if text:
            seen_text = True
            # Small events fit the ESP32 transport even if an upstream sends a large delta.
            for i in range(0, len(text), 256):
                yield _sse({"choices": [{"index": 0, "delta": {"content": text[i:i + 256]}}]})

    for doc in _event_documents(provider, response):
        if "error" in doc:
            err = doc.get("error")
            if isinstance(err, dict):
                kind = err.get("type", "")
                status = err.get("code", {"overloaded_error": 529, "rate_limit_error": 429,
                                         "authentication_error": 401, "permission_error": 403,
                                         "invalid_request_error": 400}.get(kind, 502))
                if type(status) is not int:
                    status = 502
                raise _error(provider, status, doc)
            raise _error(provider, 502)
        if provider == "gemini":
            feedback = doc.get("promptFeedback", {})
            if isinstance(feedback, dict) and feedback.get("blockReason") not in (None, "", "BLOCK_REASON_UNSPECIFIED"):
                raise ProviderError(provider, 400, "blocked", "declined this prompt. No text reply was returned.")
            candidates = doc.get("candidates", [])
            if not isinstance(candidates, list):
                raise _error(provider, 502)
            for candidate in candidates[:1]:
                if not isinstance(candidate, dict):
                    raise _error(provider, 502)
                content = candidate.get("content", {})
                parts = content.get("parts", []) if isinstance(content, dict) else []
                if not isinstance(parts, list):
                    raise _error(provider, 502)
                for part in parts:
                    if isinstance(part, dict) and not part.get("thought"):
                        yield from content_frames(part.get("text"))
                reason = candidate.get("finishReason")
                if reason and reason != "FINISH_REASON_UNSPECIFIED":
                    if reason not in ("STOP", "MAX_TOKENS"):
                        raise ProviderError(provider, 400, "blocked", "could not complete a text reply.")
                    finished = True
                    if reason == "MAX_TOKENS":
                        raise ProviderError(provider, 413, "size", "reached its reply limit. Ask for a shorter answer.")
            if finished:
                break
        else:
            kind = doc.get("type")
            if kind == "content_block_start":
                block = doc.get("content_block", {})
                if isinstance(block, dict) and block.get("type") == "text":
                    yield from content_frames(block.get("text"))
            elif kind == "content_block_delta":
                delta = doc.get("delta", {})
                if isinstance(delta, dict) and delta.get("type") == "text_delta":
                    yield from content_frames(delta.get("text"))
            elif kind == "message_delta":
                delta = doc.get("delta", {})
                if isinstance(delta, dict):
                    reason = delta.get("stop_reason")
                    if reason == "max_tokens":
                        raise ProviderError(provider, 413, "size", "reached its reply limit. Ask for a shorter answer.")
                    if reason in ("refusal", "tool_use", "pause_turn"):
                        raise ProviderError(provider, 400, "blocked", "could not complete a text reply.")
            elif kind == "message_stop":
                finished = True
                break
    if not finished or not seen_text:
        raise ProviderError(provider, 502, "incomplete", "returned an empty or incomplete reply.")
    yield b"data: [DONE]\n\n"


class AIProviderBridge:
    routes = {(method, "/" + provider + "/v1/" + path)
              for provider in NAMES
              for method, path in (("GET", "models"), ("POST", "chat/completions"))}

    def __init__(self, store_factory=ProtectedStore, request=_http):
        self._store_factory = store_factory
        self._request = request
        self._cache = {}
        self._lock = threading.Lock()
        self._busy = {provider: threading.Lock() for provider in NAMES}

    def _store(self, provider):
        if provider not in NAMES:
            raise ProviderError(provider, 400, "provider", "provider is not supported.")
        return self._store_factory(provider)

    def _load(self, provider):
        try:
            config = self._store(provider).load()
        except (OSError, RuntimeError, ValueError):
            raise ProviderError(provider, 503, "storage", "cannot open secure settings. Reconnect in BOER PC.") from None
        key = config.get("api_key") if isinstance(config, dict) else None
        if not key:
            raise ProviderError(provider, 401, "setup", "API key not configured. Connect in BOER PC.")
        tag = config.get("connection_id", "")
        if not isinstance(tag, str) or not re.fullmatch(r"[0-9a-f]{32}", tag):
            raise ProviderError(provider, 401, "setup", "API settings need updating. Reconnect in BOER PC.")
        return _key(provider, key), tag

    def _models(self, provider, key, refresh=False):
        fingerprint = hashlib.sha256(key.encode()).digest()
        # Never hold this lock across calls to tray status, but serialize catalog
        # refreshes for one instance to avoid background-poll request bursts.
        with self._lock:
            cached = self._cache.get(provider)
            if (not refresh and cached and cached["key"] == fingerprint
                    and cached["expires"] > time.monotonic()):
                if "error" in cached:
                    raise cached["error"]
                return cached["models"]
            try:
                models = _model_ids(provider, key, self._request)
            except ProviderError as error:
                self._cache[provider] = {"key": fingerprint, "expires": time.monotonic() + 30, "error": error}
                raise
            self._cache[provider] = {"key": fingerprint,
                                     "expires": time.monotonic() + CACHE_SECONDS,
                                     "models": models}
            return models

    def configure(self, provider, api_key):
        key = _key(provider, api_key)
        store = self._store(provider)
        # Read-only catalog authentication test. No prompt, inference, or
        # chargeable completion on setup. A failed setup preserves previous key.
        models = self._models(provider, key, refresh=True)
        try:
            store.save({"api_key": key, "connection_id": secrets.token_hex(16)})
        except (OSError, RuntimeError, ValueError):
            raise ProviderError(provider, 503, "storage", "secure settings could not be saved.") from None
        return {"configured": True, "provider": provider,
                "status": NAMES[provider] + " key verified; select a model in Buddy.",
                "models": len(models)}

    def status(self, provider):
        try:
            self._load(provider)
            return {"configured": True, "provider": provider,
                    "status": NAMES[provider] + " key saved. Open Buddy to chat."}
        except ProviderError as error:
            return {"configured": False, "provider": provider, "status": error.message}

    def forget(self, provider):
        try:
            self._store(provider).clear()
        except (OSError, RuntimeError, ValueError):
            raise ProviderError(provider, 503, "storage", "secure settings could not be removed.") from None
        with self._lock:
            self._cache.pop(provider, None)
        return self.status(provider)

    def forward(self, client, body):
        """HTTP/serial shim endpoint; assumes PC handler already authenticated."""
        route = (client.command, client.path)
        if route not in self.routes:
            return client.answer(404, {})
        provider = client.path.split("/")[1]
        try:
            if client.command == "GET":
                key, tag = self._load(provider)
                models = self._models(provider, key)
                return client.answer(200, {"object": "list", "data": models, "boer_connection_id": tag})
            return self._chat(client, provider, body)
        except ProviderError as error:
            return client.answer(error.status, error.document())

    def _chat(self, client, provider, body):
        model, messages, max_tokens, expected = _validate_chat(provider, body)
        system = instructions_for_voice(APP_IDENTITY,body)
        key, tag = self._load(provider)
        if not hmac.compare_digest(expected, tag):
            raise ProviderError(provider, 409, "account_changed", "connection changed. Refresh your model list.")
        available = self._models(provider, key)
        if not model:
            model = available[0]["id"]
        elif not any(item["id"] == model for item in available):
            raise ProviderError(provider, 404, "model", "model unavailable. Select a listed model.")
        if not self._busy[provider].acquire(blocking=False):
            raise ProviderError(provider, 429, "busy", "is already answering. Wait for the current reply.")
        try:
            if provider == "gemini":
                contents = [{"role": "user" if m["role"] == "user" else "model",
                             "parts": [{"text": m["content"]}]} for m in messages]
                payload = {"contents": contents, "systemInstruction": {"parts": [{"text": system}]}, "generationConfig": {
                    "maxOutputTokens": max_tokens, "candidateCount": 1}}
                url = GOOGLE + "/models/" + model + ":streamGenerateContent?alt=sse"
            else:
                payload = {"model": model, "messages": messages, "system": system,
                           "max_tokens": max_tokens, "stream": True}
                url = ANTHROPIC + "/messages"
            with self._request(provider, key, url, payload) as response:
                if response.headers.get_content_type() != "text/event-stream":
                    raise _error(provider, 502)
                client.protocol_version = "HTTP/1.1"
                client.close_connection = True
                client.send_response(200)
                client.send_header("Content-Type", "text/event-stream")
                client.send_header("Cache-Control", "no-store")
                client.send_header("Transfer-Encoding", "chunked")
                client.send_header("Connection", "close")
                client.end_headers()
                try:
                    def write(chunk):
                        client.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                        client.wfile.flush()
                    try:
                        for frame in _reply_stream(provider, response):
                            write(frame)
                    except ProviderError as error:
                        write(_sse(error.document()))
                    client.wfile.write(b"0\r\n\r\n")
                    client.wfile.flush()
                except (OSError, ValueError):
                    # A disconnected screen terminates the upstream stream and
                    # cannot trigger another potentially billable request.
                    pass
        finally:
            self._busy[provider].release()
