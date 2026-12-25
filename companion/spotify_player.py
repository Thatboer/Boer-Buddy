"""Optional native Spotify volume via the official Web API and OAuth PKCE."""
from __future__ import annotations
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, build_opener, HTTPRedirectHandler
from integration_store import ProtectedStore

AUTHORIZE = "https://accounts.spotify.com/authorize"
TOKEN = "https://accounts.spotify.com/api/token"
PLAYER = "https://api.spotify.com/v1/me/player"
PORT = 8769
CALLBACK_PATH = "/spotify/callback"
REDIRECT = f"http://127.0.0.1:{PORT}{CALLBACK_PATH}"
SCOPES = "user-read-playback-state user-modify-playback-state"


class SpotifyError(Exception):
    def __init__(self, message, status=0, retry_after=0):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, *, form=None, access_token=None, method=None):
    # Fixed HTTPS provider endpoints only; never forward an authorization header after a redirect.
    if url not in (TOKEN, PLAYER) and not url.startswith(PLAYER + "/volume?"):
        raise SpotifyError("Unexpected Spotify endpoint")
    headers = {"Accept": "application/json"}
    data = None
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        data = urlencode(form).encode()
    if access_token:
        headers["Authorization"] = "Bearer " + access_token
    try:
        with build_opener(NoRedirect).open(Request(url, data=data, headers=headers, method=method), timeout=3) as reply:
            if reply.status == 204:
                return {}
            return json.loads(reply.read(131072))
    except HTTPError as exc:
        status = exc.code
        retry = exc.headers.get("Retry-After", "")
        reason = ""
        try:
            problem = json.loads(exc.read(8193))
            detail = problem.get("error", "")
            reason = detail.get("reason", "") if isinstance(detail, dict) else detail
        except Exception:
            pass
        finally:
            exc.close()
        if url == TOKEN:
            if reason == "invalid_client":
                message = "Spotify rejected the Client ID. Copy it from your own Personal app's Settings."
            elif reason == "invalid_grant":
                message = "Spotify approval expired or redirect did not match. Reconnect once with the exact redirect URI."
            else:
                message = f"Spotify authorization failed ({status}). Check app settings and redirect URI."
        elif status == 403:
            if reason == "PREMIUM_REQUIRED":
                message = "Spotify requires Premium for this account (403). Check the account signed in."
            elif reason in ("VOLUME_CONTROL_DISALLOW", "DEVICE_NOT_CONTROLLABLE"):
                message = "Spotify rejected volume on this device. Choose the Spotify desktop app."
            else:
                message = "Spotify denied access (403). Check app-owner Premium, Personal app User Management, and approved playback permissions."
        else:
            message = {
                401: "Spotify authorization expired; reconnect in BOER Buddy PC Manager",
                404: "No active Spotify playback device; start Spotify on this PC",
                429: "Spotify is rate-limiting controls; try again shortly",
            }.get(status, f"Spotify playback request failed ({status})")
        raise SpotifyError(message, status, min(120, int(retry)) if retry.isdigit() else 15) from None
    except (OSError, ValueError, TimeoutError):
        raise SpotifyError("Spotify connection unavailable") from None


def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def token_document(tokens, client, previous=None):
    previous = previous or {}
    access = tokens.get("access_token")
    refresh = tokens.get("refresh_token", previous.get("refresh_token"))
    expires = tokens.get("expires_in")
    if not isinstance(access, str) or not isinstance(refresh, str) or not access or not refresh or type(expires) is not int or not 0 < expires <= 86400:
        raise SpotifyError("Spotify did not return valid authorization")
    if "scope" in tokens and not set(SCOPES.split()).issubset(str(tokens["scope"]).split()):
        raise SpotifyError("Required Spotify playback permissions were not granted")
    return {"client_id": client, "access_token": access, "refresh_token": refresh,
            "expires_at": int(time.time()) + expires}


