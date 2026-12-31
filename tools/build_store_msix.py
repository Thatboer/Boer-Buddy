"""Construct an unsigned Microsoft Store MSIX from a verified release ZIP.

The exact reserved Store identity is an explicit input; this tool never creates
a Store account, signs a package, installs it, submits it, or publishes it.
The synthetic identity is for package construction checks only.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

FOUNDATION = "http://schemas.microsoft.com/appx/manifest/foundation/windows10"
UAP = "http://schemas.microsoft.com/appx/manifest/uap/windows10"
UAP10 = "http://schemas.microsoft.com/appx/manifest/uap/windows10/10"
RESCAP = "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
for prefix, uri in (("", FOUNDATION), ("uap", UAP), ("uap10", UAP10), ("rescap", RESCAP)):
    ET.register_namespace(prefix, uri)
EXES = ("BOER-AI.exe", "BOER-PC.exe", "BOER-Integrations.exe", "BOER-ChatGPT.exe")
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "tools" / "store-assets"
TEST_NAME = "BOERBuddy.PackagingTest"
TEST_PUBLISHER = "CN=BOER Buddy CI Development Test"
TEST_DISPLAY = "BOER Buddy (CI test only)"
TEST_PUBLISHER_DISPLAY = "BOER Buddy CI Test"
MAX_ENTRIES = 4000
MAX_BYTES = 2 * 1024**3
SHA = re.compile(r"[0-9a-f]{64}")
RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?", re.IGNORECASE)
# The package builder owns these names. A ZIP cannot supply its own manifest,
# store metadata, SDK-generated package records, notices or branding.
STAGE_OWNED = {"assets", "licenses", "appxmanifest.xml", "storemanifest.xml",
               "appxblockmap.xml", "appxsignature.p7x", "[content_types].xml", "appxmetadata",
               "store-start-here.txt"}
SDK_RECORDS = {"[Content_Types].xml", "AppxBlockMap.xml", "AppxMetadata/CodeIntegrity.cat"}
NOTICE_FILES = {
    "BOER-Buddy-LICENSE.txt": ROOT / "LICENSE",
    "THIRD-PARTY.md": ROOT / "docs" / "THIRD_PARTY.md",
    "MinGW-notices.txt": ROOT / "docs" / "mingw-notices.txt",
    "LVGL-LICENSE.txt": ROOT / "vendor" / "lvgl" / "LICENCE.txt",
    "ArduinoJson-LICENSE.txt": ROOT / "vendor" / "ArduinoJson" / "LICENSE.txt",
}


def q(tag, ns=FOUNDATION):
    return f"{{{ns}}}{tag}"


def node(parent, tag, text=None, ns=FOUNDATION, **attrs):
    elem = ET.SubElement(parent, q(tag, ns), attrs)
    elem.text = text
    return elem


def manifest(name, publisher, publisher_display, version, display):
    package = ET.Element(q("Package"), {"IgnorableNamespaces": "uap uap10 rescap"})
    node(package, "Identity", Name=name, Publisher=publisher, Version=version, ProcessorArchitecture="x64")
    props = node(package, "Properties")
    node(props, "DisplayName", display)
    node(props, "PublisherDisplayName", publisher_display)
    node(props, "Description", "Personal desktop companion, focus timer, music and PC controls.")
    node(props, "Logo", r"Assets\StoreLogo.png")
    node(node(package, "Resources"), "Resource", Language="en-us")
    node(node(package, "Dependencies"), "TargetDeviceFamily", Name="Windows.Desktop",
         MinVersion="10.0.19041.0", MaxVersionTested="10.0.26100.0")
    apps = node(package, "Applications")
    app = node(apps, "Application", Id="Buddy", Executable=EXES[0],
               **{q("RuntimeBehavior", UAP10): "packagedClassicApp", q("TrustLevel", UAP10): "mediumIL"})
    node(app, "VisualElements", ns=UAP, DisplayName=display,
         Description="Meet your customizable desktop companion.",
         BackgroundColor="#171124", Square150x150Logo=r"Assets\Square150x150Logo.png",
         Square44x44Logo=r"Assets\Square44x44Logo.png")
    node(node(package, "Capabilities"), "Capability", ns=RESCAP, Name="runFullTrust")
    ET.indent(package)
    return ET.tostring(package, encoding="utf-8", xml_declaration=True)


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def safe_path(name, *, directory=False):
    """One unambiguous, relative Windows-safe path, never an alternate stream."""
    if directory and name.endswith("/"):
        name = name[:-1]
    parts = name.split("/")
    if not all(p and p not in (".", "..") and not p.endswith((".", " "))
               and not RESERVED.fullmatch(p)
               and not re.search(r'[<>:"\\|?*\x00-\x1f\x7f]', p)
               for p in parts):
        raise ValueError(f"Unsafe package path: {name!r}")
    return parts


def archive_entries(archive):
    """Validate the entire ZIP namespace before extracting anything."""
    entries = archive.infolist()
    if len(entries) > MAX_ENTRIES or sum(i.file_size for i in entries) > MAX_BYTES:
        raise ValueError("Archive file-count or expanded-size limit exceeded")
    nodes, explicit = {}, set()
    files = []
    for item in entries:
        parts = safe_path(item.orig_filename, directory=item.is_dir())
        if item.orig_filename != item.filename:
            raise ValueError("ZIP filename was normalized by the platform")
        if parts[0].casefold() in STAGE_OWNED:
            raise ValueError("Input ZIP contains a package-owned path")
        kind = stat.S_IFMT(item.external_attr >> 16)
        if kind not in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG) or item.flag_bits & 1:
            raise ValueError("Linked, special or encrypted ZIP entry")
        for count in range(1, len(parts) + 1):
            path = "/".join(parts[:count])
            key = path.casefold()
            is_file = count == len(parts) and not item.is_dir()
            if key in nodes and nodes[key] != (path, is_file):
                raise ValueError(f"Colliding ZIP path: {path}")
            nodes[key] = (path, is_file)
        key = "/".join(parts).casefold()
        if key in explicit:
            raise ValueError(f"Duplicate ZIP path: {item.filename}")
        explicit.add(key)
        if not item.is_dir():
            files.append((item, "/".join(parts)))
    return files


def verify_pe_x64(path):
    # Only a format/architecture check. Never load or execute input code here.
    with path.open("rb") as f:
        header = f.read(64)
        if len(header) != 64 or header[:2] != b"MZ":
            raise ValueError(f"Invalid PE executable: {path.name}")
        offset = struct.unpack_from("<I", header, 60)[0]
        if not 64 <= offset <= path.stat().st_size - 26:
            raise ValueError(f"Invalid PE header offset: {path.name}")
        f.seek(offset)
        pe = f.read(26)
        if pe[:4] != b"PE\0\0" or pe[4:6] != b"\x64\x86" or pe[24:26] != b"\x0b\x02":
            raise ValueError(f"Not an x64 PE32+ executable: {path.name}")


def read_manifest(dest):
    listed, folded = {}, set()
    for line in (dest / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        checksum, sep, name = line.partition("  ")
        if not sep or not SHA.fullmatch(checksum):
            raise ValueError("Invalid internal SHA-256 manifest entry")
        safe_path(name)
        if name.casefold() in folded or name.casefold() == "sha256sums.txt":
            raise ValueError("Duplicate/self-referencing internal manifest entry")
        folded.add(name.casefold())
        listed[name] = checksum
    actual = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
    if actual != set(listed) | {"SHA256SUMS.txt"}:
        raise ValueError("Internal manifest does not cover the input ZIP")
    for name, checksum in listed.items():
        if digest(dest / name) != checksum:
            raise ValueError(f"Internal manifest mismatch: {name}")
    for name in EXES:
        if name not in listed:
            raise ValueError(f"Missing executable: {name}")
        verify_pe_x64(dest / name)
    engines = [p for p in listed if p.startswith("voice-packs/") and p.endswith("/.installed.json")]
    if len(engines) < 2 or "VOICE-LICENSES.md" not in listed:
        raise ValueError("Missing bundled voice integrity metadata or license notices")
    return listed


def extract(zip_path, dest, sha):
    if not SHA.fullmatch(sha.lower()) or digest(zip_path) != sha.lower():
        raise ValueError("Input archive SHA-256 mismatch")
    if any(dest.iterdir()):
        raise ValueError("Input extraction directory must be empty")
    with zipfile.ZipFile(zip_path) as archive:
        for item, name in archive_entries(archive):
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item) as source, target.open("xb") as out:
                shutil.copyfileobj(source, out, 1024 * 1024)
    return read_manifest(dest)


def sdk_tool(name):
    sdk = Path(os.environ["ProgramFiles(x86)"]) / "Windows Kits" / "10" / "bin"
    choices = [p for p in sdk.glob(f"*/x64/{name}.exe") if re.fullmatch(r"\d+(\.\d+){3}", p.parent.parent.name)]
    if not choices:
        raise FileNotFoundError(f"Windows SDK {name}.exe not installed")
    return max(choices, key=lambda p: tuple(map(int, p.parent.parent.name.split("."))))


def make_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--sha256", required=True, help="Exact SHA-256 of the previously tested release ZIP")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--version", required=True, help="Store package version, not necessarily the product's semantic version")
    parser.add_argument("--test-identity", action="store_true", help="Construction-only; requires a .ci-only.msix output name")
    parser.add_argument("--name", help="Exact Package/Identity/Name from Product identity")
    parser.add_argument("--publisher", help="Exact Package/Identity/Publisher from Product identity")
    parser.add_argument("--publisher-display", help="Exact Properties/PublisherDisplayName from Product identity")
    parser.add_argument("--display", help="Exact reserved Store display name")
    return parser


def parse_args(argv=None):
    parser = make_parser()
    args = parser.parse_args(argv)
    if not SHA.fullmatch(args.sha256.lower()):
        parser.error("Pass the exact verified release-archive SHA-256.")
    if not re.fullmatch(r"\d+\.\d+\.\d+\.0", args.version) or any(int(x) > 65535 for x in args.version.split(".")) or int(args.version.split(".")[0]) == 0:
        parser.error("Store version has four parts, major > 0 and revision 0.")
    identity = ("name", "publisher", "publisher_display", "display")
    if args.test_identity:
        if any(getattr(args, field) is not None for field in identity):
            parser.error("Construction test must not impersonate a Store publisher.")
        args.name, args.publisher, args.publisher_display, args.display = TEST_NAME, TEST_PUBLISHER, TEST_PUBLISHER_DISPLAY, TEST_DISPLAY
        if not args.output.name.endswith(".ci-only.msix"):
            parser.error("Construction-only output must end in .ci-only.msix.")
    else:
        supplied = [getattr(args, f) for f in identity]
        if not all(v is not None and v == v.strip() and len(v) <= 256 and not re.search(r"[\x00-\x1f\x7f<>]", v) and v for v in supplied):
            parser.error("All four exact values from Partner Center are required; no placeholders or hidden whitespace.")
        sentinels = {v.casefold() for v in (TEST_NAME, TEST_PUBLISHER, TEST_DISPLAY, TEST_PUBLISHER_DISPLAY)}
        if any(v.casefold() in sentinels for v in supplied) or args.output.name.endswith(".ci-only.msix"):
            parser.error("Construction test identity cannot be used for Store submission.")
        if "=" not in args.publisher:
            parser.error("Publisher must be the full distinguished name from Product identity, not a display name.")
    if not re.fullmatch(r"[A-Za-z0-9.-]{3,50}", args.name):
        parser.error("Invalid package identity name.")
    if args.output.suffix.lower() != ".msix" or args.output.exists():
        parser.error("Output must be a new .msix file.")
    return args


def stage(args, staged):
    originals = extract(args.zip, staged, args.sha256)
    # This edition uses signed-by-Store future package installation, not Inno
    # setup or editable Python sources. Retain every original binary, runtime
    # resource (including hidden voice metadata), license and docs otherwise.
    if (staged / "companion").is_dir():
        shutil.rmtree(staged / "companion")
    for name in ("Start-CrowPanel-Link.ps1", "SHA256SUMS.txt"):
        (staged / name).unlink(missing_ok=True)
    assets = staged / "Assets"
    assets.mkdir()
    for name in ("StoreLogo.png", "Square150x150Logo.png", "Square44x44Logo.png"):
        shutil.copy2(ASSETS / name, assets / name)
    notices = staged / "licenses"
    notices.mkdir()
    for name, source in NOTICE_FILES.items():
        shutil.copy2(source, notices / name)
    # Preserve the original diagnostic START-HERE and add a separate note.
    (staged / "STORE-START-HERE.txt").write_text(
        "BOER Buddy Store packaging candidate.\n"
        "Do not install or distribute this unsigned file as a trusted application.\n"
        "A certified Microsoft Store build launches BOER Buddy from Start, uses per-user settings and automatically receives Store updates.\n"
        "The original portable START-HERE explains individual features, not how to install this MSIX.\n"
        "Keep Windows security enabled. Certification and real-device validation remain separate.\n",
        encoding="utf-8")
    (staged / "AppxManifest.xml").write_bytes(manifest(args.name, args.publisher,
                  args.publisher_display, args.version, args.display))
    kept = {name: checksum for name, checksum in originals.items()
            if not name.startswith("companion/") and name != "Start-CrowPanel-Link.ps1"}
    for name, checksum in kept.items():
        if digest(staged / name) != checksum:
            raise ValueError(f"Staging changed tested payload: {name}")
    print(f"Verified {len(originals)} source files; retained {len(kept)} source files unchanged.")
    return {p.relative_to(staged).as_posix(): digest(p) for p in staged.rglob("*") if p.is_file()}


def verify_packed(path, expected):
    with zipfile.ZipFile(path) as archive:
        packed = {}
        for item in archive.infolist():
            if item.is_dir():
                continue
            name = item.filename.replace("\\", "/")
            safe_path(name)
            if name.casefold() in (k.casefold() for k in packed):
                raise ValueError(f"Duplicate MSIX record: {name}")
            packed[name] = item
        if set(expected) - set(packed) or set(packed) - set(expected) - SDK_RECORDS:
            raise ValueError("SDK package file coverage differs from staged payload")
        if not {"AppxBlockMap.xml", "[Content_Types].xml"} <= set(packed):
            raise ValueError("Missing expected SDK-generated MSIX records")
        for name, checksum in expected.items():
            with archive.open(packed[name]) as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != checksum:
                    raise ValueError(f"MakeAppx changed {name}")
        blockmap = ET.fromstring(archive.read(packed["AppxBlockMap.xml"]))
        if blockmap.get("HashMethod") != "http://www.w3.org/2001/04/xmlenc#sha256":
            raise ValueError("MSIX block map does not use SHA-256")
        covered = {f.get("Name", "").replace("\\", "/") for f in blockmap
                   if f.tag.rsplit("}", 1)[-1] == "File"}
        if not set(expected) <= covered:
            raise ValueError("Block map does not cover all staged files")
        print(f"Verified all {len(expected)} staged files byte-for-byte and SHA-256 block map coverage.")


def main(argv=None):
    args = parse_args(argv)
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="boer-msix-", dir=output.parent) as folder:
        staged = Path(folder) / "stage"
        staged.mkdir()
        expected = stage(args, staged)
        candidate = Path(folder) / "unsigned.msix"
        # Never disable SDK validation or sign, install, or submit the package.
        subprocess.run([str(sdk_tool("makeappx")), "pack", "/d", str(staged), "/p", str(candidate)], check=True)
        verify_packed(candidate, expected)
        with output.open("xb") as out, candidate.open("rb") as source:
            try:
                shutil.copyfileobj(source, out, 1024 * 1024)
            except BaseException:
                out.close()
                output.unlink(missing_ok=True)
                raise
    print(f"UNSIGNED {'CONSTRUCTION-ONLY' if args.test_identity else 'STORE SUBMISSION CANDIDATE'}: {output.name} ({digest(output)})")


if __name__ == "__main__":
    main()
