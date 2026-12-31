"""Explicit, ephemeral screen awareness for a paired panel or local preview.

Only the Windows PC captures pixels. The model endpoint is an explicitly
configured loopback OpenAI-compatible vision server; the companion never
uploads screenshots to a cloud service or writes captures to disk.
"""
from __future__ import annotations

from array import array
import base64
import asyncio
import ctypes
from dataclasses import dataclass
from io import BytesIO
import json
import re
import secrets
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from integration_store import ProtectedStore

WIDTH = 220
HEIGHT = 124
PREVIEW_BYTES = WIDTH * HEIGHT * 2
EXPIRES_IN = 60
MAX_JPEG_BYTES = 400_000
MAX_RESPONSE_BYTES = 65_536
MAX_SCREEN_PIXELS = 33_554_432
MAX_IMAGE_SIZE = (1920, 1080)
TARGETS = frozenset(("primary", "active", "all"))
MAX_QUESTION = 1500
MAX_ANSWER = 2500
DEFAULT_BASE = "http://127.0.0.1:1234/v1"
MODEL_PATTERN = re.compile(r"[A-Za-z0-9_.:/-]{1,128}")
HANDLE_PATTERN = re.compile(r"[0-9a-f]{32}")
# Keep screen requests out of Buddy's own service/auth ports. Those could relay
# to a cloud account; vision must be a user-selected, separate local model.
RESERVED_PORTS = frozenset(range(8765, 8770))


class ScreenError(Exception):
    """A short, safe, user-facing diagnostic without screenshot content."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def normalize_base(base):
    if not isinstance(base, str) or len(base) > 100:
        raise ValueError("Use a local vision endpoint, e.g. http://127.0.0.1:1234/v1")
    try:
        url = urlsplit(base.strip())
        port = url.port
    except ValueError:
        raise ValueError("Invalid local vision endpoint") from None
    if (url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost")
            or not port or port in RESERVED_PORTS
            or url.username is not None or url.password is not None
            or url.path.rstrip("/") != "/v1" or url.query or url.fragment):
        raise ValueError("Vision needs a separate loopback HTTP /v1 endpoint")
    # Avoid DNS (including a modified localhost resolver).
    return f"http://127.0.0.1:{port}/v1"


def _configuration(enabled, base, model):
    if type(enabled) is not bool:
        raise ValueError("Choose whether to enable screen awareness")
    base = normalize_base(base or DEFAULT_BASE)
    if not isinstance(model, str) or (model and not MODEL_PATTERN.fullmatch(model)):
        raise ValueError("Enter a local vision model ID (up to 128 characters)")
    if enabled and not model:
        raise ValueError("Enter a vision-capable local model ID first")
    return {"enabled": enabled, "base": base, "model": model}


def load_config(store=None):
    """Returns only private host settings. Invalid/unreadable config is off."""
    try:
        doc = (store if store is not None else ProtectedStore("screen")).load()
        return _configuration(doc.get("enabled", False), doc.get("base", DEFAULT_BASE),
                              doc.get("model", ""))
    except (OSError, ValueError, RuntimeError, TypeError, AttributeError):
        # Decryption failures, legacy/malformed files, and unavailable Windows
        # protected storage must never turn capture on.
        return {"enabled": False, "base": DEFAULT_BASE, "model": ""}


def save_config(enabled, base, model, store=None):
    """Called by the local host UI only, not exposed as a network route."""
    if isinstance(model, str):
        model = model.strip()
    if enabled is False:
        # Disabling is always possible, even if the user currently has an
        # invalid endpoint/model typed into the manager. Never leave capture
        # enabled merely because an unrelated field could not be validated.
        try:
            cfg = _configuration(False, base, model)
        except ValueError:
            cfg = _configuration(False, DEFAULT_BASE, "")
    else:
        cfg = _configuration(enabled, base, model)
    (store if store is not None else ProtectedStore("screen")).save(cfg)
    return cfg


class _MonitorInfo(ctypes.Structure):
    from ctypes import wintypes as _w
    _fields_ = [("size", _w.DWORD), ("monitor", _w.RECT),
                ("work", _w.RECT), ("flags", _w.DWORD)]


def active_display_bounds():
    """Find the focused window's display in physical pixels, not its title."""
    from ctypes import wintypes
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = wintypes.HWND
    user.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user.MonitorFromWindow.restype = wintypes.HANDLE
    user.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MonitorInfo)]
    user.GetMonitorInfoW.restype = wintypes.BOOL
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        raise ScreenError(503, "No focused Windows display; choose Primary or All")
    monitor = user.MonitorFromWindow(hwnd, 0)  # No silent fallback to another monitor.
    info = _MonitorInfo()
    info.size = ctypes.sizeof(info)
    if not monitor or not user.GetMonitorInfoW(monitor, ctypes.byref(info)):
        raise ScreenError(503, "Cannot locate focused display; choose Primary or All")
    rect = info.monitor
    return (rect.left, rect.top, rect.right, rect.bottom)


