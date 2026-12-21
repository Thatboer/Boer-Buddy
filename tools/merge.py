"""Rebuild and verify a merged image after pio run. Uses PlatformIO's own esptool."""

from pathlib import Path
import os
import sys
import subprocess

root = Path(__file__).resolve().parents[1]
build = root / ".pio/build/crowpanel5"
out = root / "release"
out.mkdir(exist_ok=True)
packages = Path(
    os.getenv(
        "PLATFORMIO_PACKAGES_DIR",
        Path(os.getenv("PLATFORMIO_CORE_DIR", Path.home() / ".platformio"))
        / "packages",
    )
)
tool = packages / "tool-esptoolpy/esptool.py"
boot_data = packages / "framework-arduinoespressif32/tools/partitions/boot_app0.bin"
parts = {
    0: build / "bootloader.bin",
    0x8000: build / "partitions.bin",
    0xE000: boot_data,
    0x10000: build / "firmware.bin",
}
image = out / "BOER-CrowPanel5-full.bin"
args = [sys.executable, str(tool), "--chip", "esp32s3", "merge_bin", "-o", str(image)]
for address, path in parts.items():
    args.extend([hex(address), str(path)])
subprocess.run(args, check=True)
merged = image.read_bytes()
assert len(merged) <= 0x310000
for address, path in parts.items():
    raw = path.read_bytes()
    assert merged[address : address + len(raw)] == raw
    print(f"offset {address:#08x}  {len(raw):9d} bytes  {path.name} verified")
(out / "BOER-CrowPanel5-app.bin").write_bytes(parts[0x10000].read_bytes())
