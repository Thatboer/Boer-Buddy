"""Optional BOER PC service. No change to the inference deployment is required."""

from __future__ import annotations
import argparse
import asyncio
import base64
import ctypes
import ipaddress
import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, build_opener
from audio import Audio, SpeechServer, NoRedirect
import psutil
from bridge import Bridge


class Media:
    commands = {
        "toggle": "pl_pause",
        "next": "pl_next",
        "previous": "pl_previous",
        "louder": "volume&val=%2B10",
        "quieter": "volume&val=-10",
    }
    keys = {
        "toggle": 0xB3,
        "next": 0xB0,
        "previous": 0xB1,
        "louder": 0xAF,
        "quieter": 0xAE,
    }

    def __init__(self, vlc_port=0):
        self.port = vlc_port
        self.password = os.getenv("BOER_VLC_PASSWORD", "")
        if self.port and not self.password:
            raise ValueError("Set BOER_VLC_PASSWORD for the VLC web interface")
        self.playing = False
        self.source = ""
        self.backend = ""

    @staticmethod
    def media_key(command):
        key = Media.keys[command]
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
        ctypes.windll.user32.keybd_event(key, 0, 2, 0)

    async def windows_status(self, command):
        # Explicitly load every projection used by media metadata and playback.
        import winrt.windows.foundation
        import winrt.windows.foundation.collections
        import winrt.windows.storage.streams
        import winrt.windows.media
        from winrt.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as Manager,
            GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
        )
        manager = await Manager.request_async()
        sessions = list(manager.get_sessions() or [])
        current = manager.get_current_session()
        session = next((p for p in sessions if p.source_app_user_model_id == self.source), None)
        if session is None:
            self.source = ""
            session = current or (sessions[0] if sessions else None)
        if command == "source" and sessions:
            ids = [p.source_app_user_model_id for p in sessions]
            old = session.source_app_user_model_id if session else ""
            idx = (ids.index(old) + 1) % len(ids) if old in ids else 0
            self.source = ids[idx]
            session = sessions[idx]
        if session is None:
            return {"playing": False, "track": "Nothing playing",
                    "artist": "Start a song in your music app", "source": "", "sources": 0,
                    "media_ready": True, "backend": "Windows media sessions",
                    "result": "No active player" if command else ""}
        info = session.get_playback_info()
        playing = bool(info and info.playback_status == PlaybackStatus.PLAYING)
        result = ""
        if command in ("toggle", "next", "previous"):
            # A session may advertise separate Play/Pause without the toggle command.
            controls = info.controls if info else None
            if command == "toggle":
                if controls and not controls.is_play_pause_toggle_enabled:
                    method = session.try_pause_async if playing else session.try_play_async
                else:
                    method = session.try_toggle_play_pause_async
            else:
                method = session.try_skip_next_async if command == "next" else session.try_skip_previous_async
            try:
                accepted = await method()
                result = "Command accepted" if accepted else "Player declined this control"
            except Exception as error:
                result = "Control failed: " + type(error).__name__
            # Give the player's event handler a moment. Subsequent polls pick up delayed updates.
            if result == "Command accepted":
                await asyncio.sleep(.18)
        props = await session.try_get_media_properties_async()
        info = session.get_playback_info()
        playing = bool(info and info.playback_status == PlaybackStatus.PLAYING)
        return {"playing": playing, "track": (props.title if props else "") or "Untitled media",
                "artist": (props.artist or props.album_artist if props else "") or "Windows media",
                "source": session.source_app_user_model_id, "sources": len(sessions),
                "media_ready": True, "backend": "Windows media sessions", "result": result}

    def windows_fallback(self, command):
        # Windows PowerShell 5.1 has a separate, OS-provided WinRT projection.
        # The script is fixed; command and source are passed as JSON, never concatenated into code.
        from media_windows import SCRIPT
        script = base64.b64encode(SCRIPT.encode("utf-16-le")).decode("ascii")
        exe = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe")
        response = subprocess.run(
            [exe, "-NoProfile", "-NonInteractive", "-EncodedCommand", script],
            input=json.dumps({"command": command, "source": self.source}).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True)
        state = json.loads(response.stdout.decode("utf-8-sig"))
        if command == "source": self.source = state.get("source", "")
        return state

    def windows_media(self, command):
        # In the event that the native projection cannot even enumerate sessions, try the OS bridge.
        # Never retry an uncertain playback action: a second skip could advance two tracks.
        if command in ("louder", "quieter"):
            self.media_key(command)
            state = self.windows_media("")
            state["result"] = "Windows volume key sent"
            return state
        try:
            if self.backend == "powershell":
                return self.windows_fallback(command)
            state = asyncio.run(asyncio.wait_for(self.windows_status(command), timeout=5))
            self.backend = "winrt"
            return state
        except Exception as error:
            kind = type(error).__name__
            if self.backend in ("winrt", "powershell") and command in ("toggle", "next", "previous"):
                return {"track": "Refreshing player", "artist": "Control result uncertain; checking again",
                        "playing": False, "media_ready": False, "backend": "Windows media sessions",
                        "result": "Control not confirmed", "error": kind}
            try:
                # Probe the fallback first and choose it without sending a duplicate control.
                state = self.windows_fallback("")
                self.backend = "powershell"
                if command:
                    if command in ("toggle", "next", "previous"):
                        state["result"] = "Player connected; tap control again"
                    else:
                        state = self.windows_fallback(command)
                return state
            except Exception as fallback_error:
                self.backend = ""
                if command in self.keys:
                    self.media_key(command)
                return {"track": "Windows media keys", "artist": "Metadata unavailable: " + kind,
                        "playing": False, "source": "", "sources": 0, "media_ready": False,
                        "backend": "Media keys", "error": kind + "/" + type(fallback_error).__name__,
                        "result": "Media key sent (unconfirmed)" if command in self.keys else ""}

    def status(self, command=""):
        if command and command not in self.commands and not (command == "source" and sys.platform == "win32" and not self.port):
            raise ValueError("Unknown media control")
        if self.port:
            url = f"http://127.0.0.1:{self.port}/requests/status.json"
            if command:
                url += "?command=" + self.commands[command]
            auth = base64.b64encode((":" + self.password).encode()).decode()
            with build_opener(NoRedirect).open(
                Request(url, headers={"Authorization": "Basic " + auth}), timeout=2
            ) as response:
                state = json.loads(response.read(1024 * 1024))
            tags = state.get("information", {}).get("category", {}).get("meta", {})
            return {
                "playing": state["state"] == "playing",
                "track": tags.get("title") or tags.get("filename", "VLC"),
                "artist": tags.get("artist", "VLC"),
            }
        if sys.platform == "win32":
            return self.windows_media(command)
        if shutil.which("playerctl"):

            def ctl(*args):
                return (
                    subprocess.check_output(
                        ["playerctl", *args], timeout=2, stderr=subprocess.DEVNULL
                    )
                    .decode()
                    .strip()
                )

            if command:
                ctl(
                    *{
                        "toggle": ["play-pause"],
                        "previous": ["previous"],
                        "next": ["next"],
                        "louder": ["volume", "0.05+"],
                        "quieter": ["volume", "0.05-"],
                    }[command]
                )
            return {
                "playing": ctl("status") == "Playing",
                "track": ctl("metadata", "title"),
                "artist": ctl("metadata", "artist"),
            }
        if command:
            raise RuntimeError("No media player")
        return {
            "track": "No player",
            "artist": "Use VLC or playerctl",
            "playing": False,
        }


