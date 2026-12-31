"""MSIX packaging tests use fake data; they never install, sign or execute it."""
from __future__ import annotations

import contextlib
import hashlib
import io
from pathlib import Path
import stat
import struct
import sys
import tempfile
from unittest import TestCase, main
import xml.etree.ElementTree as ET
import zipfile
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_store_msix as m


def fake_pe():
    stub = bytearray(96)
    stub[:2] = b"MZ"
    struct.pack_into("<I", stub, 60, 64)
    stub[64:70] = b"PE\0\0\x64\x86"
    stub[88:90] = b"\x0b\x02"
    return bytes(stub)


def fixture_entries():
    result = {name: fake_pe() for name in m.EXES}
    result.update({
        "voice-packs/one/.installed.json": b"{}",
        "voice-packs/two/.installed.json": b"{}",
        "voice-packs/two/model.bin": b"test model",
        "VOICE-LICENSES.md": b"voice notices",
        "START-HERE.txt": b"tested instructions",
        "companion/boer_pc.py": b"# fixture",
        "Start-CrowPanel-Link.ps1": b"# fixture",
    })
    return result


def make_zip(path, entries, manifest_text=None):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
        if manifest_text is None:
            manifest_text = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in entries.items())
        archive.writestr("SHA256SUMS.txt", manifest_text)
    return m.digest(path)


class StoreMSIXTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.zip = self.root / "input.zip"
        self.sha = make_zip(self.zip, fixture_entries())

    def base_args(self, output="out.msix", version="1.0.1.0"):
        return [str(self.zip), "--sha256", self.sha, "--output", str(self.root / output), "--version", version]

    def bad_args(self, *args):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            m.parse_args(args)

    def test_identity_is_explicit(self):
        self.bad_args(*self.base_args())
        self.bad_args(*self.base_args(), "--name", "Example.Test", "--publisher", "CN=Test", "--publisher-display", "Test")
        self.bad_args(*self.base_args(), "--test-identity", "--name", "Example.Test")

    def test_no_distribution_of_synthetic_identity(self):
        self.bad_args(*self.base_args(), "--test-identity")
        args = m.parse_args([*self.base_args("dummy.ci-only.msix"), "--test-identity"])
        self.assertEqual(args.name, m.TEST_NAME)
        self.assertEqual(args.publisher, m.TEST_PUBLISHER)
        self.assertEqual(args.display, m.TEST_DISPLAY)
        self.bad_args(*self.base_args(), "--name", m.TEST_NAME, "--publisher", m.TEST_PUBLISHER,
                      "--publisher-display", "Dummy", "--display", "Dummy")
        self.bad_args(*self.base_args("out.ci-only.msix"), "--name", "Example.Dummy",
                      "--publisher", "CN=Dummy", "--publisher-display", "Dummy", "--display", "Dummy")

    def test_explicit_values_preserved_and_escaped(self):
        # Parse a fictitious identity as data only; never build with it.
        args = m.parse_args([*self.base_args(), "--name", "12345.Dummy", "--publisher", "CN=Company & Co",
                            "--publisher-display", "Company & Co", "--display", "Example & Friends"])
        root = ET.fromstring(m.manifest(args.name, args.publisher, args.publisher_display, args.version, args.display))
        identity = root.find(m.q("Identity"))
        self.assertEqual(identity.get("Name"), "12345.Dummy")
        self.assertEqual(identity.get("Publisher"), "CN=Company & Co")
        self.assertEqual(identity.get("ProcessorArchitecture"), "x64")
        self.assertEqual(root.find(m.q("Properties")).findtext(m.q("DisplayName")), "Example & Friends")
        self.assertEqual(root.find(m.q("Properties")).findtext(m.q("PublisherDisplayName")), "Company & Co")
        apps = root.findall(f"{m.q('Applications')}/{m.q('Application')}")
        self.assertEqual(len(apps), 1)
        self.assertEqual(apps[0].get("Executable"), "BOER-AI.exe")
        self.assertEqual(apps[0].get(m.q("TrustLevel", m.UAP10)), "mediumIL")
        self.assertEqual(apps[0].get(m.q("RuntimeBehavior", m.UAP10)), "packagedClassicApp")
        self.assertEqual(apps[0].find(m.q("VisualElements", m.UAP)).get("DisplayName"), "Example & Friends")
        caps = root.find(m.q("Capabilities"))
        self.assertEqual([x.get("Name") for x in caps], ["runFullTrust"])

    def test_store_version_constraints(self):
        for version in ("0.39.0.0", "1.0.1.2", "1.65536.0.0", "1.0.0", "1.0.0-rc.2"):
            with self.subTest(version=version):
                self.bad_args(*self.base_args("out.ci-only.msix", version), "--test-identity")

    def test_zip_digest_must_be_independent(self):
        directory = self.root / "stage"
        directory.mkdir()
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            m.extract(self.zip, directory, "0" * 64)
        self.assertFalse(list(directory.iterdir()))

    def test_complete_payload_and_hidden_metadata(self):
        directory = self.root / "stage"
        directory.mkdir()
        args = m.parse_args([*self.base_args("out.ci-only.msix"), "--test-identity"])
        expected = m.stage(args, directory)
        for name in (*m.EXES, "voice-packs/one/.installed.json", "voice-packs/two/.installed.json",
                     "voice-packs/two/model.bin", "VOICE-LICENSES.md", "START-HERE.txt", "AppxManifest.xml"):
            self.assertTrue(name in expected)
        self.assertNotIn("companion/boer_pc.py", expected)
        self.assertNotIn("Start-CrowPanel-Link.ps1", expected)
        self.assertIn("licenses/BOER-Buddy-LICENSE.txt", expected)
        self.assertEqual(expected["BOER-PC.exe"], hashlib.sha256(fake_pe()).hexdigest())

    def test_reject_invalid_windows_paths_without_writes(self):
        for bad in ("../escape", "/absolute", "x/../escape", "folder//x", "folder/./x",
                    "bad:stream", "NUL.txt", "COM1.log", "foo. ", "a\\b", "AppxManifest.xml",
                    "assets/Logo.png", "AppxMetadata/CodeIntegrity.cat", "storemanifest.xml"):
            with self.subTest(path=bad):
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w") as archive:
                    archive.writestr(bad.replace(chr(92), "/"), b"x")
                if chr(92) in bad:
                    # Write raw name bytes so Windows ZipInfo cannot normalize
                    # the malformed fixture before the archive is created.
                    buf = io.BytesIO(buf.getvalue().replace(b"a/b", b"a" + bytes([92]) + b"b"))
                with zipfile.ZipFile(buf) as archive, self.assertRaises(ValueError):
                    m.archive_entries(archive)

    def test_case_insensitive_namespace_collisions(self):
        for names in (("Voice/a", "voice/b"), ("same", "Same"), ("parent", "parent/child"),
                      ("same/child", "same"), ("one", "one/")):
            with self.subTest(names=names):
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w") as archive:
                    for n in names:
                        archive.writestr(n, b"")
                with zipfile.ZipFile(buf) as archive, self.assertRaises(ValueError):
                    m.archive_entries(archive)

    def test_symlink_zip_rejected(self):
        buf = io.BytesIO()
        info = zipfile.ZipInfo("bad-link")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr(info, b"target")
        with zipfile.ZipFile(buf) as archive, self.assertRaises(ValueError):
            m.archive_entries(archive)

    def test_reject_manifest_omission_duplicate_mismatch(self):
        entries = fixture_entries()
        good = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in entries.items())
        for i, bad in enumerate((good + good.splitlines()[0] + "\n", good.split("\n", 1)[1],
                                "0" * 64 + good[64:])):
            with self.subTest(case=i):
                path = self.root / f"bad-{i}.zip"
                sha = make_zip(path, entries, bad)
                directory = self.root / f"bad-stage-{i}"
                directory.mkdir()
                with self.assertRaises(ValueError):
                    m.extract(path, directory, sha)

    def test_non_x64_executable_rejected(self):
        entries = fixture_entries()
        entries["BOER-PC.exe"] = b"MZ\0"
        path = self.root / "bad-pe.zip"
        sha = make_zip(path, entries)
        directory = self.root / "bad-stage"
        directory.mkdir()
        with self.assertRaisesRegex(ValueError, "Invalid PE"):
            m.extract(path, directory, sha)

    def test_verify_packed_detects_modifications_and_extra_files(self):
        expected = {"BOER-AI.exe": hashlib.sha256(fake_pe()).hexdigest(),
                    "AppxManifest.xml": hashlib.sha256(b"manifest").hexdigest()}
        blockmap = (
            '<BlockMap HashMethod="http://www.w3.org/2001/04/xmlenc#sha256">'
            '<File Name="BOER-AI.exe"/><File Name="AppxManifest.xml"/></BlockMap>'
        )
        for i, extra in enumerate(({}, {"BOER-AI.exe": b"broken"}, {"extra.exe": b"extra"}, {"AppxSignature.p7x": b"fake"},
                                   {"AppxBlockMap.xml": b'<BlockMap HashMethod="sha1"/>'})):
            path = self.root / f"mock-{i}.msix"
            data = {"BOER-AI.exe": fake_pe(), "AppxManifest.xml": b"manifest",
                    "AppxBlockMap.xml": blockmap.encode(), "[Content_Types].xml": b"<Types/>"}
            data.update(extra)
            with zipfile.ZipFile(path, "w") as archive:
                for name, value in data.items():
                    archive.writestr(name, value)
            if not extra:
                m.verify_packed(path, expected)
            else:
                with self.assertRaises(ValueError):
                    m.verify_packed(path, expected)


if __name__ == "__main__":
    main()
