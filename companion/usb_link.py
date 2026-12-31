"""Bounded wired CrowPanel link. It exposes only fixed BOER companion routes."""

from __future__ import annotations

import json
import re
import threading
import time

BAUD = 460800
MAX_LINE = 192
MAX_REQUEST = 65536
MAX_FRAME = 2048
MAX_JSON = 65536
MAX_ARTWORK = 220 * 220 * 2
MAX_PREVIEW = 54560
MAX_ERROR = 4096
HELLO = re.compile(rb"BUSB1 HELLO CROW5 ([0-9a-f]{16})")
REQUEST = re.compile(rb"BUSB1 REQ ([0-9a-f]{16}) ([0-9]{1,10}) ([GP]) ([a-z0-9_/-]{1,110}) ([0-9]{1,5})")
GET_ROUTES = frozenset((
    "/status", "/pc/status", "/media/status", "/avatar/skin", "/voice/status", "/voice/preferences", "/voice/wake", "/deck/layout", "/screen/status",
    "/v1/models", "/gemini/v1/models", "/claude/v1/models",
))
POST_ROUTES = frozenset((
    "/media/toggle", "/media/next", "/media/previous", "/media/source",
    "/media/volume", "/media/louder", "/media/quieter", "/media/calculator", "/media/notepad",
    "/media/obs_open", "/media/obs_start_stream", "/media/obs_stop_stream",
    "/media/obs_start_record", "/media/obs_stop_record",
    "/voice/start", "/voice/stop", "/voice/speak", "/voice/preferences", "/voice/wake", "/weather/current",
    "/focus/chime", "/deck/launch",
    "/v1/chat/completions", "/gemini/v1/chat/completions", "/claude/v1/chat/completions",
    "/pc/awareness", "/screen/capture", "/screen/ask", "/screen/discard",
    "/room/editor/start", "/room/editor/pending",
))
ARTWORK = re.compile(r"/media/artwork/[0-9a-f]{64}")
PREVIEW = re.compile(r"/screen/preview/[0-9a-f]{32}")

# Typical USB-UART bridges. Discovery only listens and never sends commands to
# a port until the BOER firmware's precise HELLO marker is received.
UART_IDS = frozenset({
    (0x1A86, 0x7523), (0x1A86, 0x5523), (0x1A86, 0x55D4), (0x1A86, 0x55D3),
    (0x10C4, 0xEA60), (0x10C4, 0xEA70),
    (0x0403, 0x6001), (0x0403, 0x6015),
    (0x067B, 0x2303),
})


def allowed(method: str, path: str) -> bool:
    if method == "POST":
        return path in POST_ROUTES
    if method == "GET":
        return path in GET_ROUTES or bool(ARTWORK.fullmatch(path) or PREVIEW.fullmatch(path))
    return False


def reply_limit(path: str) -> int:
    if path=="/avatar/skin":
        return 7+24+64*64*4
    if ARTWORK.fullmatch(path):
        return MAX_ARTWORK
    if PREVIEW.fullmatch(path):
        return MAX_PREVIEW
    return MAX_JSON


def write_all(port, data: bytes):
    if port.write(data) != len(data):
        raise OSError("Partial USB write")


class Reader:
    """Bound serial read-ahead; preserve binary body bytes after the newline."""

    def __init__(self, port, stop):
        self.port = port
        self.stop = stop
        self.buffer = bytearray()
        self.discard = False

    def fill(self, deadline):
        if self.stop.is_set() or time.monotonic() >= deadline:
            return False
        waiting = int(getattr(self.port, "in_waiting", 0))
        data = self.port.read(max(1, min(waiting, 4096)))
        if data:
            self.buffer.extend(data)
        return True

    def line(self, deadline):
        while not self.stop.is_set() and time.monotonic() < deadline:
            newline = self.buffer.find(b"\n")
            if newline >= 0:
                data = bytes(self.buffer[:newline]).rstrip(b"\r")
                del self.buffer[:newline + 1]
                if self.discard or len(data) > MAX_LINE:
                    self.discard = False
                    continue
                return data
            if len(self.buffer) > MAX_LINE:
                self.buffer.clear()
                self.discard = True
            if not self.fill(deadline):
                break
        return None

    def exact(self, count, deadline):
        if not 0 <= count <= MAX_REQUEST:
            raise ValueError("Invalid USB body length")
        result = bytearray()
        while count > 0:
            if self.stop.is_set() or time.monotonic() >= deadline:
                raise TimeoutError("USB body timeout")
            if not self.buffer and not self.fill(deadline):
                raise TimeoutError("USB body timeout")
            take = min(count, len(self.buffer))
            if take:
                result.extend(self.buffer[:take])
                del self.buffer[:take]
                count -= take
        return bytes(result)


