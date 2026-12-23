"""Optional fixed-destination relay for a panel on an isolated network."""

import json
import os
from urllib.request import Request, build_opener
from urllib.parse import urlsplit
from urllib.error import HTTPError
from audio import NoRedirect
from buddy_identity import APP_IDENTITY, VOICE_STYLE, instructions_for_voice


class Bridge:
    routes = {("GET", "/v1/models"), ("POST", "/v1/chat/completions")}

    def __init__(self, base):
        url = urlsplit(base)
        if (
            url.scheme not in ("http", "https")
            or not url.hostname
            or url.username is not None
            or url.password is not None
            or url.query
            or url.fragment
        ):
            raise ValueError("Expected a fixed API base without credentials")
        self.base = base.rstrip("/")
        self.token = os.getenv("BOER_BRIDGE_KEY", "")
        if (
            self.token
            and url.scheme != "https"
            and url.hostname not in ("localhost", "127.0.0.1", "::1")
        ):
            raise ValueError("Keys require a loopback or HTTPS upstream")

    def forward(self, client, body):
        if (client.command, client.path) not in self.routes:
            return client.answer(404, {})
        data = None
        if client.command == "POST":
            try:system = instructions_for_voice(APP_IDENTITY,body)
            except ValueError:return client.answer(400,{})
            messages = body.get("messages")
            if not isinstance(messages, list):
                return client.answer(400, {})
            # Direct custom clients may send the same fixed app identity. Never
            # accept arbitrary caller-controlled system/developer instructions.
            if messages and messages[0] == {"role": "system", "content": APP_IDENTITY+VOICE_STYLE}:
                system=APP_IDENTITY+VOICE_STYLE;messages=messages[1:]
            elif messages and messages[0] == {"role": "system", "content": APP_IDENTITY}:
                messages = messages[1:]
            if not 1 <= len(messages) <= 11:
                return client.answer(400, {})
            cleaned = [{"role": "system", "content": system}]
            for m in messages:
                if (
                    not isinstance(m, dict)
                    or m.get("role") not in ("user", "assistant")
                    or not isinstance(m.get("content"), str)
                ):
                    return client.answer(400, {})
                cleaned.append({"role": m["role"], "content": m["content"]})
            payload = {"messages": cleaned, "stream": True}
            if isinstance(body.get("model"), str):
                payload["model"] = body["model"]
            data = json.dumps(payload, ensure_ascii=False).encode()
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        request = Request(self.base + client.path[3:], data=data, headers=headers)
        try:
            response = build_opener(NoRedirect).open(request, timeout=40 if data else 4)
        except HTTPError as error:
            error.close()
            return client.answer(error.code, {})
        # Chunked replies keep the S3 client responsive even if the model is slow.
        with response:
            client.protocol_version = "HTTP/1.1"
            client.close_connection = True
            client.send_response(200)
            content = response.headers.get_content_type()
            client.send_header(
                "Content-Type",
                (
                    "text/event-stream"
                    if content == "text/event-stream"
                    else "application/json"
                ),
            )
            client.send_header("Cache-Control", "no-store")
            client.send_header("Transfer-Encoding", "chunked")
            client.send_header("Connection", "close")
            client.end_headers()
            try:
                while chunk := response.read1(2048):
                    client.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                    client.wfile.flush()
                client.wfile.write(b"0\r\n\r\n")
            except (OSError, ValueError):
                # A partial upstream reply must remain visibly incomplete.
                return
