"""Build a SHA-256 manifest for the Rust DLL embedded in BOER-PC.exe."""
import hashlib
import json
from pathlib import Path
import sys

dll = Path(sys.argv[1])
blob = dll.read_bytes()
assert dll.name == "boer_buddy_rust_link.dll" and blob[:2] == b"MZ"
assert 0 < len(blob) <= 32 * 1024 * 1024
dll.with_name("native-core.json").write_text(json.dumps({
    "abi": 1, "file": dll.name, "size": len(blob),
    "sha256": hashlib.sha256(blob).hexdigest()
}) + "\n", encoding="utf-8")