class Responder:
    def __init__(self, port, nonce: bytes, request_id: int, path: str):
        self.port = port
        self.token = nonce + b" " + str(request_id).encode("ascii")
        self.limit = reply_limit(path)
        self.total = 0
        self.started = False
        self.finished = False

    def head(self, code: int):
        if self.started or not 100 <= code <= 599:
            raise ValueError("Invalid USB response header")
        if code != 200:
            self.limit = MAX_ERROR
        write_all(self.port, b"BUSB1 HEAD " + self.token + b" " + str(code).encode() + b"\n")
        self.started = True

    def data(self, data: bytes):
        if not self.started or self.finished or self.total + len(data) > self.limit:
            raise ValueError("USB reply exceeds its bounded size")
        self.total += len(data)
        for offset in range(0, len(data), MAX_FRAME):
            block = data[offset:offset + MAX_FRAME]
            write_all(self.port, b"BUSB1 DATA " + self.token + b" " + str(len(block)).encode() + b"\n" + block)

    def end(self):
        if not self.started or self.finished:
            raise ValueError("Invalid USB response completion")
        write_all(self.port, b"BUSB1 END " + self.token + b"\n")
        self.finished = True

    def fail(self, status=502):
        if not self.finished:
            write_all(self.port, b"BUSB1 FAIL " + self.token + b" " + str(status).encode() + b"\n")
            self.finished = True

    def answer(self, code, value):
        raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()
        if len(raw) > (self.limit if code == 200 else MAX_ERROR):
            code, raw = 413, b'{"error":"PC reply too large"}'
        self.head(code)
        self.data(raw)
        self.end()


class BridgeClient:
    """Adaptor for the shared, fixed-destination HTTP bridge.

    Bridge.forward writes standard HTTP chunks. Decode them here; their body
    (JSON or SSE) is then streamed in USB DATA frames. No HTTP headers are
    forwarded to the hardware and no user-selected upstream can be chosen.
    """
    protocol_version = "HTTP/1.1"
    close_connection = True

    def __init__(self, response, command, path):
        self.response = response
        self.command = command
        self.path = path
        self.wfile = self
        self.chunked = False
        self.chunk_size = None
        self.chunk_done = False
        self.buffer = bytearray()

    def answer(self, code, value):
        self.response.answer(code, value)

    def send_response(self, code):
        self.response.head(code)

    def send_header(self, header, value):
        if header.lower() == "transfer-encoding":
            if value.lower() != "chunked":
                raise ValueError("Unsupported relay encoding")
            self.chunked = True

    def end_headers(self):
        pass

    def flush(self):
        pass

    def write(self, data):
        if not self.chunked:
            self.response.data(data)
            return len(data)
        # Bridge.forward normally writes one 2 KB chunk at a time. This parser
        # also accepts arbitrary fragmentation while bounding read-ahead.
        if len(self.buffer) + len(data) > MAX_JSON + 128:
            raise ValueError("Relay chunk too large")
        self.buffer.extend(data)
        while not self.chunk_done:
            if self.chunk_size is None:
                end = self.buffer.find(b"\r\n")
                if end < 0:
                    if len(self.buffer) > 10:
                        raise ValueError("Invalid relay chunk header")
                    break
                header = bytes(self.buffer[:end])
                if not re.fullmatch(rb"[0-9a-fA-F]{1,8}", header):
                    raise ValueError("Invalid relay chunk length")
                del self.buffer[:end + 2]
                self.chunk_size = int(header, 16)
                if self.chunk_size > self.response.limit:
                    raise ValueError("Relay chunk exceeds reply limit")
            count = self.chunk_size
            if len(self.buffer) < count + 2:
                break
            if self.buffer[count:count + 2] != b"\r\n":
                raise ValueError("Invalid relay chunk trailer")
            if count == 0:
                self.chunk_done = True
            else:
                self.response.data(bytes(self.buffer[:count]))
            del self.buffer[:count + 2]
            self.chunk_size = None
        return len(data)

    def finish(self):
        if self.response.finished:
            return
        if not self.response.started or (self.chunked and not self.chunk_done):
            self.response.fail()
        else:
            self.response.end()


