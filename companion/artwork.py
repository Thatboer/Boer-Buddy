"""Bounded local conversion of OS-supplied media thumbnails for the RGB565 panel."""
from __future__ import annotations
from array import array
from io import BytesIO
import sys

SIZE = 220
BYTE_COUNT = SIZE * SIZE * 2
MAX_IMAGE_BYTES = 4 * 1024 * 1024

def panel_artwork(raw: bytes) -> bytes:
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
        pixels = array("H", (((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
                             for r, g, b in canvas.getdata()))
        if sys.byteorder != "little":
            pixels.byteswap()
        return pixels.tobytes()
