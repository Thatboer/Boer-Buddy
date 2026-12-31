"""Build SHA-256 manifests for the Rust components embedded in BOER-PC.exe."""
import hashlib
import json
from pathlib import Path
import sys

def manifest(path, expected, output):
    blob = path.read_bytes()
    if path.name != expected or blob[:2] != b"MZ" or not 0 < len(blob) <= 32 * 1024 * 1024:
        raise ValueError("Invalid Windows native component")
    path.with_name(output).write_text(json.dumps({
        "abi": 1, "file": path.name, "size": len(blob),
        "sha256": hashlib.sha256(blob).hexdigest()
    }) + "\n", encoding="utf-8")


manifest(Path(sys.argv[1]), "boer_buddy_rust_link.dll", "native-core.json")
if len(sys.argv) > 2:
    manifest(Path(sys.argv[2]), "boer-buddy-rust-link.exe", "native-worker.json")
