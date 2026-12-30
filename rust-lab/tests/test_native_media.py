import sys,unittest
from pathlib import Path
from unittest.mock import Mock
from test_wire import ROOT,EXE
sys.path.insert(0,str(ROOT/"legacy/companion"))
from rust_media import RustMedia,control_then_refresh
import boer_pc
class NativeMediaTests(unittest.TestCase):
    def test_unavailable_does_not_dispatch_original(self):
        n=Mock();n.request.side_effect=RuntimeError("lost response")
        refresh=Mock(return_value={"playing":False})
        state,source=control_then_refresh(n,"next","a",refresh)
        n.request.assert_called_once_with("next","a")
        refresh.assert_called_once_with("a")
        self.assertIn("not confirmed",state["result"])
    def test_accepted_action_keeps_artwork(self):
        n=Mock();n.request.return_value={"available":True,"result":"Command accepted","source":"a"}
        refresh=Mock(return_value={"artwork_id":"original"})
        state,_=control_then_refresh(n,"toggle","a",refresh)
        self.assertEqual(state,{"artwork_id":"original","result":"Command accepted"})
    def test_source_cycle(self):
        n=Mock();n.request.return_value={"available":True,"result":"","source":"b"}
        refresh=Mock(return_value={"source":"b"})
        _,src=control_then_refresh(n,"source","a",refresh)
        self.assertEqual(src,"b");refresh.assert_called_once_with("b")
    def test_declined_no_retry(self):
        n=Mock();n.request.return_value={"available":True,"result":"Player declined this control","source":"a"}
        state,_=control_then_refresh(n,"previous","a",Mock(return_value={}))
        self.assertEqual(state["result"],"Player declined this control");n.request.assert_called_once()
    def test_metadata_failure_preserves_result(self):
        n=Mock();n.request.return_value={"available":True,"result":"Command accepted","source":"a"}
        state,_=control_then_refresh(n,"next","a",Mock(side_effect=OSError()))
        self.assertEqual(state["result"],"Command accepted")
    def test_real_linux_dll_safe_fallback(self):
        if sys.platform=="win32":self.skipTest("read-only Windows query is separate")
        n=RustMedia(EXE.parent/"libboer_buddy_rust_link.so")
        self.assertFalse(n.request()["available"])
        with self.assertRaises(ValueError):n.request("arbitrary")
        with self.assertRaises(ValueError):n.request("", "x"*2049)
    def test_existing_class_uses_only_readonly_refresh(self):
        n=Mock();n.request.return_value={"available":True,"result":"Command accepted","source":"a"}
        m=boer_pc.Media();m.native_media=n;m.source="a";m.backend="powershell"
        m.windows_fallback=Mock(return_value={"artwork_id":"retained"})
        state=m.windows_media("next")
        m.windows_fallback.assert_called_once_with("")
        n.request.assert_called_once_with("next","a")
        self.assertEqual(state["artwork_id"],"retained")
