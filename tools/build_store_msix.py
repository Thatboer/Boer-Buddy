"""Create an MSIX from a checksum-verified BOER Buddy portable release.
Test identity is intentionally distinct from the future Partner Center identity.
No signing keys or Store account credentials are required or accepted by this tool.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import shutil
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
ASSETS = Path(__file__).resolve().parent / "store-assets"
TEST_NAME = "BOERBuddy.PackagingTest"
TEST_PUBLISHER = "CN=BOER Buddy CI Development Test"


def q(tag, ns=FOUNDATION):
    return f"{{{ns}}}{tag}"


def node(parent, tag, text=None, ns=FOUNDATION, **attrs):
    elem = ET.SubElement(parent, q(tag, ns), attrs)
    elem.text = text
    return elem


def manifest(name, publisher, publisher_display, version, display, test_host=False):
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
    if test_host:
        diagnostics = node(apps, "Application", Id="Diagnostics", Executable="BOER-CI-Test.exe",
                           **{q("RuntimeBehavior", UAP10): "packagedClassicApp", q("TrustLevel", UAP10): "mediumIL"})
        node(diagnostics, "VisualElements", ns=UAP, DisplayName="CI diagnostics",
             Description="Development-only package tests", AppListEntry="none",
             BackgroundColor="#171124", Square150x150Logo=r"Assets\Square150x150Logo.png",
             Square44x44Logo=r"Assets\Square44x44Logo.png")
    node(node(package, "Capabilities"), "Capability", ns=RESCAP, Name="runFullTrust")
    ET.indent(package)
    return ET.tostring(package, encoding="utf-8", xml_declaration=True)


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def extract(zip_path, dest, sha):
    if digest(zip_path) != sha.lower():
        raise ValueError("Input archive SHA-256 mismatch")
    with zipfile.ZipFile(zip_path) as archive:
        paths = set()
        for item in archive.infolist():
            p = PurePosixPath(item.filename)
            if p.is_absolute() or ".." in p.parts or "\\" in item.filename or ":" in item.filename:
                raise ValueError(f"Unsafe ZIP path: {item.filename}")
            key = str(p).casefold()
            if key in paths:
                raise ValueError(f"Duplicate ZIP path: {item.filename}")
            paths.add(key)
        archive.extractall(dest)
    # The internal manifest covers every delivered file. Don't execute any input.
    listed = {}
    for line in (dest / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        sha, name = line.split("  ", 1)
        p = PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name:
            raise ValueError("Unsafe internal manifest path")
        if digest(dest / name) != sha:
            raise ValueError(f"Internal manifest mismatch: {name}")
        listed[name] = sha
    actual = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
    if actual != set(listed) | {"SHA256SUMS.txt"}:
        raise ValueError("Internal manifest does not cover the input ZIP")
    for name in EXES:
        if name not in listed:
            raise ValueError(f"Missing executable: {name}")
    required = [p for p in listed if p.startswith("voice-packs/") and p.endswith(".installed.json")]
    if len(required) < 2:
        raise ValueError("Missing bundled model integrity metadata")


def sdk_tool(name):
    sdk = Path(os.environ["ProgramFiles(x86)"]) / "Windows Kits" / "10" / "bin"
    choices = [p for p in sdk.glob(f"*/x64/{name}.exe") if re.fullmatch(r"\d+(\.\d+){3}", p.parent.parent.name)]
    if not choices:
        raise FileNotFoundError(f"Windows SDK {name}.exe not installed")
    return max(choices, key=lambda p: tuple(map(int, p.parent.parent.name.split("."))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--test-identity", action="store_true")
    parser.add_argument("--test-app-exe", type=Path, help="Test only: replace UI with newly compiled Store candidate")
    parser.add_argument("--test-host", type=Path, help="Test-only hidden activation host for packaged diagnostics")
    parser.add_argument("--name")
    parser.add_argument("--publisher")
    parser.add_argument("--publisher-display")
    parser.add_argument("--display", default="BOER Buddy")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", args.sha256):
        parser.error("Pass the exact public archive SHA256.")
    if not re.fullmatch(r"\d+\.\d+\.\d+\.0", args.version) or any(int(x) > 65535 for x in args.version.split(".")) or int(args.version.split(".")[0]) == 0:
        parser.error("Store version has four parts, major > 0 and revision 0.")
    if (args.test_app_exe or args.test_host) and not args.test_identity:
        parser.error("Real Store packages require the complete verified release ZIP, without binary replacement.")
    if args.test_identity:
        if any((args.name, args.publisher, args.publisher_display)):
            parser.error("Test identity must not impersonate a real publisher.")
        args.name, args.publisher, args.publisher_display = TEST_NAME, TEST_PUBLISHER, "BOER Buddy CI Test"
        args.display = "BOER Buddy (CI test)"
    elif not all((args.name, args.publisher, args.publisher_display)):
        parser.error("Use the exact three identity fields from Partner Center.")
    if not re.fullmatch(r"[A-Za-z0-9.-]{3,50}", args.name):
        parser.error("Invalid package identity name.")
    if not args.test_identity and (args.name == TEST_NAME or args.publisher == TEST_PUBLISHER):
        parser.error("Test identity cannot be used for distribution.")
    if args.output.suffix.lower() != ".msix" or args.output.exists():
        parser.error("Output must be a new .msix file.")
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="boer-msix-stage-") as folder:
        staged = Path(folder)
        extract(args.zip, staged, args.sha256)
        if args.test_app_exe:
            if args.test_app_exe.read_bytes()[:2] != b"MZ":
                raise ValueError("Test app is not a Windows executable")
            shutil.copy2(args.test_app_exe, staged / EXES[0])
            print("CI prototype UI SHA-256:", digest(staged / EXES[0]))
        if args.test_host:
            if args.test_host.read_bytes()[:2] != b"MZ":
                raise ValueError("Test host is not a Windows executable")
            shutil.copy2(args.test_host, staged / "BOER-CI-Test.exe")
        # These development conveniences are redundant in the installed app;
        # frozen executables and all models, notices and docs remain intact.
        shutil.rmtree(staged / "companion")
        (staged / "Start-CrowPanel-Link.ps1").unlink()
        (staged / "SHA256SUMS.txt").unlink()
        assets = staged / "Assets"
        assets.mkdir()
        for file in ("StoreLogo.png", "Square150x150Logo.png", "Square44x44Logo.png"):
            shutil.copy2(ASSETS / file, assets / file)
        (staged / "AppxManifest.xml").write_bytes(manifest(args.name, args.publisher,
                    args.publisher_display, args.version, args.display, bool(args.test_host)))
        subprocess.run([str(sdk_tool("makeappx")), "pack", "/d", str(staged), "/p", str(args.output)], check=True)
        # Prove every packaged file survived SDK packing, including dot-prefixed
        # offline model metadata, and that no unintended file was added.
        with zipfile.ZipFile(args.output) as archive:
            shipped = {p.relative_to(staged).as_posix(): digest(p) for p in staged.rglob("*") if p.is_file()}
            packed = {n.replace("\\", "/"): n for n in archive.namelist()}
            for name, sha in shipped.items():
                if name not in packed:
                    raise ValueError(f"MakeAppx omitted {name}")
                with archive.open(packed[name]) as source:
                    if hashlib.file_digest(source, "sha256").hexdigest() != sha:
                        raise ValueError(f"MakeAppx changed {name}")
            print(f"Verified {len(shipped)} staged files in the MSIX, all exact.")
    print(f"Unsigned {'CI test' if args.test_identity else 'Partner Center'} package: {args.output.name} ({digest(args.output)})")


if __name__ == "__main__":
    main()
