"""Opt-in, scoped, one-shot room editor. No files written, no secret logging."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock, Thread, Timer
import hmac, json, re, secrets, time, webbrowser

PORT = 8766
LOCAL = f"http://127.0.0.1:{PORT}"
PUBLIC = "https://thatboer.github.io"
KEY = re.compile(r"[0-9a-f]{32}\Z")
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/studio.css": ("studio.css", "text/css; charset=utf-8"),
          "/studio.js": ("studio.js", "text/javascript; charset=utf-8"),
          "/room-art.js": ("room-art.js", "text/javascript; charset=utf-8")}
LIMIT = 8192
TTL = 600

def integer(x, lo, hi):
    return type(x) is int and lo <= x <= hi

def validate(layout):
    if type(layout) is not dict or not integer(layout.get("roomSchema"),1,2):
        raise ValueError("Room schema")
    schema=layout["roomSchema"]
    fields={"roomSchema","customRoom","roomSlot","rooms"}
    if schema==2:
        fields.add("roomWeather")
    if set(layout)!=fields or type(layout["customRoom"]) is not bool or not integer(layout["roomSlot"],0,2):
        raise ValueError("Room fields")
    if schema==2 and (type(layout["roomWeather"]) is not list or len(layout["roomWeather"])!=3 or not all(integer(w,0,5) for w in layout["roomWeather"])):
        raise ValueError("Room weather")
    rooms = layout["rooms"]
    if type(rooms) is not list or len(rooms) != 3:
        raise ValueError("Three layouts required")
    for room in rooms:
        if type(room) is not list or not 2 <= len(room) <= 12 or not integer(room[0],0,5) or not integer(room[1],0,5):
            raise ValueError("Invalid room")
        for obj in room[2:]:
            if type(obj) is not list or len(obj) != 5 or not integer(obj[0],0,9) or not integer(obj[3],0,7) or not integer(obj[4],0,2):
                raise ValueError("Invalid object")
            s = obj[4]
            if not integer(obj[1],24+8*s,375-8*s) or not integer(obj[2],30+10*s,138):
                raise ValueError("Invalid object position")
    return json.loads(json.dumps(layout))

def auth(supplied, expected):
    return type(supplied) is str and KEY.fullmatch(supplied) and bool(expected) and hmac.compare_digest(supplied, expected)

class RoomBridge:
    def __init__(self, *, open_browser=webbrowser.open, ttl=TTL):
        self.lock = RLock()
        self.open_browser = open_browser
        self.ttl = ttl
        self.server = self.timer = None
        self.browser_key = self.session = ""
        self.current = self.pending = None
        self.expiry = 0
    def start(self, body):
        layout = validate(body)
        # Close any previous session, so independent editor tabs cannot race.
        self.close()
        with self.lock:
            self.browser_key, self.session = secrets.token_hex(16), secrets.token_hex(16)
            self.current, self.pending = layout, None
            self.expiry = time.monotonic() + self.ttl
            try:
                self.server = ThreadingHTTPServer(("127.0.0.1", PORT), RoomHandler)
                self.server.daemon_threads = True
                self.server.room = self
            except OSError:
                self.browser_key = self.session = ""
                self.current = None
                raise
            Thread(target=self.server.serve_forever, kwargs={"poll_interval":0.1}, daemon=True).start()
            session = self.session
            self.timer = Timer(self.ttl, self.expire, args=(session,))
            self.timer.daemon = True
            self.timer.start()
            url = LOCAL + "/#" + self.browser_key
        try:
            opened = bool(self.open_browser(url))
        except Exception:
            opened = False
        return {"url":url, "session":session, "opened":opened}
    def expire(self, session):
        with self.lock:
            if session != self.session:
                return
            self.close()
    def close(self):
        with self.lock:
            server, timer = self.server, self.timer
            self.server = self.timer = None
            self.browser_key = self.session = ""
            self.current = self.pending = None
            self.expiry = 0
            if timer:
                timer.cancel()
        if server:
            # serve_forever only accepts; request threads are daemonized.
            server.shutdown()
            server.server_close()
    def poll(self, body):
        with self.lock:
            if type(body) is not dict or set(body) != {"session"} or not auth(body["session"],self.session) or time.monotonic() >= self.expiry:
                raise KeyError("Invalid room session")
            if self.pending is None:
                return {"pending":False}
            layout = self.pending
            self.close()
            return {"pending":True,"layout":layout}
    def current_layout(self, key):
        with self.lock:
            if not self.authorized(key):
                raise PermissionError()
            return {"layout":self.current,"roomWeatherSupported":True}
    def authorized(self, key):
        return time.monotonic() < self.expiry and auth(key,self.browser_key)
    def queue(self, key, body):
        with self.lock:
            if not self.authorized(key) or self.pending is not None:
                raise PermissionError()
            candidate=validate(body)
            # Don't let an old website clear weather it cannot represent.
            if self.current["roomSchema"]==2 and candidate["roomSchema"]==1:
                raise ValueError("Use the updated Room Studio for weather-enabled rooms")
            self.pending = candidate
            self.browser_key = ""  # one-shot, no second update/read after queue
            return {"queued":True}

class RoomHandler(BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass
    def setup(self):
        super().setup()
        self.connection.settimeout(5)
    def trusted(self):
        return self.client_address[0] == "127.0.0.1" and self.headers.get("Host") == f"127.0.0.1:{PORT}" and self.headers.get("Origin") in (None,LOCAL,PUBLIC)
    def answer(self, code, result=None, mime="application/json", cors=False):
        raw = result if isinstance(result, bytes) else json.dumps(result or {}).encode()
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(raw)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self' http://127.0.0.1:8766; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        if cors and self.headers.get("Origin") in (LOCAL,PUBLIC):
            self.send_header("Access-Control-Allow-Origin",self.headers["Origin"])
            self.send_header("Vary","Origin")
            self.send_header("Access-Control-Allow-Methods","GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers","Content-Type, X-Boer-Room-Key")
            if self.headers.get("Access-Control-Request-Private-Network") == "true":
                self.send_header("Access-Control-Allow-Private-Network","true")
        self.end_headers()
        if raw:
            self.wfile.write(raw)
    def do_OPTIONS(self):
        if not self.trusted() or self.path not in ("/room/current","/room/apply") or self.headers.get("Origin") not in (LOCAL,PUBLIC):
            return self.answer(403)
        method = "GET" if self.path=="/room/current" else "POST"
        if self.headers.get("Access-Control-Request-Method") != method:
            return self.answer(403)
        requested = set(q.strip().lower() for q in self.headers.get("Access-Control-Request-Headers","").split(",") if q.strip())
        if not requested <= {"content-type","x-boer-room-key"}:
            return self.answer(403)
        return self.answer(204,b"",cors=True)
    def do_GET(self):
        if not self.trusted():
            return self.answer(403)
        if self.path in ASSETS:
            filename,mime = ASSETS[self.path]
            try:
                raw = (Path(__file__).resolve().parent/"room_editor"/filename).read_bytes()
            except OSError:
                return self.answer(404)
            return self.answer(200,raw,mime)
        if self.path == "/room/current":
            try:
                return self.answer(200,self.server.room.current_layout(self.headers.get("X-Boer-Room-Key")),cors=True)
            except PermissionError:
                return self.answer(401,cors=True)
        return self.answer(404)
    def do_POST(self):
        if not self.trusted() or self.headers.get("Origin") not in (LOCAL,PUBLIC):
            return self.answer(403)
        if self.path != "/room/apply":
            return self.answer(404)
        if self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/json":
            return self.answer(400,cors=True)
        try:
            n = int(self.headers.get("Content-Length",""))
            if not 0<n<=LIMIT:
                raise ValueError()
            raw=self.rfile.read(n)
            if len(raw)!=n:
                raise ValueError()
            body=json.loads(raw)
            result=self.server.room.queue(self.headers.get("X-Boer-Room-Key"),body)
            return self.answer(200,result,cors=True)
        except PermissionError:
            return self.answer(401,cors=True)
        except (ValueError,UnicodeError,RecursionError,OSError):
            return self.answer(400,cors=True)