class Service:
    def __init__(self, media, audio=None, bridge=None):
        self.bridge = bridge
        self.media = media
        self.audio = audio
        self.media_lock = threading.Lock()
        psutil.cpu_percent()

    def status(self, cmd=""):
        with self.media_lock:
            try:
                meta = self.media.status(cmd)
            except Exception as error:
                if cmd:
                    raise
                meta = {"track": "Player offline", "artist": "Media connection failed: " + type(error).__name__, "playing": False, "source": "", "sources": 0, "media_ready": False}
            return dict(
                cpu=round(psutil.cpu_percent(interval=0.12)),
                memory=round(psutil.virtual_memory().percent),
                disk=round(psutil.disk_usage(str(Path.home())).percent),
                protocol=2,
                **meta,
            )

    def handle(self, method, route, body):
        if method == "GET" and route in ("/status", "/media/status"):
            return self.status()
        if method == "POST" and route.startswith("/media/"):
            return self.status(route[7:])
        if self.audio:
            if method == "GET" and route == "/voice/wake":
                return {"text": self.audio.wake()}
            if method == "POST":
                if route == "/voice/wake":
                    from audio import normalize_wake_phrase
                    try:
                        phrase = normalize_wake_phrase(body.get("phrase"))
                    except ValueError:
                        raise KeyError("Invalid wake phrase")
                    return {"text": self.audio.wake(phrase)}
                if route == "/voice/start":
                    self.audio.start()
                    return {"recording": True}
                if route == "/voice/stop":
                    return {"text": self.audio.stop()}
                if route == "/voice/speak" and isinstance(body.get("text"), str):
                    self.audio.speak(body["text"])
                    return {"played": True}
        raise KeyError("Unavailable route")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # no transcripts, addresses or request bodies in the logs

    def answer(self, code, result):
        data = json.dumps(result).encode()
        self.send_response(code)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self):
        if (
            self.client_address[0] not in self.server.allowed
            or "Origin" in self.headers
        ):
            return self.answer(403, {})
        self.connection.settimeout(16)
        try:
            doc = {}
            if self.command == "POST":
                size = int(self.headers.get("Content-Length", 0))
                if (
                    not 0 < size <= 65536
                    or self.headers.get_content_type() != "application/json"
                ):
                    return self.answer(400, {})
                doc = json.loads(self.rfile.read(size))
                if not isinstance(doc, dict):
                    return self.answer(400, {})
            bridge = self.server.service.bridge
            if bridge and (self.command, self.path) in bridge.routes:
                return bridge.forward(self, doc)
            result = self.server.service.handle(self.command, self.path, doc)
        except KeyError:
            return self.answer(404, {})
        except Exception as error:
            print("BOER PC request failed:", type(error).__name__, file=sys.stderr, flush=True)
            return self.answer(503, {"error": "Check companion configuration"})
        self.answer(200, result)

    do_GET = do_POST = dispatch


