"""Prepare an installer from the exact tested release artifact."""
from pathlib import Path
from build_store_msix import extract
import struct, sys

archive, sha, output = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
output.mkdir(parents=True, exist_ok=False)
extract(archive, output, sha)
# Keep the original payload and manifest. Add only the shortcut icon.
png = (Path(__file__).parent / "store-assets" / "Square44x44Logo.png").read_bytes()
w,h = struct.unpack(">II", png[16:24])
assert 0 < w <= 256 and 0 < h <= 256
(output / "Buddy.ico").write_bytes(struct.pack("<HHH",0,1,1)+struct.pack("<BBBBHHII",w%256,h%256,0,0,1,32,len(png),22)+png)
