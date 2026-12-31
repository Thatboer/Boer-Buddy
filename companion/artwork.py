"""Bounded local conversion of OS-supplied media thumbnails for the RGB565 panel."""
from __future__ import annotations
from array import array
from io import BytesIO
import sys

SIZE = 220
BYTE_COUNT = SIZE * SIZE * 2
MAX_IMAGE_BYTES = 4 * 1024 * 1024

def panel_artwork(raw: bytes, native=None) -> bytes:
    """Decode an image, keep its full aspect ratio, and return little-endian RGB565."""
    from PIL import Image, ImageOps
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Artwork size outside limit")
    with Image.open(BytesIO(raw)) as image:
        if image.width * image.height > 16_777_216:
            raise ValueError("Artwork dimensions outside limit")
        image = ImageOps.exif_transpose(image).convert("RGB")
        photo = ImageOps.contain(image, (SIZE, SIZE), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (SIZE, SIZE), (25, 15, 42))
        canvas.paste(photo, ((SIZE - photo.width) // 2, (SIZE - photo.height) // 2))
        if native is not None:
            try:
                result=native(canvas.tobytes())
                if len(result)==BYTE_COUNT:return result
            except Exception:
                pass  # Retain original conversion if native core unavailable.
        pixels = array("H", (((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
                             for r, g, b in canvas.getdata()))
        if sys.byteorder != "little":
            pixels.byteswap()
        return pixels.tobytes()


class NativeArtwork:
    """Use only a caller-verified packaged core; no arbitrary DLL discovery."""
    def __init__(self,library):
        import ctypes
        self.dll=ctypes.CDLL(str(library))
        self.fn=self.dll.boer_artwork_rgb565
        self.fn.argtypes=[ctypes.c_char_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_size_t]
        self.fn.restype=ctypes.c_size_t
    def __call__(self,rgb):
        import ctypes
        if len(rgb)!=SIZE*SIZE*3:raise ValueError("Invalid RGB artwork size")
        out=ctypes.create_string_buffer(BYTE_COUNT)
        if self.fn(rgb,len(rgb),out,BYTE_COUNT)!=BYTE_COUNT:
            raise ValueError("Native artwork conversion failed")
        return out.raw
