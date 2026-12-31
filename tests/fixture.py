"""Loopback-only OpenAI protocol fixture. Never contacts an inference server."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import time
import threading
import subprocess


class Handler(BaseHTTPRequestHandler):
    def send_json(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/v1/models":
            self.send_json({}, 404)
        elif self.server.fail:
            self.server.fail = False
            self.send_json({}, 503)
        else:
            self.send_json({"data": [{"id": "fixture"}, {"id": "second-model"}]})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/pc/awareness":
            if data == {"intent": "media"}:
                self.send_json({"answer": "Currently playing: Fixture track."})
            else:
                self.send_json({}, 400)
            return
        if (
            self.path != "/v1/chat/completions"
            or data.get("stream") is not True
            or data.get("model") != "fixture"
        ):
            self.send_json({}, 400)
            return
        messages = data.get("messages", [])
        if not messages or messages[0].get("role") != "system" or "Jesse Bohmer" not in messages[0].get("content", "") or "never claim Jesse created" not in messages[0].get("content", ""):
            self.send_json({}, 400)
            return
        question = messages[-1]["content"]
        if question == "again":
            ok = messages[1:-1] == [
                {"role": "user", "content": "hello"},
                {"role": "assistant", "content": "Good day"},
            ]
            self.send_json(
                {
                    "choices": [
                        {
                            "message": {
                                "content": "History OK" if ok else "Wrong history"
                            }
                        }
                    ]
                }
            )
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(
            b': keepalive\n\ndata: {"choices":[{"delta":{"role":"assistant"}}]}\n\n'
        )
        for phrase in ("Good ", "day"):
            payload = (
                "data: "
                + json.dumps({"choices": [{"delta": {"content": phrase}}]})
                + "\r\n\r\n"
            )
            for i in range(0, len(payload), 7):
                self.wfile.write(payload[i : i + 7].encode())
                self.wfile.flush()
            time.sleep(0.24)
        if question != "truncate":
            self.wfile.write(b"data: [DONE]\n\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--test", help="path to headless binary")
    p.add_argument("--port", type=int, default=1234)
    args = p.parse_args()
    with ThreadingHTTPServer(
        ("127.0.0.1", 0 if args.test else args.port), Handler
    ) as server:
        server.fail = bool(args.test)
        if not args.test:
            server.serve_forever()
        else:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            subprocess.run(
                [args.test, f"http://127.0.0.1:{server.server_port}/v1"],
                check=True,
                timeout=35,
            )
            server.shutdown()