def capture_display(target="primary"):
    if target not in TARGETS:
        raise ScreenError(400, "Choose Primary, Active or All displays")
    if sys.platform != "win32":
        raise ScreenError(503, "Screen capture requires a signed-in Windows desktop")
    from PIL import ImageGrab
    restore_dpi = None
    try:
        # GetMonitorInfo and Pillow's all-screens capture use physical pixels
        # including negative monitor origins. Set only this thread's DPI
        # context, then restore it (never modify system settings).
        user = ctypes.WinDLL("user32", use_last_error=True)
        set_context = getattr(user, "SetThreadDpiAwarenessContext", None)
        if set_context is not None:
            set_context.argtypes = [ctypes.c_void_p]
            set_context.restype = ctypes.c_void_p
            old = set_context(ctypes.c_void_p(-4))
            if old:
                restore_dpi = lambda: set_context(old)
        if target in ("primary", "all"):
            width, height = (user.GetSystemMetrics(0), user.GetSystemMetrics(1)) if target == "primary" else (user.GetSystemMetrics(78), user.GetSystemMetrics(79))
            if width <= 0 or height <= 0 or width * height > MAX_SCREEN_PIXELS:
                raise ScreenError(413, "Display is too large; choose a single display")
            return ImageGrab.grab(all_screens=target == "all")
        bounds = active_display_bounds()
        if (bounds[2]-bounds[0])*(bounds[3]-bounds[1]) > MAX_SCREEN_PIXELS:
            raise ScreenError(413, "Selected display is too large")
        return ImageGrab.grab(bbox=bounds, all_screens=True)
    except ScreenError:
        raise
    except Exception:
        raise ScreenError(503, "Unable to capture the selected Windows display") from None
    finally:
        if restore_dpi:
            restore_dpi()


def capture_primary():
    """Compatibility helper for existing integrations and tests."""
    return capture_display("primary")


def _validated_rgb(image, size):
    from PIL import Image
    if not image or image.width <= 0 or image.height <= 0 or image.width * image.height > MAX_SCREEN_PIXELS:
        raise ScreenError(413, "Screen dimensions exceed the capture limit")
    rgb = image.convert("RGB")
    rgb.thumbnail(size, Image.Resampling.LANCZOS)
    return rgb


def _jpeg(rgb):
    from PIL import Image
    # Scale down only when compression cannot fit the size limit. A detailed
    # review displays the final JPEG itself, not the original image.
    for size in ((1920,1080), (1600,900), (1280,720)):
        rgb.thumbnail(size, Image.Resampling.LANCZOS)
        for quality in (86,72,56,40,30):
            with BytesIO() as out:
                rgb.save(out, format="JPEG", quality=quality, optimize=True)
                data=out.getvalue()
            if 0 < len(data) <= MAX_JPEG_BYTES:
                return data
    raise ScreenError(413, "Screen image exceeds the capture limit")


