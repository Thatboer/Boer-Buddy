"""Optional BOER PC service. No change to the inference deployment is required."""

from __future__ import annotations
import argparse
import asyncio
import base64
import ctypes
from datetime import datetime
import hashlib
import hmac
import re
import time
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
from audio import Audio, AudioError, SpeechServer, NoRedirect
import psutil
from bridge import Bridge
from artwork import panel_artwork, MAX_IMAGE_BYTES
from windows_speech import WindowsSpeech
from local_voice import LocalSpeech
from app_volume import executable_for_source
from spotify_player import SpotifyVolume
from obs_control import OBSControl, OBSError, COMMANDS as OBS_COMMANDS, open_obs
from deck_layout import DeckLayout, DeckError
from legacy_metrics import LegacyMetrics


def clock_status():
    # Only current UTC epoch + offset; no timezone/location identifier or history.
    epoch=int(time.time())
    try:
        offset=datetime.fromtimestamp(epoch).astimezone().utcoffset()
        minutes=int(offset.total_seconds()//60) if offset is not None else 0
        if not (1600000000<=epoch<=2145916800 and -720<=minutes<=840):
            return {}
        return {"clock_epoch":epoch,"clock_offset_minutes":minutes}
    except (OSError,OverflowError,ValueError):
        return {}


def classify_pc_activity(now_ms, last_ms):
    """Coarse session-local presence; never expose timestamps or input details."""
    elapsed = (now_ms - last_ms) & 0xffffffff
    if elapsed > 0x7fffffff:  # inconsistent or future timestamp
        return "unknown"
    return "active" if elapsed < 60000 else "idle"


def pc_activity():
    if sys.platform != "win32":
        return "unknown"
    class LastInputInfo(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint32), ("dwTime", ctypes.c_uint32)]
    try:
        info = LastInputInfo(ctypes.sizeof(LastInputInfo), 0)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return "unknown"
        # Both values are DWORD tick counts, including their 49-day wrap.
        now = ctypes.windll.kernel32.GetTickCount() & 0xffffffff
        return classify_pc_activity(now, info.dwTime)
    except Exception:
        return "unknown"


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
    }

    def __init__(self, vlc_port=0, deck_apps=False):
        self.port = vlc_port
        self.deck_apps = deck_apps
        self.spotify = SpotifyVolume()
        self.obs = OBSControl()
        self.password = os.getenv("BOER_VLC_PASSWORD", "")
        if self.port and not self.password:
            raise ValueError("Set BOER_VLC_PASSWORD for the VLC web interface")
        self.playing = False
        self.source = ""
        self.backend = ""
        self.native_media = None
        self.native_artwork = None
        self.artwork_id = ""
        self.artwork_pixels = b""
        self.artwork_key = None
        self.artwork_attempt = 0.0

    @staticmethod
    def media_key(command):
        key = Media.keys[command]
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
        ctypes.windll.user32.keybd_event(key, 0, 2, 0)

    def clear_artwork(self):
        self.artwork_id = ""
        self.artwork_pixels = b""
        self.artwork_key = None
        self.artwork_attempt = 0.0

    async def update_artwork(self, props, source):
        key = (source, props.title, props.artist, props.album_title) if props else None
        if key != self.artwork_key:
            self.clear_artwork()
            self.artwork_key = key
        if not props or self.artwork_id or time.monotonic() < self.artwork_attempt:
            return
        self.artwork_attempt = time.monotonic() + 5
        stream = None
        try:
            from winrt.windows.storage.streams import InputStreamOptions
            thumbnail = props.thumbnail
            if not thumbnail:
                return
            stream = await asyncio.wait_for(thumbnail.open_read_async(), 1.5)
            size = int(stream.size)
            if not 0 < size <= MAX_IMAGE_BYTES:
                return
            buffer = bytearray(size)
            actual = await asyncio.wait_for(stream.read_async(buffer, size, InputStreamOptions.NONE), 1.5)
            raw = bytes(actual)
            if len(raw) != size:
                return
            self.artwork_pixels = panel_artwork(raw,self.native_artwork)
            self.artwork_id = hashlib.sha256(self.artwork_pixels).hexdigest()
        except Exception:
            # A broken, missing, or delayed thumbnail must never block media metadata or controls.
            self.artwork_id = ""
            self.artwork_pixels = b""
        finally:
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass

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
            self.clear_artwork()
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
        # Limit the thumbnail work separately so unavailable art never invalidates a transport action.
        try:
            await asyncio.wait_for(self.update_artwork(props, session.source_app_user_model_id), 2.0)
        except asyncio.TimeoutError:
            self.artwork_id = ""
            self.artwork_pixels = b""
        info = session.get_playback_info()
        playing = bool(info and info.playback_status == PlaybackStatus.PLAYING)
        return {"playing": playing, "track": (props.title if props else "") or "Untitled media",
                "artist": (props.artist or props.album_artist if props else "") or "Windows media",
                "source": session.source_app_user_model_id, "sources": len(sessions),
                "media_ready": True, "backend": "Windows media sessions", "result": result,
                "artwork_id": self.artwork_id}

    def windows_fallback(self, command):
        self.clear_artwork()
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
        if self.native_media is not None and command in ("toggle", "next", "previous", "source"):
            from rust_media import control_then_refresh
            def refresh(selected):
                self.source = selected
                return self.windows_media("")  # metadata/artwork only; no replay
            state, self.source = control_then_refresh(self.native_media, command, self.source, refresh)
            return state
        # In the event that the native projection cannot even enumerate sessions, try the OS bridge.
        # Never retry an uncertain playback action: a second skip could advance two tracks.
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

    def status(self, command="", expected_source="", absolute_volume=None):
        if command == "obs_open" or command in OBS_COMMANDS:
            if sys.platform != "win32" or not self.deck_apps:
                return dict(self.status(), result="OBS deck actions are not enabled")
            try:
                result = open_obs() if command == "obs_open" else self.obs.request(command)
            except OBSError as error:
                result = str(error)
            return dict(self.status(), result=result)
        if command in ("calculator", "notepad"):
            if sys.platform != "win32" or not self.deck_apps:
                return dict(self.status(), result="PC app launching is not enabled")
            # Only these explicitly allowed system apps; never execute arbitrary paths or arguments.
            app = {"calculator": "calc.exe", "notepad": "notepad.exe"}[command]
            exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / app
            try:
                subprocess.Popen([str(exe)], shell=False)
                return dict(self.status(), result="Opened " + command)
            except OSError:
                return dict(self.status(), result="Could not open " + command)
        if command == "volume" and (sys.platform != "win32" or self.port):
            return dict(self.status(), result="Native Spotify volume requires the Windows Spotify player")
        if command and command not in self.commands and not (command in ("source", "volume") and sys.platform == "win32" and not self.port):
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
                "source": "vlc.exe", "sources": 1, "volume_kind": "vlc",
                "app_volume": max(0, min(100, round(state["volume"]*100/256))) if isinstance(state.get("volume"), (int,float)) else None,
            }
        if sys.platform == "win32":
            is_volume = command in ("louder", "quieter", "volume")
            state = self.windows_media("" if is_volume else command)
            source = state.get("source", "")
            is_spotify = executable_for_source(source) == "spotify.exe"
            changed_source = is_volume and (expected_source != source if command == "volume" else expected_source and source != expected_source)
            delta = 0
            target = None
            if changed_source:
                state["result"] = "Player changed; try again"
            elif is_volume and state.get("media_ready") and source:
                if command == "volume":
                    target = absolute_volume
                else:
                    delta = 5 if command == "louder" else -5
            if is_spotify:
                if not self.spotify.configured():
                    volume, error = None, "Free media controls ready; connect Spotify in PC Manager for native volume"
                elif not state.get("media_ready"):
                    volume, error = None, "Spotify player unavailable"
                elif target is not None:
                    volume, error = self.spotify.volume(absolute=target)
                else:
                    volume, error = self.spotify.volume(delta)
                state["volume_kind"] = "spotify" if volume is not None else "spotify_unavailable"
                state["volume_error"] = error
                if is_volume and not state.get("result") and error:
                    state["result"] = error
                elif is_volume and (delta or target is not None) and not state.get("result"):
                    state["result"] = "Spotify volume " + str(volume) + "%"
            elif command == "volume" or (expected_source and executable_for_source(expected_source) == "spotify.exe"):
                # Never apply a stale Spotify control to a different Windows session.
                volume = None
                state["volume_kind"] = "unavailable"
                if not state.get("result"):
                    state["result"] = "Select Spotify to change native volume"
            else:
                # Ordinary Windows media transport remains free; don't touch any Windows mixer.
                volume = None
                state["volume_kind"] = "unavailable"
                if is_volume and not state.get("result"):
                    state["result"] = "App volume unavailable"
            state["app_volume"] = volume
            return state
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
                "app_volume": max(0,min(100,round(float(ctl("volume"))*100))),
                "volume_kind": "playerctl",
            }
        if command:
            raise RuntimeError("No media player")
        return {
            "track": "No player",
            "artist": "Use VLC or playerctl",
            "playing": False,
            "volume_kind": "unavailable",
        }


