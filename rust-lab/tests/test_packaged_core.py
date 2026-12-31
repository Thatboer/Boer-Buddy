import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "companion"))
from native_core import (verified_library, packaged_library, warm_metrics, configure, DLL_NAME,
                         verified_worker, packaged_worker, worker_self_test, WORKER_NAME)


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

    def make_worker(self):
        worker = self.root / WORKER_NAME
        worker.write_bytes(b"worker fixture")
        (self.root / "native-worker.json").write_text(json.dumps({
            "abi": 1, "file": WORKER_NAME, "size": worker.stat().st_size,
            "sha256": hashlib.sha256(worker.read_bytes()).hexdigest(),
        }), encoding="utf-8")
        return worker

    def test_verified_worker(self):
        worker = self.make_worker()
        self.assertEqual(verified_worker(self.root), worker.resolve(strict=True))

    def test_tampered_worker_rejected(self):
        worker = self.make_worker()
        worker.write_bytes(b"worker altered")
        with self.assertRaises(ValueError):
            verified_worker(self.root)

    def test_worker_does_not_accept_dll_manifest(self):
        self.make_worker()
        (self.root / "native-worker.json").write_bytes(self.manifest.read_bytes())
        with self.assertRaises(ValueError):
            verified_worker(self.root)

    def test_worker_unfrozen_never_searches(self):
        with patch.object(sys, "frozen", False, create=True):
            self.assertIsNone(packaged_worker())

    def test_worker_self_test_no_physical_port(self):
        worker = self.make_worker()
        with patch("subprocess.run", return_value=SimpleNamespace(stdout="BOER Buddy Rust lab: PASS")) as run:
            worker_self_test(worker)
            self.assertEqual(run.call_args.args[0], [str(worker), "--self-test"])
            self.assertTrue(run.call_args.kwargs["check"])
            self.assertEqual(run.call_args.kwargs["timeout"], 20)

    def test_worker_self_test_rejects_missing_pass(self):
        worker = self.make_worker()
        with patch("subprocess.run", return_value=SimpleNamespace(stdout="incomplete")):
            with self.assertRaises(ValueError):
                worker_self_test(worker)

    def test_cpu_warmup(self):
        native = Mock()
        native.sample.side_effect = [{"memory": 40}, {"cpu": 20,"memory": 40}]
        with patch("rust_metrics.RustMetrics", return_value=native), patch("native_core.time.sleep"):
            self.assertIs(warm_metrics(self.library), native)
        self.assertEqual(native.sample.call_count, 2)

    def test_start_metrics_does_not_wait_for_cpu_delta(self):
        from native_core import start_metrics
        native = Mock()
        native.sample.return_value = {"memory": 40}
        with patch("rust_metrics.RustMetrics", return_value=native), patch("native_core.time.sleep") as sleep:
            self.assertIs(start_metrics(self.library), native)
            sleep.assert_not_called()
        native.sample.assert_called_once_with()

    def test_fallback_on_initialization_failure(self):
        service = SimpleNamespace(native_metrics=None, media=SimpleNamespace(native_media=None))
        with patch("native_core.start_metrics", side_effect=ValueError("bad core")), patch("rust_media.RustMedia", side_effect=OSError("bad core")):
            configure(service, self.library)
        self.assertIsNone(service.native_metrics)
        self.assertIsNone(service.media.native_media)

    def test_media_probe_uses_read_only(self):
        service = SimpleNamespace(native_metrics=None, media=SimpleNamespace(native_media=None))
        media = Mock()
        media.request.return_value = {"available": True}
        with patch("native_core.start_metrics", return_value="metrics"), patch("rust_media.RustMedia", return_value=media):
            configure(service, self.library)
        self.assertEqual(service.native_metrics, "metrics")
        self.assertIs(service.media.native_media, media)
        media.request.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