def encode_frame(image):
    """Panel JPEG derives only from the exact RGB565 pixels shown for review.

    The low-resolution bitmapped review must not conceal finer text that the
    model would receive. For detailed on-PC review use DetailedReview instead.
    """
    from PIL import Image, ImageOps
    rgb = _validated_rgb(image, (WIDTH, HEIGHT))
    try:
        canvas = Image.new("RGB", (WIDTH, HEIGHT), (8, 8, 12))
        try:
            canvas.paste(rgb, ((WIDTH - rgb.width) // 2, (HEIGHT - rgb.height) // 2))
            data = canvas.get_flattened_data() if hasattr(canvas, "get_flattened_data") else canvas.getdata()
            pixels = array("H", (((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
                                 for r, g, b in data))
            # Decode precisely the reviewed 16-bit display pixels, including
            # letterbox padding, to prevent conveying unseen source detail.
            restored = bytes(component for v in pixels for component in
                         (((v >> 11) & 31) * 255 // 31,
                          ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31))
            model_image = Image.frombytes("RGB", (WIDTH, HEIGHT), restored)
            try:
                jpeg = _jpeg(model_image)
            finally:
                model_image.close()
            if sys.byteorder != "little":
                pixels.byteswap()
            preview = pixels.tobytes()
        finally:
            canvas.close()
        return preview, jpeg
    finally:
        rgb.close()


def encode_detailed(image):
    """Exact, bounded JPEG for the local PC manager only (never panel routes)."""
    rgb = _validated_rgb(image, MAX_IMAGE_SIZE)
    try:
        return _jpeg(rgb)
    finally:
        rgb.close()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        # Never forward a screenshot (including on a 307/308) to another
        # endpoint, even on localhost.
        return None


def local_vision_status(base, model):
    """Explicit setup check; never captures pixels or sends an image."""
    base = normalize_base(base)
    if not isinstance(model, str) or not MODEL_PATTERN.fullmatch(model):
        raise ValueError("Enter the exact local vision model ID first")
    request = Request(base + "/models", headers={"Accept": "application/json"})
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=3) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("Model list too large")
        models = json.loads(raw)["data"]
        if not isinstance(models, list):
            raise ValueError("Invalid model list")
        ids = {row.get("id") for row in models if isinstance(row, dict) and isinstance(row.get("id"), str)}
    except HTTPError as error:
        code = error.code
        error.close()
        if code in (401, 403):
            return "Local server denied the model-list request. Check its local settings."
        if code in (404, 405):
            return "Local server reached, but it does not expose a model list. Verify the ID."
        return "Local server declined the model-list request. Check its local settings."
    except (URLError, OSError, TimeoutError):
        return "Local vision server is offline. Start it and check the loopback port."
    except (ValueError, KeyError, TypeError):
        return "Local server returned an invalid model list. Check its OpenAI-compatible API."
    if model not in ids:
        return "Local server is reachable, but the selected model is not listed. Load it or correct its ID."
    return "Local model is listed. Image support will be checked on an explicitly reviewed capture."


def local_vision_answer(base, model, question, jpg):
    """Call only the configured loopback model; no proxies/redirects/auth tokens."""
    base = normalize_base(base)
    if not MODEL_PATTERN.fullmatch(model):
        raise ScreenError(400, "Invalid local vision model ID")
    if not isinstance(jpg, bytes) or not 0 < len(jpg) <= MAX_JPEG_BYTES:
        raise ScreenError(400, "Invalid screen image")
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": question},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," +
              base64.b64encode(jpg).decode("ascii")}}
        ]}],
        "stream": False,
        "max_tokens": 700,
    }
    request = Request(base + "/chat/completions",
                      data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                      headers={"Content-Type": "application/json",
                               "Accept": "application/json"},
                      method="POST")
    try:
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(request, timeout=35) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ScreenError(413, "Local vision reply was too large")
        doc = json.loads(raw)
        text = doc["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Empty or invalid answer")
    except HTTPError as error:
        # Never echo provider response bodies, which may contain private input.
        status = error.code
        error.close()
        if status in (400, 404, 422):
            raise ScreenError(503, "Load a vision-capable local model and check its ID") from None
        if status in (401, 403):
            raise ScreenError(403, "Local vision server denied this request") from None
        if status == 429:
            raise ScreenError(429, "Local vision model is busy; try again") from None
        raise ScreenError(503, "Local vision model declined the request") from None
    except (URLError, OSError, TimeoutError):
        raise ScreenError(503, "Local vision server is offline or did not respond") from None
    except (ValueError, KeyError, IndexError, TypeError):
        raise ScreenError(503, "Local model did not return a valid vision answer") from None
    return text.strip()[:MAX_ANSWER]


@dataclass
class Snapshot:
    handle: str
    deadline: float
    preview: bytes
    jpeg: bytes
    config: dict
    target: str
    previewed: bool = False


