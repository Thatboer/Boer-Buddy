"""SHA-256 manifest of all delivered files, including bundled voice assets."""
from pathlib import Path
import hashlib
import sys

root=Path(sys.argv[1]).resolve()
manifest=root/"SHA256SUMS.txt"
files=[p for p in sorted(root.rglob("*")) if p.is_file() and p!=manifest]
with manifest.open("w",encoding="utf-8",newline="\n") as output:
    for path in files:
        with path.open("rb") as source:
            digest=hashlib.file_digest(source,"sha256").hexdigest()
        output.write(f"{digest}  {path.relative_to(root).as_posix()}\n")
size=sum(p.stat().st_size for p in files)
print(f"Package manifest: {len(files)} files, {size:,} uncompressed bytes")
