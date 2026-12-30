import json,os,sys,time,tempfile,unittest
from unittest.mock import patch
from test_wire import ROOT,EXE
sys.path.insert(0,str(ROOT/'legacy/companion'))
import boer_pc
from rust_metrics import RustMetrics
class NativeMetricsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.env=patch.dict(os.environ,{'LOCALAPPDATA':self.tmp.name});self.env.start();self.addCleanup(self.env.stop)
        self.svc=boer_pc.Service(boer_pc.Media());self.lib=EXE.parent/('boer_buddy_rust_link.dll' if os.name=='nt' else 'libboer_buddy_rust_link.so');self.svc.native_metrics=RustMetrics(self.lib)
    def test_native_real_metrics(self):
        time.sleep(.4)
        with patch('boer_pc.psutil.cpu_percent',side_effect=AssertionError('CPU fallback used')),patch('boer_pc.psutil.virtual_memory',side_effect=AssertionError('RAM fallback used')):
            res=self.svc.status()
        for k in ('cpu','memory','disk'):self.assertIsInstance(res[k],int);self.assertTrue(0<=res[k]<=100)
        self.assertTrue({'track','playing','voice_ready','deck_layout','screen_awareness','clock_epoch','protocol','pc_activity'}<=res.keys())
    def test_bad_metrics_falls_back(self):
        class Failed:
            def sample(self):raise RuntimeError('simulated unavailable native component')
        self.svc.native_metrics=Failed()
        with patch('boer_pc.psutil.cpu_percent',return_value=32.1):self.assertEqual(self.svc.metrics()['cpu'],32)
    def test_ffi_bounds_and_type(self):
        lib=self.svc.native_metrics;import ctypes
        invalid=(ctypes.c_ubyte*16)();self.assertEqual(lib.fn(invalid,16),0);self.assertEqual(lib.fn(None,256),0)
        time.sleep(.25);self.assertIn('cpu',lib.sample())
if __name__=='__main__':unittest.main(verbosity=2)