class ScreenAwareness:
    """One in-memory reviewable snapshot, owned by the PC service.

    The caller must authenticate the peer (local or paired USB/LAN) before
    dispatching these routes. Merely enabling the setting does not capture.
    """

    def __init__(self, store=None, grab=None, answer=None, clock=None,
                 timer_factory=None, grab_display=None):
        self.store = store
        self.grab = grab if grab is not None else capture_primary
        self.grab_display = grab_display if grab_display is not None else capture_display
        self.answer = answer if answer is not None else local_vision_answer
        self.clock = clock if clock is not None else time.monotonic
        self.timer_factory = timer_factory if timer_factory is not None else threading.Timer
        self._lock = threading.Lock()
        self._operation = threading.Lock()
        self._snapshot = None
        self._timer = None

    def _clear_locked(self):
        timer, self._timer = self._timer, None
        if timer is not None:
            timer.cancel()
        self._snapshot = None

    def _expire(self, handle):
        with self._lock:
            if self._snapshot is not None and self._snapshot.handle == handle:
                self._clear_locked()

    def clear(self):
        with self._lock:
            self._clear_locked()

    def status(self):
        cfg = load_config(self.store)
        with self._lock:
            if self._snapshot is not None and (not cfg["enabled"] or self._snapshot.config != cfg
                    or self.clock() >= self._snapshot.deadline):
                self._clear_locked()
        return {"enabled": cfg["enabled"], "ready": cfg["enabled"] and bool(cfg["model"]),
                "width": WIDTH, "height": HEIGHT}

    def _enabled(self):
        cfg = load_config(self.store)
        if not cfg["enabled"]:
            self.clear()
            raise ScreenError(403, "Turn on Screen awareness in BOER PC setup")
        return cfg

    def _checked_locked(self, handle, cfg):
        snapshot = self._snapshot
        if snapshot is None or self.clock() >= snapshot.deadline or snapshot.config != cfg:
            self._clear_locked()
            raise ScreenError(410, "Screen preview expired; capture again")
        if not secrets.compare_digest(snapshot.handle, handle):
            raise ScreenError(404, "Screen preview not found")
        return snapshot

    def _capture(self, body):
        if set(body) not in (set(), {"target"}):
            raise ScreenError(400, "Choose Primary, Active or All displays")
        target = body.get("target", "primary")
        if not isinstance(target, str) or target not in TARGETS:
            raise ScreenError(400, "Choose Primary, Active or All displays")
        cfg = self._enabled()
        if not self._operation.acquire(blocking=False):
            raise ScreenError(409, "Screen capture or vision request already in progress")
        try:
            # Starting a new explicit capture replaces the previous snapshot.
            self.clear()
            image = self.grab() if target == "primary" else self.grab_display(target)
            try:
                preview, jpeg = encode_frame(image)
            finally:
                if image is not None:
                    image.close()
            if load_config(self.store) != cfg:
                raise ScreenError(403, "Screen awareness configuration changed")
            handle = secrets.token_hex(16)
            with self._lock:
                self._snapshot = Snapshot(handle, self.clock() + EXPIRES_IN, preview, jpeg, cfg, target)
                self._timer = self.timer_factory(EXPIRES_IN, self._expire, args=(handle,))
                self._timer.daemon = True
                self._timer.start()
            return {"handle": handle, "expires_in": EXPIRES_IN, "width": WIDTH, "height": HEIGHT,
                    "target": target}
        finally:
            self._operation.release()

    def _preview(self, handle):
        cfg = self._enabled()
        with self._lock:
            snapshot = self._checked_locked(handle, cfg)
            # The panel must retrieve the preview before a reviewed ask.
            # The panel UI itself must show it and require a separate tap.
            snapshot.previewed = True
            return snapshot.preview

    def _ask(self, body):
        if set(body) != {"handle", "question", "reviewed"} or body["reviewed"] is not True:
            raise ScreenError(400, "Review the screenshot before asking")
        handle, question = body["handle"], body["question"]
        if not isinstance(handle, str) or not HANDLE_PATTERN.fullmatch(handle):
            raise ScreenError(400, "Invalid screen preview handle")
        if not isinstance(question, str) or not 0 < len(question.strip()) <= MAX_QUESTION:
            raise ScreenError(400, "Enter a screen question (up to 1500 characters)")
        if len(question) > MAX_QUESTION or len(question.encode("utf-8", errors="replace")) > 6000:
            raise ScreenError(400, "Screen question is too long")
        cfg = self._enabled()
        if not self._operation.acquire(blocking=False):
            raise ScreenError(409, "Screen capture or vision request already in progress")
        try:
            with self._lock:
                snapshot = self._checked_locked(handle, cfg)
                if not snapshot.previewed:
                    raise ScreenError(409, "Open and review the screen preview first")
                # Single use, even if the model fails. A separate capture is
                # required for another question; no network retry or reuse.
                jpeg = snapshot.jpeg
                self._clear_locked()
            if load_config(self.store) != cfg:
                raise ScreenError(403, "Screen awareness configuration changed")
            answer = self.answer(cfg["base"], cfg["model"], question.strip(), jpeg)
            if not isinstance(answer, str) or not answer.strip():
                raise ScreenError(503, "Local vision model did not return an answer")
            return {"answer": answer.strip()[:MAX_ANSWER]}
        finally:
            self._operation.release()

    def _discard(self, body):
        if set(body) != {"handle"} or not isinstance(body["handle"], str) or not HANDLE_PATTERN.fullmatch(body["handle"]):
            raise ScreenError(400, "Invalid screen preview handle")
        # Closing a stale preview is harmless; never discard a newer capture.
        with self._lock:
            snapshot = self._snapshot
            if snapshot is not None and secrets.compare_digest(snapshot.handle, body["handle"]):
                self._clear_locked()
        return {"discarded": True}

    def handle(self, method, path, body):
        """Return (HTTP status, dict or raw RGB565 bytes), or None for other routes."""
        if not isinstance(path, str) or not path.startswith("/screen/"):
            return None
        try:
            if method == "GET" and path == "/screen/status":
                return 200, self.status()
            if method == "GET" and path.startswith("/screen/preview/"):
                handle = path.removeprefix("/screen/preview/")
                if HANDLE_PATTERN.fullmatch(handle):
                    return 200, self._preview(handle)
            if method == "POST" and isinstance(body, dict):
                if path == "/screen/capture":
                    return 200, self._capture(body)
                if path == "/screen/ask":
                    return 200, self._ask(body)
                if path == "/screen/discard":
                    return 200, self._discard(body)
            raise ScreenError(404, "Unknown screen action")
        except ScreenError as error:
            return error.status, {"error": str(error)}
        except Exception:
            # Never include upstream data, exception text or desktop paths in
            # a response/log: those may contain confidential captured content.
            return 503, {"error": "Screen awareness failed; check the local PC setup"}