def serve(bind, port, allowed, service):
    server = ThreadingHTTPServer((bind, port), Handler)
    server.allowed = allowed
    server.service = service
    return server


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--bind", default="127.0.0.1", help="PC private IPv4 address for a panel"
    )
    p.add_argument("--allow", help="One panel IPv4 address")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--vlc-port", type=int, default=0)
    p.add_argument(
        "--speech", help="Enable PC audio with this OpenAI-compatible API base"
    )
    p.add_argument(
        "--boer-api", help="Optional fixed upstream API base for /v1 chat and models"
    )
    p.add_argument("--voice", default="bf_emma")
    p.add_argument("--stt", default="whisper-1")
    p.add_argument("--tts", default="kokoro")
    p.add_argument(
        "--wake-model", help="Path to a local Vosk English model. Requires --speech"
    )
    args = p.parse_args()
    host = ipaddress.IPv4Address(args.bind)
    allowed = {"127.0.0.1"}
    if not host.is_loopback:
        if not host.is_private or host.is_unspecified or not args.allow:
            p.error("Use a private PC address and specify --allow PANEL_IP")
        peer = ipaddress.IPv4Address(args.allow)
        if not peer.is_private or peer.is_unspecified:
            p.error("Use a private panel address")
        allowed.add(str(peer))
    if args.wake_model and not args.speech:
        p.error("Wake mode requires --speech")
    audio = (
        Audio(
            SpeechServer(args.speech, args.voice, args.stt, args.tts), args.wake_model
        )
        if args.speech
        else None
    )
    service = Service(
        Media(args.vlc_port), audio, Bridge(args.boer_api) if args.boer_api else None
    )
    with serve(str(host), args.port, allowed, service) as server:
        print(
            f'BOER PC ready on {host}:{args.port}. Audio {"enabled" if audio else "off"}.',
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


