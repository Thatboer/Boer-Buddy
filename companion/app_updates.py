"""Explicit, fail-closed BOER Buddy release checks and verified installer staging.

Only official GitHub release metadata is accepted. No background downloads,
arbitrary URLs, elevation requests or security-warning suppression.
"""
from __future__ import annotations

from dataclasses import dataclass
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, HTTPSHandler

CURRENT_VERSION = "0.39.0-rc.8"
API = "https://api.github.com/repos/Thatboer/Boer-Buddy/releases?per_page=100"
RELEASES = "https://github.com/Thatboer/Boer-Buddy/releases"
MAX_METADATA = 8 * 1024 * 1024
MAX_INSTALLER = 1024 * 1024 * 1024
READ_TIMEOUT = 12
DOWNLOAD_TIMEOUT = 600
# Populate ONLY after obtaining and verifying the actual production signing
# certificate out-of-band. Never learn pins from a downloaded release.
PUBLISHER_CERT_SHA256 = frozenset()
VERSION_RE = re.compile(r"v?(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})(?:-(preview|rc)\.(0|[1-9][0-9]{0,5}))?\Z")
LEGACY_RE = re.compile(r"buddy-build-(0|[1-9][0-9]{0,5})\Z")
SHA_RE = re.compile(r"sha256:([a-fA-F0-9]{64})\Z")


class UpdateError(ValueError):
    pass


class Cancelled(UpdateError):
    pass


def version_key(value):
    match = VERSION_RE.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise UpdateError("Unsupported version format")
    major, minor, patch, stage, serial = match.groups()
    return (int(major), int(minor), int(patch),
            {None: 2, "rc": 1, "preview": 0}[stage], int(serial or 0))


@dataclass(frozen=True)
class Release:
    version: str
    prerelease: bool
    notes: str
    page: str
    name: str | None
    url: str | None
    digest: str | None
    size: int | None


def select_release(data, channel="stable", current=CURRENT_VERSION):
    """Use only matching official installer assets. No downgrade, ever."""
    if channel not in {"stable", "rc"}:
        raise UpdateError("Unknown update channel")
    if not isinstance(data, list):
        raise UpdateError("Invalid release metadata")
    found = []
    for item in data:
        if not isinstance(item, dict) or item.get("draft") is not False:
            continue
        tag = item.get("tag_name")
        prerelease = item.get("prerelease")
        if not isinstance(tag, str) or type(prerelease) is not bool:
            continue
        legacy = LEGACY_RE.fullmatch(tag)
        if legacy:
            if not prerelease:
                continue  # Legacy build tags were published as previews.
            version = f"0.{legacy.group(1)}.0-preview.0"
            expected_name = f"BOER-Buddy-Setup-{legacy.group(1)}.exe"
        else:
            try:
                key = version_key(tag)
            except UpdateError:
                continue
            if prerelease != (key[3] != 2):
                continue  # Conflicting tag and GitHub channel: fail closed.
            version = tag.removeprefix("v")
            expected_name = f"BOER-Buddy-Setup-v{version}.exe"
        if prerelease and channel != "rc":
            continue
        key = version_key(version)
        page = RELEASES + "/tag/" + tag
        name = url = digest = size = None
        assets = item.get("assets")
        if isinstance(assets, list):
            matching = [a for a in assets if isinstance(a, dict) and a.get("name") == expected_name]
            if len(matching) == 1:
                asset = matching[0]
                expected_url = RELEASES + "/download/" + tag + "/" + expected_name
                sha = SHA_RE.fullmatch(str(asset.get("digest", "")))
                amount = asset.get("size")
                if (asset.get("state") == "uploaded" and asset.get("browser_download_url") == expected_url
                        and sha and type(amount) is int and 0 < amount <= MAX_INSTALLER):
                    name, url, digest, size = expected_name, expected_url, sha.group(1).lower(), amount
        notes = item.get("body")
        notes = (notes if isinstance(notes, str) else "")[:16000]
        found.append((key, Release(version, prerelease, notes, page, name, url, digest, size)))
    if not found:
        return "not-published", None
    newest = max(found, key=lambda pair: pair[0])
    if sum(key == newest[0] for key, _ in found) != 1:
        raise UpdateError("Ambiguous latest version")
    if newest[0] <= version_key(current):
        return "up-to-date", newest[1]
    return "available", newest[1]


def _trusted_url(url, *, api=False):
    try:
        p = urlsplit(url)
        allowed = {"api.github.com"} if api else {
            "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
        return (p.scheme == "https" and p.netloc in allowed and p.hostname in allowed
                and not p.username and not p.password and not p.fragment)
    except ValueError:
        return False


class _Redirect(HTTPRedirectHandler):
    def __init__(self, api=False):
        self.api = api

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self.api or not _trusted_url(newurl):
            raise UpdateError("Untrusted redirect blocked")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, *, api=False):
    if not _trusted_url(url, api=api):
        raise UpdateError("Untrusted release endpoint blocked")
    request = Request(url, headers={"User-Agent": "BOER-Buddy-Updater",
                                    "Accept": "application/vnd.github+json" if api else "application/octet-stream"})
    return build_opener(HTTPSHandler(context=ssl.create_default_context()), _Redirect(api)).open(
        request, timeout=READ_TIMEOUT)