class ProtocolSession:
    """One connection; repeated/stale transaction IDs never execute twice."""

    def __init__(self, service, port, reader):
        self.service = service
        self.port = port
        self.reader = reader
        self.nonce = None
        self.last_id = None

    def hello(self, nonce):
        if nonce != self.nonce:
            self.nonce = nonce
            self.last_id = None
        epoch = str(int(time.time())).encode("ascii")
        write_all(self.port, b"BUSB1 READY " + nonce + b" " + epoch + b"\n")

    def process(self, line):
        marker = HELLO.fullmatch(line)
        if marker:
            self.hello(marker.group(1))
            return True
        msg = REQUEST.fullmatch(line)
        if not msg:
            return False
        nonce, request_id, method, path, size = msg.groups()
        request_id, size = int(request_id), int(size)
        method = "POST" if method == b"P" else "GET"
        path = path.decode("ascii")
        if size > MAX_REQUEST:
            # Never allocate or drain an unbounded amount of malformed serial data.
            raise ValueError("Oversized USB request")
        raw = self.reader.exact(size, time.monotonic() + 8)
        if nonce != self.nonce or not 1 <= request_id <= 0xFFFFFFFF:
            return False
        response = Responder(self.port, nonce, request_id, path)
        if self.last_id is not None:
            distance = (request_id - self.last_id) & 0xFFFFFFFF
            if not 0 < distance < 0x80000000:
                response.answer(409, {"error": "Stale USB request"})
                return True
        self.last_id = request_id
        if not allowed(method, path):
            response.answer(404, {"error": "Unavailable USB route"})
            return True
        try:
            if method == "POST":
                if not raw:
                    raise ValueError("Missing JSON request body")
                body = json.loads(raw)
                if not isinstance(body, dict):
                    raise ValueError("Invalid JSON")
            elif raw:
                raise ValueError("GET requests cannot contain a body")
            else:
                body = {}
        except (ValueError, UnicodeError, RecursionError):
            response.answer(400, {"error": "Invalid USB request"})
            return True
        try:
            for bridge in (getattr(self.service, "ai_providers", None), getattr(self.service, "bridge", None)):
                if bridge and (method, path) in bridge.routes:
                    client = BridgeClient(response, method, path)
                    bridge.forward(client, body)
                    client.finish()
                    return True
            screen = getattr(self.service, "screen", None)
            if screen and path.startswith("/screen/"):
                result = screen.handle(method, path, body)
                if result is not None:
                    code, value = result
                    response.answer(code, value)
                    return True
            result = self.service.handle(method, path, body)
            response.answer(200, result)
        except KeyError:
            if response.started:
                response.fail()
            else:
                response.answer(404, {"error": "Unavailable PC route"})
        except Exception as error:
            if response.started:
                response.fail()
            else:
                # Reuse the local audio error for actionable hold-to-talk feedback,
                # but do not expose file paths, credentials or arbitrary exception text.
                from audio import AudioError
                message = str(error)[:160] if isinstance(error, AudioError) else "Check PC companion setup"
                response.answer(503, {"error": message})
        return True


class USBLink:
    """Lightweight background worker; no HTTP listener, display capture or shell."""

    def __init__(self, service, port="auto"):
        self.service = service
        self.selection = port
        self._connected = False
        self._status = "USB disabled" if str(port).lower() == "off" else "Searching for CrowPanel"
        self._stop = threading.Event()
        self._worker = None
        self._port = None

    @property
    def connected(self):
        return self._connected

    @property
    def status(self):
        return self._status

    def start(self):
        if str(self.selection).lower() == "off" or self._worker:
            return
        self._stop.clear()
        self._worker = threading.Thread(target=self._run, name="BoerCrowPanelUSB", daemon=True)
        self._worker.start()

    def stop(self):
        self._stop.set()
        port = self._port
        if port is not None:
            try:
                port.close()
            except OSError:
                pass
        if self._worker and self._worker is not threading.current_thread():
            self._worker.join(2)
        self._worker = None
        self._connected = False
        self._status = "USB stopped"

    def _candidate_ports(self, list_ports):
        if str(self.selection).lower() != "auto":
            return [self.selection]
        return sorted({p.device for p in list_ports.comports() if (p.vid, p.pid) in UART_IDS})

    def _open(self, serial, name):
        port = serial.Serial(port=None, baudrate=BAUD, timeout=.2, write_timeout=2, xonxoff=False, rtscts=False, dsrdtr=False)
        # Do not deliberately toggle boot/flash wiring.
        port.dtr = False
        port.rts = False
        port.port = name
        port.open()
        return port

    def _run(self):
        try:
            import serial
            from serial.tools import list_ports
        except ImportError:
            self._status = "USB driver package missing"
            return
        while not self._stop.is_set():
            try:
                candidates = self._candidate_ports(list_ports)
            except (OSError, ValueError):
                candidates = []
            self._status = "Searching for CrowPanel" if candidates else "No known USB-UART adapter detected"
            for name in candidates:
                if self._stop.is_set():
                    break
                try:
                    with self._open(serial, name) as port:
                        self._port = port
                        reader = Reader(port, self._stop)
                        session = ProtocolSession(self.service, port, reader)
                        # Listen-only probe to avoid sending data to non-Buddy serial devices.
                        deadline = time.monotonic() + 3.5
                        while not self._stop.is_set() and time.monotonic() < deadline:
                            line = reader.line(deadline)
                            match = HELLO.fullmatch(line or b"")
                            if match:
                                session.hello(match.group(1))
                                self._connected = True
                                self._status = "USB " + str(name) + " linked"
                                break
                        if not self._connected:
                            continue
                        last_seen = time.monotonic()
                        while not self._stop.is_set() and time.monotonic() - last_seen < 8:
                            line = reader.line(time.monotonic() + .3)
                            if line is not None and session.process(line):
                                last_seen = time.monotonic()
                except (OSError, ValueError, TimeoutError):
                    # Disconnect, busy COM port (e.g. a firmware uploader), or bad
                    # frame. A fresh HELLO starts a different session.
                    pass
                finally:
                    if self._connected:
                        self._status = "USB disconnected; retrying"
                    self._connected = False
                    self._port = None
            self._stop.wait(2.0)
        self._connected = False
