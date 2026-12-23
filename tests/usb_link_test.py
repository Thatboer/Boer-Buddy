"""Exercise the real PC serial dispatcher with split frames and binary payloads."""
import json
from pathlib import Path
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
from usb_link import (ProtocolSession, Reader, USBLink, allowed, MAX_FRAME, MAX_ARTWORK,
                      MAX_PREVIEW, UART_IDS)

NONCE = b"0123456789abcdef"


class FakePort:
    def __init__(self, incoming=b"", fragment=7):
        self.incoming = bytearray(incoming)
        self.out = bytearray()
        self.fragment = fragment

    @property
    def in_waiting(self):
        return len(self.incoming)

    def read(self, n):
        n = min(n, self.fragment)
        data = bytes(self.incoming[:n])
        del self.incoming[:n]
        return data

    def write(self, data):
        self.out.extend(data)
        return len(data)

    def append(self, data):
        self.incoming.extend(data)


class FakeService:
    def __init__(self):
        self.calls = []
        self.art = bytes(range(256)) * (MAX_ARTWORK // 256) + bytes(MAX_ARTWORK % 256)
        self.screen = FakeScreen()

    def handle(self, method, path, body):
        self.calls.append((method, path, body))
        if path.startswith("/media/artwork/"):
            return self.art
        return {"ok": True, "route": path}


class FakeScreen:
    def handle(self, method, path, body):
        if path.startswith("/screen/preview/"):
            return 200, bytes(range(256)) * (MAX_PREVIEW // 256) + bytes(MAX_PREVIEW % 256)
        if path == "/screen/ask":
            return 403, {"error": "Review preview first"}
        return 200, {"enabled": False}


def read_response(raw):
    """Decode PC frames without splitting arbitrary binary bodies."""
    inspected = []
    response = bytearray()
    while raw:
        line, _, raw = raw.partition(b"\n")
        parts = line.split()
        inspected.append(parts[:2])
        if parts[1] == b"DATA":
            size = int(parts[-1])
            assert 0 < size <= MAX_FRAME and len(raw) >= size
            response.extend(raw[:size])
            raw = raw[size:]
        elif parts[1] == b"HEAD":
            status = int(parts[-1])
    return status, bytes(response), inspected


class FakeBridge:
    routes = {("POST", "/claude/v1/chat/completions")}

    def forward(self, client, body):
        self.body = body
        client.send_response(200)
        client.send_header("Transfer-Encoding", "chunked")
        client.end_headers()
        # Intentionally split length, payload, and terminator across writes.
        for part in (b"3\r", b"\nabc", b"\r\n", b"3\r\ndef\r\n0", b"\r\n\r\n"):
            client.wfile.write(part)


class UsbTests(unittest.TestCase):
    def test_avatar_skin_route_is_read_only(self):
        self.assertTrue(allowed("GET","/avatar/skin"))
        self.assertFalse(allowed("POST","/avatar/skin"))
        self.assertFalse(allowed("GET","/avatar/skin/settings.json"))

    def test_voice_preferences_routes_are_exact(self):
        self.assertTrue(allowed("GET","/voice/preferences"))
        self.assertTrue(allowed("POST","/voice/preferences"))
        self.assertFalse(allowed("POST","/voice/preferences/custom"))
        self.assertFalse(allowed("DELETE","/voice/preferences"))

    def setUp(self):
        self.pc = FakePort()
        self.stop = threading.Event()
        self.reader = Reader(self.pc, self.stop)
        self.service = FakeService()
        self.session = ProtocolSession(self.service, self.pc, self.reader)

    def request(self, rid, route, body=None, nonce=NONCE):
        data = b"" if body is None else json.dumps(body).encode()
        method = "G" if body is None else "P"
        self.pc.append(b"BUSB1 REQ " + nonce + f" {rid} {method} {route} {len(data)}\n".encode() + data)
        line = self.reader.line(time.monotonic() + 1)
        self.assertTrue(self.session.process(line))
        raw = bytes(self.pc.out)
        self.pc.out.clear()
        return read_response(raw)

    def hello(self):
        self.pc.append(b"boot output\x00\x91\n" + b"BUSB1 HELLO CROW5 " + NONCE + b"\n")
        deadline = time.monotonic() + 1
        self.assertFalse(self.session.process(self.reader.line(deadline)))
        self.assertTrue(self.session.process(self.reader.line(deadline)))
        self.assertRegex(bytes(self.pc.out), rb"BUSB1 READY 0123456789abcdef [0-9]+\n")
        self.pc.out.clear()

    def test_status_split_header_and_guard(self):
        self.hello()
        status, body, frames = self.request(1, "/status")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["route"], "/status")
        self.assertEqual(frames[-1], [b"BUSB1", b"END"])
        self.assertEqual(self.service.calls, [("GET", "/status", {})])
        # Replaying a request cannot execute the action twice.
        status, _, _ = self.request(1, "/status")
        self.assertEqual(status, 409)
        self.assertEqual(len(self.service.calls), 1)

    def test_reject_unknown_route_and_bad_nonce(self):
        self.hello()
        status, _, _ = self.request(1, "/media/shell", {"cmd": "anything"})
        self.assertEqual(status, 404)
        self.assertEqual(self.service.calls, [])
        self.pc.append(b"BUSB1 REQ fedcba9876543210 2 G /status 0\n")
        self.assertFalse(self.session.process(self.reader.line(time.monotonic() + 1)))
        self.assertEqual(self.pc.out, b"")
        self.assertEqual(self.service.calls, [])

    def test_binary_artwork_and_reviewed_preview(self):
        self.hello()
        status, body, frames = self.request(1, "/media/artwork/" + "a" * 64)
        self.assertEqual(status, 200)
        self.assertEqual(body, self.service.art)
        self.assertGreater(len(frames), 45)
        status, preview, _ = self.request(2, "/screen/preview/" + "a" * 32)
        self.assertEqual(status, 200)
        self.assertEqual(len(preview), MAX_PREVIEW)
        status, body, _ = self.request(3, "/screen/ask", {"handle": "a" * 32, "question": "what?", "reviewed": False})
        self.assertEqual(status, 403)
        self.assertIn(b"Review", body)

    def test_fixed_provider_bridge_stream(self):
        self.hello()
        bridge = FakeBridge()
        self.service.ai_providers = bridge
        status, body, _ = self.request(1, "/claude/v1/chat/completions", {"messages": [{"role":"user","content":"hello"}]})
        self.assertEqual(status, 200)
        self.assertEqual(body, b"abcdef")
        self.assertEqual(self.service.calls, [])

    def test_wrong_method_and_untrusted_paths(self):
        for path in ("/deck/launch", "/screen/capture", "/v1/chat/completions"):
            self.assertFalse(allowed("GET", path))
        for path in ("/status", "/screen/status", "/media/artwork/" + "a" * 64):
            self.assertFalse(allowed("POST", path))
        for path in ("http://evil/", "/../../cmd", "/status?x=1", "/screen/preview/AA", "/media/obs_start_stream/"):
            self.assertFalse(allowed("GET", path))
            self.assertFalse(allowed("POST", path))

    def test_reader_discards_oversized_noise(self):
        self.pc.append(b"x" * 4000 + b"\n" + b"BUSB1 HELLO CROW5 " + NONCE + b"\n")
        self.assertEqual(self.reader.line(time.monotonic() + 1), b"BUSB1 HELLO CROW5 " + NONCE)

    def test_port_discovery_known_adapters_only(self):
        class Port:
            def __init__(self, device, vid, pid):
                self.device, self.vid, self.pid = device, vid, pid
        vid, pid = next(iter(UART_IDS))
        listing = type("Ports", (), {"comports": staticmethod(lambda: [
            Port("COM9", vid, pid), Port("COM2", 0xFFFF, 1), Port("COM3", vid, pid)])})
        self.assertEqual(USBLink(self.service)._candidate_ports(listing), ["COM3", "COM9"])
        self.assertEqual(USBLink(self.service, "COM2")._candidate_ports(listing), ["COM2"])


if __name__ == "__main__":
    unittest.main()