def _cancel(cancel, deadline):
    if cancel.is_set():
        raise Cancelled("Update cancelled.")
    if time.monotonic() > deadline:
        raise UpdateError("Update timed out. Retry when your connection is stable.")


def check_release(channel, cancel, *, current=CURRENT_VERSION, opener=_open):
    deadline = time.monotonic() + 35
    chunks = bytearray()
    try:
        _cancel(cancel, deadline)
        with opener(API, api=True) as response:
            while True:
                _cancel(cancel, deadline)
                data = response.read1(65536)
                if not data:
                    break
                chunks.extend(data)
                if len(chunks) > MAX_METADATA:
                    raise UpdateError("Release metadata is too large.")
        _cancel(cancel, deadline)
        return select_release(json.loads(chunks), channel, current)
    except UpdateError:
        raise
    except (OSError, ValueError, UnicodeError):
        raise UpdateError("Unable to check official releases. Retry later.") from None


def store_install():
    """Check real Windows package identity (not a path-name heuristic)."""
    if sys.platform != "win32":
        return False
    length = ctypes.c_uint32(0)
    result = ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(length), None)
    return result != 15700  # APPMODEL_ERROR_NO_PACKAGE is the sole unpackaged case.


def signature_state(path):
    """Require Windows to validate Authenticode and match a pinned signer."""
    if sys.platform != "win32":
        return "Signature verification requires Windows."
    try:
        powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        # Pass the path in an environment variable, not executable PowerShell source.
        env = os.environ.copy()
        env["BOER_VERIFY_INSTALLER"] = str(path)
        script = ("$ErrorActionPreference='Stop';"
                  "$s=Get-AuthenticodeSignature -LiteralPath $env:BOER_VERIFY_INSTALLER;"
                  "$h='';if($s.SignerCertificate){"
                  "$h=[BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($s.SignerCertificate.RawData)).Replace('-','').ToLowerInvariant()};"
                  "[Console]::WriteLine(([PSCustomObject]@{status=$s.Status.ToString();fingerprint=$h}|ConvertTo-Json -Compress))")
        result = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
                                env=env, capture_output=True, timeout=20, check=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        record = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return "Windows signature verification unavailable."
    return classify_signature(record)


def publisher_ready():
    return bool(PUBLISHER_CERT_SHA256) and all(re.fullmatch(r"[0-9a-f]{64}",pin) for pin in PUBLISHER_CERT_SHA256)


def classify_signature(record):
    if not isinstance(record, dict):
        return "Invalid Windows signature result."
    if record.get("status") != "Valid":
        return "Installer is unsigned or Windows does not trust its signature."
    fingerprint = str(record.get("fingerprint", "")).lower()
    if not publisher_ready() or fingerprint not in PUBLISHER_CERT_SHA256:
        return "Publisher is not approved for BOER Buddy updates."
    return "Trusted"


@dataclass(frozen=True)
class Staged:
    release: Release
    path: Path
    state: str


def _verify_release_identity(release):
    """Reject forged, mismatched or downgraded records before any I/O."""
    if not isinstance(release, Release):
        raise UpdateError("No verifiable official installer is available.")
    try:
        key=version_key(release.version)
        if key<=version_key(CURRENT_VERSION) or release.prerelease != (key[3]!=2):
            raise UpdateError("No newer official installer is available.")
        if not release.page.startswith(RELEASES+"/tag/"):
            raise UpdateError("Untrusted release page")
        tag=release.page[len(RELEASES+"/tag/"):]
        if tag not in (release.version,"v"+release.version):
            # Old build previews are never newer than the current RC.
            raise UpdateError("Mismatched release tag")
        expected_name=f"BOER-Buddy-Setup-v{release.version}.exe"
        expected_url=f"{RELEASES}/download/{tag}/{expected_name}"
        if release.name!=expected_name or release.url!=expected_url:
            raise UpdateError("Mismatched official installer identity")
    except (TypeError,AttributeError):
        raise UpdateError("Invalid release identity") from None


