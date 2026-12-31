import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "companion"))
from native_core import verified_library, packaged_library, warm_metrics, configure, DLL_NAME


class PackagedCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.library = self.root / DLL_NAME
        self.library.write_bytes(b"fixture")
        self.manifest = self.root / "native-core.json"
        self.info = dict(abi=1,file=DLL_NAME,size=7,sha256=hashlib.sha256(b"fixture").hexdigest())
        self.save()

    def tearDown(self):
        self.tmp.cleanup()

    def save(self):
        self.manifest.write_text(json.dumps(self.info), encoding="utf-8")

    def test_good(self):
        self.assertEqual(verified_library(self.root), self.library.resolve(strict=True))

    def test_tampered(self):
        self.library.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            verified_library(self.root)

    def test_mismatched_abi(self):
        self.info["abi"] = 2
        self.save()
        with self.assertRaises(ValueError):
            verified_library(self.root)

    def test_path_redirect(self):
        self.info["file"] = "../outside.dll"
        self.save()
        with self.assertRaises(ValueError):
            verified_library(self.root)

    def test_missing(self):
        self.library.unlink()
        with self.assertRaises(OSError):
            verified_library(self.root)

    def test_unfrozen_never_searches(self):
        with patch.object(sys, "frozen", False, create=True):
            self.assertIsNone(packaged_library())

    def test_cpu_warmup(self):
        native = Mock()
        native.sample.side_effect = [{"memory": 40}, {"cpu": 20,"memory": 40}]
        with patch("rust_metrics.RustMetrics", return_value=native), patch("native_core.time.sleep"):
            self.assertIs(warm_metrics(self.library), native)
        self.assertEqual(native.sample.call_count, 2)

    def test_fallback_on_initialization_failure(self):
        service = SimpleNamespace(native_metrics=None, media=SimpleNamespace(native_media=None))
        with patch("native_core.warm_metrics", side_effect=ValueError("bad core")), patch("rust_media.RustMedia", side_effect=OSError("bad core")):
            configure(service, self.library)
        self.assertIsNone(service.native_metrics)
        self.assertIsNone(service.media.native_media)

    def test_media_probe_uses_read_only(self):
        service = SimpleNamespace(native_metrics=None, media=SimpleNamespace(native_media=None))
        media = Mock()
        media.request.return_value = {"available": True}
        with patch("native_core.warm_metrics", return_value="metrics"), patch("rust_media.RustMedia", return_value=media):
            configure(service, self.library)
        self.assertEqual(service.native_metrics, "metrics")
        self.assertIs(service.media.native_media, media)
        media.request.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
