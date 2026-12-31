"""Load the verified, packaged Rust core. Original backends remain available."""
import ctypes
import hashlib
import json
from pathlib import Path
import sys
import time

ABI_VERSION = 1
DLL_NAME = "boer_buddy_rust_link.dll"
WORKER_NAME = "boer-buddy-rust-link.exe"


def _verified_component(directory, name, manifest_name):
    root = Path(directory).resolve(strict=True)
    library = root / name
    manifest = root / manifest_name
    if library.is_symlink() or manifest.is_symlink():
        raise ValueError("Native core must not be a symlink")
    if manifest.stat().st_size > 4096:
        raise ValueError("Invalid native core manifest")
    info = json.loads(manifest.read_text(encoding="utf-8"))
    if (type(info) is not dict or info.get("abi") != ABI_VERSION
            or info.get("file") != name or type(info.get("size")) is not int
            or not 0 < info["size"] <= 32 * 1024 * 1024
            or library.stat().st_size != info["size"]):
        raise ValueError("Invalid native core manifest")
    digest = hashlib.sha256(library.read_bytes()).hexdigest()
    if digest != info.get("sha256"):
        raise ValueError("Native core checksum mismatch")
    return library


def verified_library(directory):
    return _verified_component(directory, DLL_NAME, "native-core.json")


def verified_worker(directory):
    return _verified_component(directory, WORKER_NAME, "native-worker.json")


def packaged_worker():
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    return verified_worker(Path(sys._MEIPASS) / "native")


def worker_self_test(path):
    import subprocess
    result = subprocess.run([str(path), "--self-test"], capture_output=True,
                            text=True, timeout=20, check=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if "BOER Buddy Rust lab: PASS" not in result.stdout:
        raise ValueError("Native USB protocol self-test not confirmed")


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


def start_metrics(path):
    # Start native CPU delta sampling immediately, but do not delay service
    # readiness waiting for a complete interval. On-demand legacy metrics
    # supply the missing CPU field until the native sample becomes available.
    from rust_metrics import RustMetrics
    metrics = RustMetrics(path)
    if "memory" not in metrics.sample():
        raise ValueError("Incomplete native metrics")
    return metrics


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
        service.native_metrics = start_metrics(path)
    except Exception as error:
        print("Rust metrics unavailable; original metrics retained:", type(error).__name__, file=sys.stderr, flush=True)
    try:
        from artwork import NativeArtwork
        service.media.native_artwork=NativeArtwork(path)
    except Exception as error:
        print("Rust artwork unavailable; original conversion retained:",type(error).__name__,file=sys.stderr,flush=True)
    if media:
        from rust_media import RustMedia
        try:
            native = RustMedia(path)
            if native.request()["available"]:
                service.media.native_media = native
        except Exception as error:
            print("Rust media unavailable; original controls retained:", type(error).__name__, file=sys.stderr, flush=True)
