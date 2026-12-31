"""Offline tests; synthetic metadata only, never execute payloads."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
import app_updates as u

DATA = b"synthetic unsigned fixture, no executable code"


def item(version="v0.40.0", pre=False, payload=DATA):
    name = f"BOER-Buddy-Setup-v{version.removeprefix('v')}.exe"
    return dict(tag_name=version, draft=False, prerelease=pre, body="Release notes",
                assets=[dict(name=name, state="uploaded", size=len(payload),
                    digest="sha256:" + hashlib.sha256(payload).hexdigest(),
                    browser_download_url=u.RELEASES + "/download/" + version + "/" + name)])


class Updates(unittest.TestCase):
    def test_version_order_and_invalid_versions(self):
        versions = ["0.39.0-preview.8", "0.39.0-rc.2", "0.39.0-rc.10", "0.39.0", "0.40.0"]
        self.assertEqual(sorted(versions, key=u.version_key), versions)
        for invalid in ("latest", "0.01.1", "v1.1.1-evil.1", "1.1.1-rc.-2", "1.1.1+build", None):
            with self.assertRaises(u.UpdateError):
                u.version_key(invalid)

    def test_channel_default_and_explicit_preview(self):
        pre = item("v0.40.0-rc.1", True)
        self.assertEqual(u.select_release([pre]), ("not-published", None))
        self.assertEqual(u.select_release([pre], "rc")[1].version,"0.40.0-rc.1")
        self.assertEqual(u.select_release([pre, item()])[1].version, "0.40.0")
        self.assertEqual(u.select_release([pre, item()], "rc")[1].version, "0.40.0")
        self.assertEqual(u.select_release([item("v0.39.0-rc.2", True)], "rc")[0], "up-to-date")
        self.assertEqual(u.select_release([item("v0.39.0-rc.4", False)], "rc")[0], "not-published")

    def test_legacy_preview_not_stable(self):
        legacy = item("buddy-build-38", True)
        self.assertEqual(u.select_release([legacy]), ("not-published", None))
        self.assertEqual(u.select_release([legacy], "rc")[0], "up-to-date")

    def test_draft_conflicting_duplicates_and_assets(self):
        draft = item()
        draft["draft"] = True
        self.assertEqual(u.select_release([draft]), ("not-published", None))
        with self.assertRaises(u.UpdateError):
            u.select_release([item(), item()])
        for modify in ({"browser_download_url":"https://evil.test/a.exe"}, {"digest":"bad"}, {"size":-1}, {"state":"new"}):
            release = item()
            release["assets"][0].update(modify)
            self.assertIsNone(u.select_release([release])[1].url)
        self.assertIsNotNone(u.select_release([item()])[1].url)

    def test_https_allowlist(self):
        for url in ("http://github.com/a", "https://github.com.evil.test/a",
                    "https://github.com@evil.test/a", "https://evil.test@github.com/a",
                    "https://github.com:443/a", "https://github.com/a#bad"):
            self.assertFalse(u._trusted_url(url))
        self.assertTrue(u._trusted_url("https://release-assets.githubusercontent.com/a"))
        self.assertTrue(u._trusted_url(u.API, api=True))
        self.assertFalse(u._trusted_url("https://github.com/a", api=True))
        with self.assertRaises(u.UpdateError):
            u._Redirect().redirect_request(None, None, 302, "", {}, "https://evil.test/a")

    def test_official_check_cancellation(self):
        ev = threading.Event()
        def fake(url, api=False):
            self.assertEqual(url,u.API)
            self.assertTrue(api)
            return io.BytesIO(json.dumps([item()]).encode())
        self.assertEqual(u.check_release("stable",ev,opener=fake)[0], "available")
        ev.set()
        with self.assertRaises(u.Cancelled):
            u.check_release("stable",ev,opener=fake)

    def test_hash_validation_and_unsigned_discard(self):
        release = u.select_release([item()])[1]
        ev = threading.Event()
        with tempfile.TemporaryDirectory() as root, patch.object(u,"PUBLISHER_CERT_SHA256",frozenset({"a"*64})):
            progress = []
            result = u.stage_installer(release, root, ev,
                        lambda *x:progress.append(x),
                        opener=lambda _:io.BytesIO(DATA),
                        verifier=lambda _:u.classify_signature({"status":"NotSigned"}))
            self.assertEqual(progress[-1],(len(DATA),len(DATA)))
            self.assertIn("unsigned",result.state)
            self.assertFalse(result.path.exists())
            self.assertEqual(list(Path(root).iterdir()), [])
            with self.assertRaisesRegex(u.UpdateError,"mismatch"):
                u.stage_installer(release,root,ev,opener=lambda _:io.BytesIO(b"!"*len(DATA)))
            self.assertEqual(list(Path(root).iterdir()),[])
            with self.assertRaisesRegex(u.UpdateError,"size"):
                u.stage_installer(release,root,ev,opener=lambda _:io.BytesIO(DATA+b"!"))
            self.assertEqual(list(Path(root).iterdir()),[])
            with self.assertRaises(u.Cancelled):
                u.stage_installer(release,root,ev,lambda *_:ev.set(),opener=lambda _:io.BytesIO(DATA))
            self.assertEqual(list(Path(root).iterdir()),[])

    def test_mismatched_release_identity_blocked_before_download(self):
        from dataclasses import replace
        release=u.select_release([item()])[1]
        with tempfile.TemporaryDirectory() as root,patch.object(u,"PUBLISHER_CERT_SHA256",frozenset({"a"*64})):
            for bad in (replace(release,url=u.RELEASES+"/download/v0.40.0/other.exe"),
                        replace(release,version="0.38.0"),replace(release,prerelease=True),
                        replace(release,page=u.RELEASES+"/tag/v0.40.1")):
                with self.assertRaises(u.UpdateError):
                    u.stage_installer(bad,root,threading.Event(),opener=lambda _:self.fail("Network attempted"))
            self.assertEqual(list(Path(root).iterdir()),[])
    def test_no_publisher_policy_no_download(self):
        release=u.select_release([item()])[1]
        with tempfile.TemporaryDirectory() as root,patch.object(u,"PUBLISHER_CERT_SHA256",frozenset()):
            with self.assertRaisesRegex(u.UpdateError,"Publisher signing"):
                u.stage_installer(release,root,threading.Event(),opener=lambda _:self.fail("Network attempted"))
            self.assertEqual(list(Path(root).iterdir()),[])
    def test_stale_cleanup_only_dedicated_exact_single_files(self):
        import os,time
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)
            def stage(name,filename,old):
                d=folder/name;d.mkdir();f=d/filename;f.write_bytes(DATA)
                if old:
                    timestamp=time.time()-90000
                    os.utime(f,(timestamp,timestamp));os.utime(d,(timestamp,timestamp))
                return d
            old=stage("boer-buddy-aaaaaaaa","BOER-Buddy-Setup-v0.40.0.exe.partial",True)
            new=stage("boer-buddy-bbbbbbbb","BOER-Buddy-Setup-v0.40.0.exe.partial",False)
            unrelated=stage("boer-buddy-cccccccc","important.txt",True)
            different=stage("unrelated-folder","BOER-Buddy-Setup-v0.40.0.exe.partial",True)
            multifile=stage("boer-buddy-dddddddd","BOER-Buddy-Setup-v0.40.0.exe.partial",True)
            (multifile/"keep.txt").write_text("keep")
            with patch.object(u,"staging_folder",return_value=folder):u.cleanup_stale_staging()
            self.assertFalse(old.exists())
            for d in (new,unrelated,different,multifile):self.assertTrue(d.exists())
    def test_fail_closed_signing_policy_and_no_unsigned_launch(self):
        self.assertNotEqual(u.classify_signature({"status":"Valid","fingerprint":"a"*64}),"Trusted")
        with patch.object(u,"PUBLISHER_CERT_SHA256",frozenset({"a"*64})):
            self.assertEqual(u.classify_signature({"status":"Valid","fingerprint":"a"*64}),"Trusted")
            self.assertNotEqual(u.classify_signature({"status":"Valid","fingerprint":"b"*64}),"Trusted")
            self.assertNotEqual(u.classify_signature({"status":"HashMismatch","fingerprint":"a"*64}),"Trusted")
        with self.assertRaises(u.UpdateError):
            u.launch_verified(u.Staged(u.select_release([item()])[1],Path("fake.exe"),"Unsigned"))

    @unittest.skipUnless(sys.platform=="win32", "Windows Authenticode integration")
    def test_real_windows_signature_rejects_unsigned_file(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"unsigned.ps1"
            path.write_text("# non-executable test input")
            self.assertNotEqual(u.signature_state(path),"Trusted")


if __name__=="__main__":
    unittest.main()
