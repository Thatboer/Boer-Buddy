"""Local awareness boundary and result fixtures; no account or capture."""
import sys
from pathlib import Path
import threading
from unittest import TestCase, main
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
import pc_awareness as awareness
from boer_pc import Service, Media
from usb_link import allowed

class AwarenessTests(TestCase):
    def setUp(self):
        self.service = Service(Media())
        self.rows = [
            {"name":"BOER Buddy","game":"","foreground":True},
            {"name":"Minecraft Java","game":"Minecraft Java","foreground":False},
            {"name":"Spotify","game":"","foreground":False},
        ]
    def test_names_and_java_marker(self):
        self.assertEqual(awareness.app_name("javaw.exe",True),("Minecraft Java","Minecraft Java"))
        self.assertEqual(awareness.app_name("javaw.exe"),("javaw",""))
        self.assertEqual(awareness.app_name("FortniteClient-Win64-Shipping.exe"),("Fortnite","Fortnite"))
    def test_apps(self):
        with patch.object(awareness,"visible_windows",return_value=self.rows):
            answer=self.service.handle("POST","/pc/awareness",{"intent":"apps"})["answer"]
        self.assertIn("Minecraft Java",answer)
        self.assertIn("Spotify",answer)
    def test_active_game(self):
        rows=[{"name":"Minecraft Java","game":"Minecraft Java","foreground":True}]
        self.assertEqual(awareness.windows_answer(rows,"game"),"Minecraft Java is the active game.")
    def test_game_when_buddy_focused(self):
        result=awareness.windows_answer(self.rows,"game")
        self.assertIn("Minecraft Java",result)
        self.assertIn("BOER Buddy is currently focused",result)
        self.assertNotIn("active game",result)
    def test_foreground(self):
        self.assertIn("BOER Buddy is currently focused",awareness.windows_answer(self.rows,"foreground"))
    def test_media_playing_pause_and_absent(self):
        rows=[{"track":"Local tune","artist":"Artist","playing":True},
              {"track":"Paused tune","artist":"Other","playing":False}]
        self.assertEqual(awareness.media_answer(rows),"Currently playing: Local tune by Artist.")
        self.assertIn("Nothing is reported as playing",awareness.media_answer([rows[1]]))
        self.assertIn("isn't reporting",awareness.media_answer([]))
        self.assertIn("couldn't read",awareness.media_answer(None))
    def test_fresh_each_request(self):
        with patch.object(awareness,"get_media_facts",side_effect=[[{"track":"One","playing":True}],[{"track":"Two","playing":True}]]):
            self.assertIn("One",self.service.handle("POST","/pc/awareness",{"intent":"media"})["answer"])
            self.assertIn("Two",self.service.handle("POST","/pc/awareness",{"intent":"media"})["answer"])
    def test_no_extra_fields_or_arbitrary_commands(self):
        for body in ({}, {"intent":"media","path":"secret"}, {"intent":"shell"}, {"intent":1}, {"intent":"apps","command":"run"}):
            with self.assertRaises(KeyError):
                self.service.handle("POST","/pc/awareness",body)
        self.assertTrue(allowed("POST","/pc/awareness"))
        self.assertFalse(allowed("GET","/pc/awareness"))
    def test_metadata_is_bounded_and_controls_removed(self):
        self.assertEqual(awareness.safe_text("ABC\n\x00def"),"ABC def")
        self.assertEqual(len(awareness.safe_text("a"*1000)),120)
    def test_system_usage(self):
        self.service.metrics=Mock(return_value={"cpu":17,"memory":23,"disk":44,"pc_activity":"active"})
        with patch.object(awareness.psutil,"sensors_battery",return_value=None):
            self.assertIn("CPU: 17%, RAM: 23%, disk used: 44%",awareness.answer(self.service,"system"))
    def test_unknown_windows(self):
        self.assertIn("couldn't inspect",awareness.windows_answer(None,"apps"))
    def test_fallback_is_read_only(self):
        self.service.media.status=Mock(return_value={"track":"Local tune","playing":True})
        with patch.object(awareness.sys,"platform","linux"):
            self.assertEqual(awareness.get_media_facts(self.service),[{"track":"Local tune","playing":True}])
        self.service.media.status.assert_called_once_with()
    def test_overview_does_not_capture(self):
        with patch.object(awareness,"visible_windows",return_value=self.rows),patch.object(awareness,"get_media_facts",return_value=[]),patch.object(self.service.screen,"handle",side_effect=AssertionError("screen route forbidden")):
            result=awareness.answer(self.service,"overview")
        self.assertIn("Minecraft",result)
        self.assertIn("CPU:",result)

if __name__=="__main__":
    main()