class DetailedReview:
    """Local GUI review of the exact high-detail JPEG, no network endpoint.

    Owns at most one snapshot with a 60-second timer. Only the Windows PC
    manager constructs this class. No panel route can retrieve the JPEG.
    """
    def __init__(self, store=None, grab=None, answer=None, clock=None, timer_factory=None):
        self.store=store
        self.grab=grab or capture_display
        self.answer=answer or local_vision_answer
        self.clock=clock or time.monotonic
        self.timer_factory=timer_factory or threading.Timer
        self._lock=threading.Lock()
        self._snapshot=None
        self._timer=None
        self._viewed=False
        self._generation=0

    def _clear(self):
        self._generation+=1
        if self._timer is not None:
            self._timer.cancel()
            self._timer=None
        self._snapshot=None
        self._viewed=False

    def clear(self):
        with self._lock:
            self._clear()

    def _expire(self,generation):
        with self._lock:
            if generation==self._generation:
                self._clear()

    def _checked(self):
        cfg=load_config(self.store)
        if self._snapshot is None:
            raise ScreenError(410, "Detailed preview expired; capture again")
        deadline,jpeg,original=self._snapshot
        if self.clock()>=deadline or cfg!=original or not cfg["enabled"]:
            self._clear()
            raise ScreenError(410, "Detailed preview expired or settings changed")
        return jpeg,cfg

    def capture(self,target):
        if not isinstance(target,str) or target not in TARGETS:
            raise ScreenError(400,"Choose Primary, Active or All displays")
        with self._lock:
            self._clear()
            cfg=load_config(self.store)
            if not cfg["enabled"]:
                raise ScreenError(403,"Enable Screen awareness in the PC manager")
            image=self.grab(target)
            try:
                jpeg=encode_detailed(image)
            finally:
                image.close()
            if load_config(self.store)!=cfg:
                raise ScreenError(403,"Screen awareness configuration changed")
            self._snapshot=(self.clock()+EXPIRES_IN,jpeg,cfg)
            self._timer=self.timer_factory(EXPIRES_IN,self._expire,args=(self._generation,))
            self._timer.daemon=True
            self._timer.start()

    def preview(self):
        with self._lock:
            jpeg,_=self._checked()
            self._viewed=True
            return jpeg

    def ask(self,question,reviewed):
        if reviewed is not True:
            raise ScreenError(400,"Review the exact image and approve it first")
        if not isinstance(question,str) or not 0<len(question.strip()) or len(question)>MAX_QUESTION:
            raise ScreenError(400,"Enter a screen question (up to 1500 characters)")
        with self._lock:
            jpeg,cfg=self._checked()
            if not self._viewed:
                raise ScreenError(409,"Review the detailed screenshot first")
            self._clear()
        if load_config(self.store)!=cfg:
            raise ScreenError(403,"Screen awareness configuration changed")
        result=self.answer(cfg["base"],cfg["model"],question.strip(),jpeg)
        if not isinstance(result,str) or not result.strip():
            raise ScreenError(503,"Local vision model did not return an answer")
        return result.strip()[:MAX_ANSWER]


