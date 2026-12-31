import sys,time,threading,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"companion"))
import embedded_updates as e
from app_updates_test import item,DATA
from app_updates import select_release,stage_installer
import io,tempfile

class Embedded(unittest.TestCase):
    def wait(self,u):
        for _ in range(300):
            if not u.snapshot()["busy"]:return u.snapshot()
            time.sleep(.01)
        self.fail("operation stuck")
    def test_user_explicit_sequence_blocks_unsigned(self):
        release=select_release([item()])[1]
        with tempfile.TemporaryDirectory() as root,patch("app_updates.PUBLISHER_CERT_SHA256",frozenset({"a"*64})),patch.object(e,"staging_folder",return_value=Path(root)),patch.object(e,"store_install",return_value=False),patch.object(e,"check_release",return_value=("available",release)) as check,patch.object(e,"stage_installer",side_effect=lambda r,folder,cancel,progress:stage_installer(r,root,cancel,progress,opener=lambda _:io.BytesIO(DATA),verifier=lambda _:"Unsigned")) as stage,patch.object(e,"launch_verified") as launch:
            u=e.EmbeddedUpdates()
            self.assertEqual(u.snapshot()["channel"],"stable")
            check.assert_not_called()
            u.action({"action":"install","channel":"stable"})
            launch.assert_not_called()
            u.action({"action":"check","channel":"stable"})
            self.assertTrue(self.wait(u)["verify"])
            stage.assert_not_called()
            with self.assertRaises(KeyError):u.action({"action":"verify","channel":"rc"})
            u.action({"action":"verify","channel":"stable"})
            state=self.wait(u)
            self.assertEqual(state["phase"],"blocked")
            self.assertFalse(state["install"])
            self.assertFalse(list(Path(root).iterdir()))
            u.action({"action":"install","channel":"stable"})
            launch.assert_not_called()
    def test_cancel_and_store(self):
        started=threading.Event()
        def check(channel,cancel):
            started.set();cancel.wait(2);raise e.Cancelled("cancelled")
        with patch.object(e,"store_install",return_value=False),patch.object(e,"check_release",side_effect=check):
            u=e.EmbeddedUpdates();u.action({"action":"check","channel":"rc"})
            self.assertTrue(started.wait(1));u.action({"action":"cancel","channel":"rc"})
            self.assertEqual(self.wait(u)["phase"],"cancelled")
        with patch.object(e,"store_install",return_value=True),patch.object(e,"check_release") as check:
            u=e.EmbeddedUpdates();u.action({"action":"check","channel":"stable"})
            self.assertEqual(u.snapshot()["phase"],"store");check.assert_not_called()
    def test_empty_pins_have_no_verify_or_download(self):
        release=select_release([item()])[1]
        with patch.object(e,"store_install",return_value=False),patch.object(e,"check_release",return_value=("available",release)),patch("app_updates.PUBLISHER_CERT_SHA256",frozenset()),patch.object(e,"stage_installer") as stage:
            u=e.EmbeddedUpdates();u.action({"action":"check","channel":"stable"})
            state=self.wait(u)
            self.assertFalse(state["verify"]);self.assertIn("Publisher signing is not configured",state["message"])
            u.action({"action":"verify","channel":"stable"});stage.assert_not_called()
    def test_close_waits_for_cancellable_worker(self):
        started=threading.Event();finished=threading.Event()
        def check(channel,cancel):
            started.set();cancel.wait(2);time.sleep(.15);finished.set();raise e.Cancelled("cancelled")
        with patch.object(e,"store_install",return_value=False),patch.object(e,"check_release",side_effect=check):
            u=e.EmbeddedUpdates();u.action({"action":"check","channel":"stable"})
            self.assertTrue(started.wait(1));u.close()
            self.assertTrue(finished.is_set());self.assertFalse(u.snapshot()["busy"])
    def test_actual_loopback_http_dispatch(self):
        from types import SimpleNamespace
        from urllib.request import Request,urlopen
        from urllib.error import HTTPError
        import json
        from boer_pc import serve
        u=e.EmbeddedUpdates()
        with patch.object(e,"store_install",return_value=False),patch.object(e,"check_release",return_value=("not-published",None)) as check:
            with serve("127.0.0.1",0,{"127.0.0.1"},SimpleNamespace(updates=u)) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                base=f"http://127.0.0.1:{server.server_port}"
                def request(path="/updates/status",body=None,headers=None):
                    headers=dict(headers or {})
                    if body is not None:headers["Content-Type"]="application/json"
                    with urlopen(Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers),timeout=3) as response:
                        return json.load(response)
                try:
                    self.assertEqual(request()["phase"],"idle");check.assert_not_called()
                    for headers in ({"Origin":"https://example.invalid"},{"Host":"example.invalid"}):
                        with self.assertRaises(HTTPError) as error:request(headers=headers)
                        self.assertEqual(error.exception.code,403)
                    request("/updates/action",{"action":"check","channel":"stable"})
                    self.assertEqual(self.wait(u)["phase"],"not-published")
                    self.assertEqual(request()["latest"],"")
                    with self.assertRaises(HTTPError) as error:request("/updates/action",{"action":"install","channel":"stable","url":"https://example.invalid"})
                    self.assertEqual(error.exception.code,404)
                    check.assert_called_once()
                finally:server.shutdown();thread.join(3)
    def test_invalid_payloads(self):
        u=e.EmbeddedUpdates()
        for body in ({},{"action":[],"channel":"stable"},{"action":"check","channel":[]},{"action":"check","channel":"stable","url":"https://example.com"}):
            with self.assertRaises(KeyError):u.action(body)
if __name__=="__main__":unittest.main()
