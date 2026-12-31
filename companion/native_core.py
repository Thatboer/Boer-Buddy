"""Load the verified, packaged Rust core. Original backends remain available."""
import ctypes
import hashlib
import json
from pathlib import Path
import sys
import time

ABI_VERSION = 1
DLL_NAME = "boer_buddy_rust_link.dll"


def verified_library(directory):
    root = Path(directory).resolve(strict=True)
    library = root / DLL_NAME
    manifest = root / "native-core.json"
    if library.is_symlink() or manifest.is_symlink():
        raise ValueError("Native core must not be a symlink")
    if manifest.stat().st_size > 4096:
        raise ValueError("Invalid native core manifest")
    info = json.loads(manifest.read_text(encoding="utf-8"))
    if (type(info) is not dict or info.get("abi") != ABI_VERSION
            or info.get("file") != DLL_NAME or type(info.get("size")) is not int
            or not 0 < info["size"] <= 32 * 1024 * 1024
            or library.stat().st_size != info["size"]):
        raise ValueError("Invalid native core manifest")
    digest = hashlib.sha256(library.read_bytes()).hexdigest()
    if digest != info.get("sha256"):
        raise ValueError("Native core checksum mismatch")
    return library


def packaged_library():
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    # PyInstaller embeds both DLL and manifest in the executable. Never load a
    # same-named DLL from the working directory or user settings.
    root = Path(sys._MEIPASS) / "native"
    path = verified_library(root)
    dll = ctypes.CDLL(str(path))
    abi = dll.boer_core_abi_version
    abi.restype = ctypes.c_uint32
    abi.argtypes = []
    if abi() != ABI_VERSION:
        raise ValueError("Unsupported native core ABI")
    return path


def warm_metrics(path):
    from rust_metrics import RustMetrics
    metrics = RustMetrics(path)
    deadline = time.monotonic() + 1.5
    while True:
        sample = metrics.sample()
        if {"cpu", "memory"} <= sample.keys():
            return metrics
        if time.monotonic() >= deadline:
            raise ValueError("Incomplete native metrics")
        time.sleep(0.1)


def configure(service, path, *, media=True):
    """Use tested Rust metrics and optionally native WinRT controls.

    Startup fallback is read-only. Once a media control has been dispatched,
    rust_media never repeats it using a different backend.
    """
    try:
        service.native_metrics = warm_metrics(path)
    except Exception as error:
        print("Rust metrics unavailable; original metrics retained:", type(error).__name__, file=sys.stderr, flush=True)
    if media:
        from rust_media import RustMedia
        try:
            native = RustMedia(path)
            if native.request()["available"]:
                service.media.native_media = native
        except Exception as error:
            print("Rust media unavailable; original controls retained:", type(error).__name__, file=sys.stderr, flush=True)