def local_screen_text(jpg):
    """Windows OCR; no HTTP, storage, logs, history or clipboard."""
    if sys.platform != "win32":
        raise ScreenError(503, "Offline screen text requires Windows.")
    if not isinstance(jpg, bytes) or not 0 < len(jpg) <= MAX_JPEG_BYTES:
        raise ScreenError(400, "Invalid reviewed image")
    from PIL import Image
    try:
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
        import winrt.windows.foundation
        import winrt.windows.foundation.collections
        import winrt.windows.globalization
        import winrt.windows.storage.streams
    except ImportError:
        raise ScreenError(503, "Windows text recognition is unavailable in this build.") from None

    async def recognize():
        engine=OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            raise ScreenError(503, "No Windows text recognition language is installed.")
        with Image.open(BytesIO(jpg)) as image:
            if image.format != "JPEG" or image.width*image.height > MAX_IMAGE_SIZE[0]*MAX_IMAGE_SIZE[1]:
                raise ScreenError(400, "Invalid reviewed image dimensions")
            with image.convert("RGBA") as pixels:
                pixels.thumbnail((OcrEngine.max_image_dimension, OcrEngine.max_image_dimension))
                with SoftwareBitmap(BitmapPixelFormat.BGRA8, pixels.width, pixels.height) as bitmap:
                    bitmap.copy_from_buffer(pixels.tobytes("raw", "BGRA"))
                    result=await asyncio.wait_for(engine.recognize_async(bitmap), timeout=15)
                    lines=[]
                    for line in result.lines:
                        text=line.text.strip()
                        if text: lines.append(text)
                        if sum(len(t)+1 for t in lines)>=MAX_ANSWER: break
                    return "\n".join(lines)[:MAX_ANSWER] or "No readable text detected in this image."
    try:
        return asyncio.run(recognize())
    except ScreenError:
        raise
    except Exception:
        raise ScreenError(503, "Windows could not read this image; check the installed OCR language.") from None


class LocalTextReview(DetailedReview):
    """Host GUI-only explicit OCR flow. No provider or persistent enable flag.

    The capture button itself is a one-time opt-in; review and explicit approval
    remain mandatory. This class is never instantiated by a network handler.
    """
    def __init__(self, grab=None, recognize=None, clock=None, timer_factory=None):
        super().__init__(grab=grab, clock=clock, timer_factory=timer_factory)
        self.recognize=recognize or local_screen_text

    def _checked(self):
        if self._snapshot is None or self.clock()>=self._snapshot[0]:
            self._clear()
            raise ScreenError(410, "Text preview expired; capture again")
        return self._snapshot[1], None

    def capture(self,target):
        if not isinstance(target,str) or target not in TARGETS:
            raise ScreenError(400,"Choose Primary, Active or All displays")
        with self._lock:
            self._clear()
            image=self.grab(target)
            try:
                jpeg=encode_detailed(image)
            finally:
                image.close()
            self._snapshot=(self.clock()+EXPIRES_IN,jpeg,None)
            self._timer=self.timer_factory(EXPIRES_IN,self._expire,args=(self._generation,))
            self._timer.daemon=True
            self._timer.start()

    def ask(self,question,reviewed):
        if reviewed is not True:
            raise ScreenError(400,"Review the exact image and approve text recognition first")
        with self._lock:
            jpeg,_=self._checked()
            if not self._viewed:
                raise ScreenError(409,"Review the detailed image first")
            self._clear()
        return self.recognize(jpeg)[:MAX_ANSWER]
