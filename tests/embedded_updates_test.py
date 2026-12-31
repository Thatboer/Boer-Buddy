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
        with tempfile.TemporaryDirectory() as root,patch.object(e,"store_install",return_value=False),patch.object(e,"check_release",return_value=("available",release)) as check,patch.object(e,"stage_installer",side_effect=lambda r,folder,cancel,progress:stage_installer(r,root,cancel,progress,opener=lambda _:io.BytesIO(DATA),verifier=lambda _:"Unsigned")) as stage,patch.object(e,"launch_verified") as launch:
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
    def test_invalid_payloads(self):
        u=e.EmbeddedUpdates()
        for body in ({},{"action":[],"channel":"stable"},{"action":"check","channel":[]},{"action":"check","channel":"stable","url":"https://example.com"}):
            with self.assertRaises(KeyError):u.action(body)
if __name__=="__main__":unittest.main()
