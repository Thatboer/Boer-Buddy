"""Verify the exact CI-tested Windows package and prepare only a setup icon."""
from hashlib import file_digest
from pathlib import Path
import re
import struct
import sys
from PIL import Image

def verify_payload(root: Path) -> None:
    root = root.resolve(strict=True)
    expected = {}
    for line in (root / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        parts = name.split("/")
        if (not re.fullmatch(r"[0-9a-f]{64}", digest)
            or not all(p and p not in (".", "..") and "\\" not in p and ":" not in p for p in parts)
            or name in expected):
            raise ValueError(f"Invalid manifest entry: {name}")
        expected[name] = digest
    files = {}
    for item in root.rglob("*"):
        if item.is_symlink() or item.is_junction():
            raise ValueError(f"Linked payload file: {item}")
        if item.is_file() and item != root / "SHA256SUMS.txt":
            files[item.relative_to(root).as_posix()] = item
    if set(files) != set(expected):
        raise ValueError(f"Manifest coverage mismatch: missing={set(expected)-set(files)}, extra={set(files)-set(expected)}")
    for name, item in files.items():
        with item.open("rb") as source:
            if file_digest(source, "sha256").hexdigest() != expected[name]:
                raise ValueError(f"Checksum mismatch: {name}")
    for name in ("BOER-AI.exe", "BOER-PC.exe", "BOER-ChatGPT.exe", "BOER-Integrations.exe"):
        with (root/name).open("rb") as source:
            if source.read(2) != b"MZ":
                raise ValueError(f"Invalid executable: {name}")
    print(f"PASS: verified all {len(files)} tested Windows package files before installer compile")

def make_icon(output: Path) -> None:
    with Image.open(Path(__file__).parent / "store-assets" / "AppIcon.png") as source:
        image = source.convert("RGBA")
        image.save(output, format="ICO", sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
    with output.open("rb") as f:
        reserved, kind, count = struct.unpack("<HHH", f.read(6))
    if reserved != 0 or kind != 1 or count != 7:
        raise ValueError("Invalid generated icon")

if __name__ == "__main__":
    verify_payload(Path(sys.argv[1]))
    make_icon(Path(sys.argv[2]))