def connect(client, store=None, *, on_url=webbrowser.open, cancel=None):
    if not re.fullmatch(r"[a-fA-F0-9]{32}", client):
        raise SpotifyError("Enter the Spotify developer application's 32-character Client ID")
    store = store or ProtectedStore("spotify")
    verifier, state = b64(secrets.token_bytes(64)), b64(secrets.token_bytes(32))
    challenge = b64(hashlib.sha256(verifier.encode()).digest())
    pending = {}

    class Callback(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def log_message(self, *args):
            pass  # Authorization code and state must not appear in logs.
        def do_GET(self):
            query = urlsplit(self.path)
            params = parse_qs(query.query)
            if query.path != CALLBACK_PATH or self.headers.get("Host") != f"127.0.0.1:{PORT}" or len(params.get("state", [])) != 1 or not hmac.compare_digest(params["state"][0].encode(), state.encode()):
                self.send_error(400)
                return
            if params.get("error"):
                pending["error"] = "denied"
            elif len(params.get("code", [])) == 1:
                pending["code"] = params["code"][0]
            else:
                self.send_error(400)
                return
            body = b"Return to BOER Buddy PC Manager to complete Spotify setup."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    url = AUTHORIZE + "?" + urlencode({"client_id": client, "response_type": "code",
        "redirect_uri": REDIRECT, "code_challenge_method": "S256", "code_challenge": challenge,
        "state": state, "scope": SCOPES})
    if cancel is not None and cancel.is_set():
        raise SpotifyError("Spotify connection cancelled")
    try:
        listener = HTTPServer(("127.0.0.1", PORT), Callback)
    except OSError:
        raise SpotifyError("Spotify callback port 8769 is busy. Close another setup window and retry.") from None
    with listener as server:
        server.timeout = 1
        if on_url(url) is False:
            raise SpotifyError("Could not open your browser. Set a default browser and try again.")
        deadline = time.monotonic() + 180
        while not pending and time.monotonic() < deadline and not (cancel and cancel.is_set()):
            server.handle_request()
    if cancel and cancel.is_set():
        raise SpotifyError("Spotify connection cancelled")
    if pending.get("error"):
        raise SpotifyError("Spotify permission was declined. Media controls still work without setup.")
    if not pending.get("code"):
        raise SpotifyError("Spotify browser approval timed out. Verify Client ID and exact redirect URI in the app dashboard.")
    tokens = request(TOKEN, form={"grant_type": "authorization_code", "client_id": client,
                                  "code": pending["code"], "redirect_uri": REDIRECT, "code_verifier": verifier})
    if cancel and cancel.is_set():
        raise SpotifyError("Spotify connection cancelled")
    store.save(token_document(tokens, client))


class SpotifyVolume:
    def __init__(self, store=None):
        self.store = store or ProtectedStore("spotify")
        self.data = {}
        self.loaded = False
        self.cache_until = 0
        self.backoff = 0
        self.last_error = ""
        self.cached = None
        self.signature = None
        self.device_name = ""

    def configured(self):
        # Reload changes made explicitly by the local setup utility.
        try:
            info = self.store.path.stat()
            sig = (info.st_mtime_ns, info.st_size)
        except FileNotFoundError:
            sig = None
        if not self.loaded or sig != self.signature:
            self.loaded = True
            self.signature = sig
            self.data = {}
            self.cached = None
            self.device_name = ""
            self.cache_until = self.backoff = 0
            self.last_error = ""
            try:
                self.data = self.store.load()
            except Exception:
                self.last_error = "Spotify settings unavailable; reconnect in BOER Buddy PC Manager"
                return sig is not None
        return bool(self.data or self.last_error)

    def refresh(self):
        client = self.data.get("client_id")
        refresh = self.data.get("refresh_token")
        if not client or not refresh:
            raise SpotifyError("Reconnect Spotify in BOER Buddy PC Manager")
        data = token_document(request(TOKEN, form={"grant_type": "refresh_token", "refresh_token": refresh,
                                                   "client_id": client}), client, self.data)
        # Do not overwrite a connection just removed or replaced from the setup helper.
        try:
            current = self.store.path.stat()
            sig = (current.st_mtime_ns, current.st_size)
        except FileNotFoundError:
            sig = None
        if sig != self.signature:
            self.loaded = False
            raise SpotifyError("Spotify connection changed; try again")
        self.store.save(data)
        current = self.store.path.stat()
        self.signature = (current.st_mtime_ns, current.st_size)
        self.data = data

    def active_device(self):
        if time.time() >= self.data.get("expires_at", 0) - 30:
            self.refresh()
        try:
            state = request(PLAYER, access_token=self.data["access_token"])
        except SpotifyError as error:
            if error.status != 401:
                raise
            self.refresh()
            state = request(PLAYER, access_token=self.data["access_token"])
        device = state.get("device")
        device_id = device.get("id") if isinstance(device, dict) else None
        if (not isinstance(device_id, str) or not 1 <= len(device_id) <= 512
                or not device_id.strip() or not device_id.isprintable()):
            raise SpotifyError("No active Spotify playback device; open Spotify and start a track")
        volume = device.get("volume_percent")
        if (type(volume) is not int or not 0 <= volume <= 100 or
                device.get("supports_volume") is not True or device.get("is_restricted")):
            raise SpotifyError("Active Spotify device does not support volume control")
        name = device.get("name", "")
        self.device_name = "".join(c for c in name if c.isprintable())[:64] if isinstance(name, str) else ""
        return device_id, volume

    def volume(self, delta=0, *, absolute=None):
        if absolute is not None and (type(absolute) is not int or not 0 <= absolute <= 100):
            raise ValueError("Invalid Spotify volume")
        changing = bool(delta) or absolute is not None
        now = time.monotonic()
        if now < self.backoff:
            return None, self.last_error
        if not changing and now < self.cache_until:
            return self.cached, self.last_error
        try:
            device, volume = self.active_device()
            if changing:
                volume = absolute if absolute is not None else min(100, max(0, volume + delta))
                # Never retry a mutation with an uncertain outcome, or adjust a different device.
                request(PLAYER + "/volume?" + urlencode({"volume_percent": volume, "device_id": device}),
                        access_token=self.data["access_token"], method="PUT")
            self.cached, self.last_error = volume, ""
            self.cache_until = now + 2
            return volume, ""
        except SpotifyError as error:
            self.last_error = str(error)
            self.cached = None
            self.device_name = ""
            self.device_name = ""
            self.cache_until = now + 2
            if error.status == 429:
                self.backoff = now + error.retry_after
            elif error.status in (401, 403):
                self.backoff = now + 20
            return None, self.last_error
        except Exception:
            self.last_error = "Spotify connection needs setup"
            self.cached = None
            self.device_name = ""
            self.cache_until = self.backoff = now + 10
            return None, self.last_error

    def diagnostic(self):
        """Read-only check; never change the player's volume or play a track."""
        if not self.configured():
            return {"configured": False, "usable": False, "status": "Free media controls ready. Connect Spotify only for native volume."}
        self.cache_until = 0
        volume, error = self.volume()
        if volume is None:
            return {"configured": True, "usable": False, "status": error or "Spotify volume unavailable"}
        return {"configured": True, "usable": True,
                "status": f"Native Spotify volume available: {volume}%",
                "volume": volume, "device": self.device_name}
