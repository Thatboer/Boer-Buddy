"""Fixed OBS actions on a user-configured authenticated loopback WebSocket."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid
from integration_store import ProtectedStore

COMMANDS = {
    "obs_start_stream": ("StartStream", "OBS streaming started"),
    "obs_stop_stream": ("StopStream", "OBS streaming stopped"),
    "obs_start_record": ("StartRecord", "OBS recording started"),
    "obs_stop_record": ("StopRecord", "OBS recording stopped"),
}


class OBSError(Exception):
    pass


def authentication(password, salt, challenge):
    secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()


class OBSControl:
    def __init__(self, store=None, connect=None):
        self.store = store or ProtectedStore("obs")
        self.connect = connect

    def request(self, action):
        if action not in COMMANDS and action != "obs_test":
            raise OBSError("Unknown OBS action")
        try:
            config = self.store.load()
        except Exception:
            raise OBSError("OBS configuration unavailable; open BOER Buddy PC Manager") from None
        port, password = config.get("port"), config.get("password")
        if type(port) is not int or not 1 <= port <= 65535 or not isinstance(password, str) or not password:
            raise OBSError("Configure OBS WebSocket in BOER Buddy PC Manager")
        ws = None
        try:
            if self.connect is None:
                from websockets.sync.client import connect
            else:
                connect = self.connect
            ws = connect(f"ws://127.0.0.1:{port}", open_timeout=2, close_timeout=1,
                         proxy=None, max_size=65536, ping_interval=None,
                         subprotocols=["obswebsocket.json"])
            hello = json.loads(ws.recv(timeout=2))
            auth = hello.get("d", {}).get("authentication")
            if hello.get("op") != 0 or not isinstance(auth, dict) or not auth.get("salt") or not auth.get("challenge"):
                raise OBSError("Enable OBS WebSocket password authentication")
            ws.send(json.dumps({"op": 1, "d": {"rpcVersion": 1, "eventSubscriptions": 0,
                    "authentication": authentication(password, auth["salt"], auth["challenge"])}}))
            if json.loads(ws.recv(timeout=2)).get("op") != 2:
                raise OBSError("OBS authentication failed")
            request_type, response = COMMANDS.get(action, ("GetVersion", "OBS WebSocket connected"))
            identifier = uuid.uuid4().hex
            ws.send(json.dumps({"op": 6, "d": {"requestType": request_type, "requestId": identifier}}))
            # Ignore unrelated events, but never accept a response for a different request.
            for _ in range(6):
                reply = json.loads(ws.recv(timeout=2))
                if reply.get("op") != 7:
                    continue
                detail = reply.get("d", {})
                if detail.get("requestId") != identifier or detail.get("requestType") != request_type:
                    raise OBSError("OBS response did not match requested action")
                if detail.get("requestStatus", {}).get("result") is not True:
                    raise OBSError("OBS declined the action; check OBS Studio")
                return response
            raise OBSError("OBS action result not confirmed; check OBS before retrying")
        except OBSError:
            raise
        except Exception:
            raise OBSError("OBS unavailable or action unconfirmed; check OBS and WebSocket settings") from None
        finally:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass


def open_obs():
    if sys.platform != "win32":
        raise OBSError("Opening OBS is available on Windows only")
    roots = {os.environ.get("ProgramW6432"), os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")}
    for root in roots - {None, ""}:
        exe = Path(root) / "obs-studio" / "bin" / "64bit" / "obs64.exe"
        if exe.is_file():
            try:
                import psutil
                if any((p.info.get("name") or "").lower() == "obs64.exe" for p in psutil.process_iter(["name"])):
                    return "OBS is already open"
                subprocess.Popen([str(exe)], shell=False, cwd=str(exe.parent))
                return "Opened OBS"
            except Exception:
                raise OBSError("Could not open OBS Studio") from None
    raise OBSError("OBS was not found in the standard install location")