class Service:
    def __init__(self, media, audio=None, bridge=None, audio_backend="external", voice_error=""):
        # Start the aggregate fallback interval before setup work so that
        # the first request can often use a real delta immediately.
        self.legacy_metrics = LegacyMetrics()
        self.bridge = bridge
        self.media = media
        self.deck = DeckLayout()
        from room_bridge import RoomBridge
        self.room_editor = RoomBridge()
        from embedded_updates import EmbeddedUpdates
        self.updates = EmbeddedUpdates()
        from ai_providers import AIProviderBridge
        self.ai_providers = AIProviderBridge()
        from screen_awareness import ScreenAwareness
        self.screen = ScreenAwareness()
        self.usb = None
        self.native_metrics = None
        self.packaged_native_core = False
        self.audio = audio
        self.audio_backend = audio_backend
        self.voice_error = voice_error
        self.media_lock = threading.Lock()
        self.chime_lock = threading.Lock()
        from weather import Weather
        self.weather = Weather()

    def pc_status(self):
        result = {"protocol": 4, "voice_protocol": 3,
                  "usb_connected": bool(self.usb and self.usb.connected),
                  "usb_status": self.usb.status if self.usb else "USB disabled"}
        if self.packaged_native_core:
            result["native_core"] = {"abi": 1, "metrics": self.native_metrics is not None,
                                     "media": self.media.native_media is not None}
        return result

    def voice_status(self):
        try:
            details = self.audio.status() if self.audio else {
                "voice_ready": False, "voice_error": self.voice_error or "Enable PC microphone in companion setup"
            }
        except Exception:
            details = {"voice_ready": False, "voice_error": "Audio driver unavailable; check default input and permissions"}
        if self.audio and hasattr(getattr(self.audio,"server",None),"backend_status"):
            details.update(self.audio.server.backend_status())
        return dict(details, voice_backend=self.audio_backend if self.audio or self.voice_error else "",
                    wake_ready=bool(self.audio and self.audio.wake_enabled))

    def metrics(self, include_activity=False):
        native = {}
        if self.native_metrics:
            try: native = self.native_metrics.sample()
            except Exception: pass
        names = ("cpu", "memory", "disk")
        missing = {name for name in names if name not in native}
        fallback = self.legacy_metrics.sample(missing) if missing else {}
        result = {name: native[name] if name in native else fallback[name] for name in names}

        if include_activity:
            result["pc_activity"] = native.get("pc_activity") if native.get("pc_activity") in ("active", "idle", "unknown") else pc_activity()
        return result

    def status(self, cmd="", expected_source="", absolute_volume=None):
        with self.media_lock:
            try:
                meta = self.media.status(cmd, expected_source, absolute_volume) if absolute_volume is not None else self.media.status(cmd, expected_source)
            except Exception as error:
                if cmd:
                    raise
                meta = {"track": "Player offline", "artist": "Media connection failed: " + type(error).__name__, "playing": False, "source": "", "sources": 0, "media_ready": False}
            return dict(
                **self.metrics(include_activity=True),
                **self.pc_status(),
                deck_layout=self.deck.public(),
                screen_awareness=self.screen.status(),
                **self.voice_status(),
                **meta,
                **clock_status(),
            )

    def handle(self, method, route, body):
        if method == "POST" and route == "/room/editor/start":
            try:
                return self.room_editor.start(body)
            except ValueError:
                raise KeyError("Invalid room layout")
        if method == "POST" and route == "/room/editor/pending":
            return self.room_editor.poll(body)
        if method == "GET" and route == "/avatar/skin":
            from avatar_skin import saved_skin
            return saved_skin()
        if method == "POST" and route == "/pc/awareness":
            if set(body) != {"intent"} or not isinstance(body["intent"], str):
                raise KeyError("Invalid PC awareness request")
            from pc_awareness import answer
            return {"answer": answer(self, body["intent"])}
        if method == "GET" and route == "/pc/status":
            return self.pc_status()
        if method == "GET" and route == "/deck/layout":
            return self.deck.public()
        if method == "POST" and route == "/deck/launch":
            if not self.media.deck_apps:
                return dict(self.status(), result="PC shortcuts are not enabled", opened=False)
            if set(body) != {"slot"}:
                raise KeyError("Invalid deck action")
            try:
                result = self.deck.launch(body["slot"])
                return dict(self.status(), result=result, opened=True)
            except DeckError as error:
                return dict(self.status(), result=str(error), opened=False)
        if method == "GET" and route in ("/status", "/media/status"):
            return self.status()
        if method == "GET" and route.startswith("/media/artwork/"):
            requested = route[len("/media/artwork/"):]
            with self.media_lock:
                if requested and requested == self.media.artwork_id and self.media.artwork_pixels:
                    return self.media.artwork_pixels
            raise KeyError("Artwork is no longer current")
        if method == "POST" and route == "/media/volume":
            volume, source = body.get("volume"), body.get("source")
            if type(volume) is not int or not 0 <= volume <= 100 or not isinstance(source, str) or not source:
                raise KeyError("Invalid volume or playback source")
            return self.status("volume", source, volume)
        if method == "POST" and route.startswith("/media/"):
            return self.status(route[7:], body.get("source", "") if isinstance(body.get("source"),str) else "")
        if method == "POST" and route == "/weather/current":
            return self.weather.current(body.get("city"))
        if method == "POST" and route == "/focus/chime":
            volume = body.get("volume")
            if type(volume) is not int or not 0 <= volume <= 100:
                raise KeyError("Invalid chime volume")
            from focus_chime import play_chime
            if not self.chime_lock.acquire(blocking=False):
                return {"played": False}
            try:
                play_chime(volume)
                return {"played": True}
            finally:
                self.chime_lock.release()
        if route == "/voice/preferences":
            local = self.audio and isinstance(self.audio.server, LocalSpeech)
            if not local:
                if method == "GET":
                    return {"supported": False}
                raise AudioError("Built-in voices require the local BOER PC helper")
            if method == "GET":
                return self.audio.server.voice_preferences()
            if method == "POST":
                if set(body)!={"action","voice"} or not isinstance(body["voice"],str) or body["action"] not in ("select","preview"):
                    raise KeyError("Invalid voice preference")
                voice=body["voice"]
                if body["action"] == "preview":
                    engine=self.audio.server.pocket_choice(voice,preview=True)
                    # Explicit, fixed sample. Never accepts arbitrary text or
                    # starts the microphone; preview does not save a selection.
                    self.audio.speak("Hey! I'm BOER Buddy. How's your day going?",engine=engine,strict=True)
                    return dict(self.audio.server.voice_preferences(),previewed=voice)
                with self.audio.lock:
                    if self.audio.playing or self.audio.record is not None:
                        raise AudioError("Audio is busy; wait before changing voices")
                    return self.audio.server.pocket_choice(voice)
        if method == "GET" and route == "/voice/status":
            details = self.voice_status()
            return dict(details, backend=details["voice_backend"], voice_protocol=3)
        if not self.audio and method == "POST" and route in ("/voice/start","/voice/stop","/voice/speak"):
            raise AudioError(self.voice_error or "Enable PC microphone in companion setup")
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
        binary = isinstance(result, bytes)
        data = result if binary else json.dumps(result).encode()
        self.send_response(code)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/octet-stream" if binary else "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self):
        if (
            self.client_address[0] not in self.server.allowed
            or "Origin" in self.headers
        ):
            return self.answer(403, {})
        # Every route on a paired listener requires the same independently generated
        # key, including status, artwork, voice and the optional AI relay.
        supplied = self.headers.get("X-Boer-Panel-Key", "")
        if self.server.panel_key and (
            not re.fullmatch(r"[0-9a-f]{32}", supplied)
            or not hmac.compare_digest(supplied, self.server.panel_key)
        ):
            return self.answer(401, {})
        self.connection.settimeout(16)
        try:
            doc = {}
            if self.command == "POST":
                try:
                    size = int(self.headers.get("Content-Length", 0))
                    if (
                        not 0 < size <= 65536
                        or self.headers.get_content_type() != "application/json"
                    ):
                        return self.answer(400, {})
                    raw = self.rfile.read(size)
                    if len(raw) != size:
                        return self.answer(400, {})
                    doc = json.loads(raw)
                except (ValueError, UnicodeError, RecursionError, OSError):
                    return self.answer(400, {})
                if not isinstance(doc, dict):
                    return self.answer(400, {})
            if self.path.startswith("/updates/"):
                # Desktop-only; never route update execution through paired LAN or USB.
                if self.client_address[0] != "127.0.0.1" or self.server.server_address[0] != "127.0.0.1" or self.headers.get("Host") != f"127.0.0.1:{self.server.server_address[1]}":
                    return self.answer(403,{})
                if self.command=="GET" and self.path=="/updates/status":
                    return self.answer(200,self.server.service.updates.snapshot())
                if self.command=="POST" and self.path=="/updates/action":
                    return self.answer(200,self.server.service.updates.action(doc))
                return self.answer(404,{})
            bridge = self.server.service.bridge
            if bridge and (self.command, self.path) in bridge.routes:
                return bridge.forward(self, doc)
            providers = self.server.service.ai_providers
            if (self.command, self.path) in providers.routes:
                return providers.forward(self, doc)
            screen = self.server.service.screen.handle(self.command, self.path, doc)
            if screen is not None:
                return self.answer(*screen)
            result = self.server.service.handle(self.command, self.path, doc)
        except KeyError:
            return self.answer(404, {})
        except AudioError as error:
            return self.answer(503, {"error": str(error)})
        except Exception as error:
            print("BOER PC request failed:", type(error).__name__, file=sys.stderr, flush=True)
            return self.answer(503, {"error": "Check companion configuration"})
        self.answer(200, result)

    do_GET = do_POST = dispatch


