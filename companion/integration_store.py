"""User-local, DPAPI-protected settings. No plaintext or repository credential files."""
import ctypes
import json
import os
from pathlib import Path
import secrets
import sys


def dpapi(data, decrypt=False):
    if sys.platform != "win32":
        raise RuntimeError("Protected integration storage requires Windows")
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]
    buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source, dest = Blob(len(data), buf), Blob()
    crypt = ctypes.windll.crypt32
    if decrypt:
        ok = crypt.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(dest))
    else:
        ok = crypt.CryptProtectData(ctypes.byref(source), "BOER Buddy integrations", None, None, None, 1, ctypes.byref(dest))
    if not ok:
        raise RuntimeError("Windows could not protect integration settings")
    try:
        return ctypes.string_at(dest.pbData, dest.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(dest.pbData)


class ProtectedStore:
    def __init__(self, name, root=None):
        if name not in ("spotify", "obs", "deck", "gemini", "claude", "screen"):
            raise ValueError("Unknown integration")
        if root is None:
            local = os.environ.get("LOCALAPPDATA")
            root = Path(local) / "BOER-AI" if local else Path.home() / "AppData" / "Local" / "BOER-AI"
        self.path = Path(root) / (name + "-integration.dat")

    def load(self):
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return {}
        result = json.loads(dpapi(data, True))
        if not isinstance(result, dict):
            raise ValueError("Invalid integration configuration")
        return result

    def save(self, document):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = dpapi(json.dumps(document, separators=(",", ":")).encode())
        temp = self.path.with_name(self.path.name + "." + secrets.token_hex(8) + ".tmp")
        try:
            with temp.open("xb") as f:
                f.write(data)
            os.replace(temp, self.path)
        finally:
            temp.unlink(missing_ok=True)

    def clear(self):
        self.path.unlink(missing_ok=True)