def stage_installer(release, folder, cancel, progress=lambda *_: None, *, opener=_open, verifier=signature_state):
    """Download into a unique private staging directory; never execute."""
    if (not isinstance(release, Release) or release.url is None or release.digest is None
            or release.size is None or not release.name or not re.fullmatch(r"BOER-Buddy-Setup-(?:v?[0-9]+(?:\.[0-9]+){0,2}(?:-(?:rc|preview)\.[0-9]+)?)\.exe", release.name)
            or not _trusted_url(release.url) or not release.url.startswith(RELEASES + "/download/")
            or not re.fullmatch(r"[0-9a-f]{64}", release.digest)
            or type(release.size) is not int or not 0 < release.size <= MAX_INSTALLER):
        raise UpdateError("No verifiable official installer is available.")
    _verify_release_identity(release)
    if not publisher_ready():
        raise UpdateError("Publisher signing is not configured. No installer downloaded.")
    deadline = time.monotonic() + DOWNLOAD_TIMEOUT
    _cancel(cancel, deadline)
    directory = Path(tempfile.mkdtemp(prefix="boer-buddy-", dir=folder))
    partial = directory / (release.name + ".partial")
    final = directory / release.name
    try:
        total = 0
        digest = hashlib.sha256()
        with opener(release.url) as response, partial.open("xb") as stream:
            while True:
                _cancel(cancel, deadline)
                block = response.read1(256 * 1024)
                if not block:
                    break
                total += len(block)
                if total > release.size:
                    raise UpdateError("Installer exceeds the published size.")
                stream.write(block)
                digest.update(block)
                progress(total, release.size)
        _cancel(cancel, deadline)
        if total != release.size or digest.hexdigest() != release.digest:
            raise UpdateError("Installer SHA-256 or size mismatch. Download discarded.")
        if sys.platform == "win32":
            with open(str(partial) + ":Zone.Identifier", "w", encoding="ascii") as zone:
                zone.write("[ZoneTransfer]\r\nZoneId=3\r\n")
        os.replace(partial, final)
        state = verifier(final)
        _cancel(cancel, deadline)
        if state != "Trusted":
            # Never leave a launchable unsigned executable behind.
            final.unlink()
            directory.rmdir()
            return Staged(release, final, state)
        return Staged(release, final, state)
    except BaseException:
        partial.unlink(missing_ok=True)
        final.unlink(missing_ok=True)
        directory.rmdir()
        raise


def launch_verified(staged, cancel=None):
    """Revalidate on explicit click. Do not ask for elevation or bypass warnings."""
    if sys.platform != "win32" or store_install() or not isinstance(staged, Staged) or staged.state != "Trusted":
        raise UpdateError("This installer is not approved.")
    _verify_release_identity(staged.release)
    path = staged.path
    if cancel is not None and cancel.is_set():
        raise Cancelled("Update cancelled.")
    if path.name != staged.release.name or not path.is_file() or path.is_symlink():
        raise UpdateError("Staged installer missing.")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if path.stat().st_size != staged.release.size or digest != staged.release.digest:
        raise UpdateError("Staged installer changed.")
    if signature_state(path) != "Trusted":
        raise UpdateError("Windows publisher verification failed.")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=staged.release.digest:
            raise UpdateError("Staged installer changed during verification.")
    # Windows' normal installer UI is still required, and SmartScreen remains active.
    if cancel is not None and cancel.is_set():
        raise Cancelled("Update cancelled.")
    return os.startfile(str(path))


def staging_folder(create=True):
    """Dedicated per-user temporary staging root. Never sweep the general temp directory."""
    folder=Path(tempfile.gettempdir())/"BOER-Buddy-update-staging-v1"
    if create:folder.mkdir(exist_ok=True)
    if not folder.exists():return folder
    info=folder.lstat()
    if folder.is_symlink() or getattr(info,"st_file_attributes",0)&0x400 or not folder.is_dir():
        raise UpdateError("Unsafe update staging folder.")
    return folder


def cleanup_stale_staging(now=None):
    """Delete only old, isolated, single-file updater stages, never recurse."""
    try:folder=staging_folder(create=False)
    except (OSError,UpdateError):return
    if not folder.exists():return
    cutoff=(time.time() if now is None else now)-86400
    try:
        # Bound any traversal of even this dedicated temporary directory.
        from itertools import islice
        for directory in islice(folder.iterdir(),128):
            try:
                info=directory.lstat()
                if not re.fullmatch(r"boer-buddy-[a-z0-9_]{8}",directory.name) or directory.is_symlink() or getattr(info,"st_file_attributes",0)&0x400 or not directory.is_dir() or info.st_mtime>cutoff:
                    continue
                files=list(islice(directory.iterdir(),2))
                if len(files)>1:continue
                if files:
                    file=files[0];info=file.lstat()
                    if not re.fullmatch(r"BOER-Buddy-Setup-v[0-9]+\.[0-9]+\.[0-9]+(?:-(?:rc|preview)\.[0-9]+)?\.exe(?:\.partial)?",file.name) or file.is_symlink() or getattr(info,"st_file_attributes",0)&0x400 or not file.is_file() or info.st_mtime>cutoff:
                        continue
                    file.unlink()
                directory.rmdir()
            except OSError:continue
    except OSError:pass