def private_lan(address):
    return any(address in ipaddress.IPv4Network(net) for net in (
        "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"
    ))


def serve(bind, port, allowed, service, panel_key=""):
    if panel_key and not re.fullmatch(r"[0-9a-f]{32}", panel_key):
        raise ValueError("Pairing key must be 32 lowercase hexadecimal characters")
    if not ipaddress.IPv4Address(bind).is_loopback and (
        not private_lan(ipaddress.IPv4Address(bind)) or not panel_key
    ):
        raise ValueError("LAN listener requires a private IPv4 address and pairing key")
    server = ThreadingHTTPServer((bind, port), Handler)
    server.allowed = allowed
    server.panel_key = panel_key
    server.service = service
    return server


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--bind", default="127.0.0.1", help="PC private IPv4 address for a panel"
    )
    p.add_argument("--allow", help="One panel IPv4 address")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--parent-pid", type=int, help="Stop this private helper when the launching simulator exits")
    p.add_argument("--deck-apps", action="store_true", help="Allow local enrolled PC shortcuts and fixed OBS actions")
    p.add_argument("--usb-port", default="auto" if sys.platform == "win32" else "off", help="USB CrowPanel port: auto, off, or COMx")
    p.add_argument("--legacy-pc-core", action="store_true", help="Use original PC metrics and media backends")
    p.add_argument("--native-core-self-test", action="store_true", help="Verify the embedded Rust DLL without hardware, accounts or actions")
    p.add_argument("--rust-metrics", metavar="DLL", help="EXPERIMENTAL: explicit path to native Rust metrics library")
    p.add_argument("--rust-media", metavar="DLL", help="EXPERIMENTAL: opt in to native Windows media transport controls")
    p.add_argument("--native-usb", action="store_true", help="Opt in to the verified bundled Rust USB worker; physical hardware validation still required")
    p.add_argument("--native-usb-self-test", action="store_true", help="Verify the bundled Rust USB worker without opening any hardware")
    p.add_argument("--rust-usb", metavar="EXE", help="EXPERIMENTAL: explicit path to the Rust USB worker; default uses stock Python transport")
    p.add_argument("--windows-voice", action="store_true", help="Use local selected voice backend and the default microphone")
    p.add_argument("--voice-self-test", action="store_true", help="Test explicitly preinstalled voice packs without microphone or network")
    p.add_argument("--voice-bundle-self-test", action="store_true", help="Test all shipped voices on a fresh profile, no model downloads")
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
    if args.native_usb and (args.rust_usb or args.legacy_pc_core):
        p.error("Choose either the bundled native USB worker or the original/explicit lab transport")
    if args.native_usb_self_test:
        from native_core import packaged_worker, worker_self_test
        path = packaged_worker()
        if path is None:
            p.error("Native USB self-test requires the frozen Windows package")
        worker_self_test(path)
        print("BOER Buddy native USB: PASS; bundled integrity and wire self-test verified", flush=True)
        sys.exit(0)
    if args.native_usb:
        from native_core import packaged_worker
        path = packaged_worker()
        if path is None:
            p.error("Native USB requires the frozen Windows package")
        args.rust_usb = str(path)
    if args.native_core_self_test:
        from native_core import packaged_library, warm_metrics
        path = packaged_library()
        if path is None:
            p.error("Native core self-test requires the frozen Windows package")
        sample = warm_metrics(path).sample()
        if not {"cpu", "memory"} <= sample.keys():
            raise RuntimeError("Native core metrics incomplete")
        from artwork import NativeArtwork,BYTE_COUNT
        art=NativeArtwork(path)(bytes([255,0,0])*(220*220))
        if art!=bytes([0,248])*(BYTE_COUNT//2):raise RuntimeError("Native artwork test failed")
        print("BOER Buddy native core: PASS; bundled integrity, ABI and metrics verified", flush=True)
        sys.exit(0)
    if args.voice_self_test or args.voice_bundle_self_test:
        from local_voice import self_test
        if args.voice_bundle_self_test:
            from unittest.mock import patch
            with patch("local_voice.download_file",side_effect=AssertionError("No model download is allowed in bundled test")):
                self_test(bundle_only=True)
        else:self_test()
        sys.exit(0)
    host = ipaddress.IPv4Address(args.bind)
    allowed = {"127.0.0.1"}
    panel_key = ""
    if not host.is_loopback:
        if not private_lan(host) or not args.allow:
            p.error("Use a private PC address and specify --allow PANEL_IP")
        peer = ipaddress.IPv4Address(args.allow)
        if not private_lan(peer) or peer == host:
            p.error("Use a private panel address")
        allowed.add(str(peer))
        panel_key = os.getenv("BOER_PANEL_KEY", "")
        if not re.fullmatch(r"[0-9a-f]{32}", panel_key):
            p.error("Set BOER_PANEL_KEY to a random 32-character lowercase hex key")
    if args.windows_voice and (sys.platform != "win32" or args.speech):
        p.error("Windows voice requires Windows and cannot be combined with --speech")
    if args.wake_model and not args.speech:
        p.error("Wake mode requires --speech")
    audio = (
        Audio(
            SpeechServer(args.speech, args.voice, args.stt, args.tts), args.wake_model
        )
        if args.speech
        else None
    )
    voice_error = ""
    if args.windows_voice:
        try:
            audio = Audio(LocalSpeech())
        except Exception as error:
            voice_error = "Windows audio unavailable; check microphone permissions"
            print("Windows audio initialization unavailable:", type(error).__name__, file=sys.stderr, flush=True)
    service = Service(
        Media(args.vlc_port, args.deck_apps), audio, Bridge(args.boer_api) if args.boer_api else None,
        "windows" if args.windows_voice else "external", voice_error,
    )
    if not args.legacy_pc_core:
        from native_core import packaged_library, configure
        try:
            path = packaged_library()
            if path:
                configure(service, path, media=not args.vlc_port)
                service.packaged_native_core = True
        except Exception as error:
            print("Packaged native core unavailable; original backends retained:", type(error).__name__, file=sys.stderr, flush=True)
    if args.rust_media:
        if sys.platform != "win32" or args.vlc_port:
            p.error("Rust media requires Windows native sessions (not VLC web mode)")
        from rust_media import RustMedia
        try:
            native = RustMedia(args.rust_media)
            if not native.request()["available"]:
                raise RuntimeError("Native media unavailable")
            service.media.native_media = native
        except Exception as error:
            print("Rust media not enabled; original controls retained:", type(error).__name__, file=sys.stderr, flush=True)
    if args.rust_metrics:
        from rust_metrics import RustMetrics
        try: service.native_metrics = RustMetrics(args.rust_metrics)
        except Exception as error:
            print("Rust metrics unavailable; original metrics retained:", type(error).__name__, file=sys.stderr, flush=True)
    with serve(str(host), args.port, allowed, service, panel_key) as server:
        if args.parent_pid:
            try:
                parent = psutil.Process(args.parent_pid)
            except psutil.Error:
                sys.exit(0)
            def watch_parent():
                while parent.is_running():
                    time.sleep(.5)
                server.shutdown()
            threading.Thread(target=watch_parent, daemon=True).start()
        print(
            f'BOER PC ready on {host}:{args.port}. Audio {"enabled" if audio else "off"}.',
            flush=True,
        )
        if args.usb_port != "off":
            if args.rust_usb:
                from rust_link import RustLink
                service.usb = RustLink(service, args.rust_usb, port=args.usb_port)
            else:
                from usb_link import USBLink
                service.usb = USBLink(service, port=args.usb_port)
            service.usb.start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            service.updates.close()
            if service.usb:
                service.usb.stop()


