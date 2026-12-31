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
    def test_native_lookup_does_not_cache_window_snapshots(self):
        native = Mock()
        self.service.native_metrics = native
        current = [{"name":"New foreground fixture","game":"","foreground":True}]
        with patch.object(awareness,"visible_windows",side_effect=[self.rows,current]) as scan:
            first=awareness.answer(self.service,"foreground")
            second=awareness.answer(self.service,"foreground")
        self.assertIn("BOER Buddy",first)
        self.assertIn("New foreground fixture",second)
        self.assertEqual(scan.call_count,2)
        self.assertEqual(scan.call_args.args,(native.process_name,))

    def test_active_media_lock_never_replays_control_or_waits_unbounded(self):
        self.service.media_lock = Mock()
        self.service.media_lock.acquire.return_value = False
        self.service.media.status = Mock(side_effect=AssertionError("media status must not run"))
        with patch.object(awareness.sys,"platform","linux"):
            self.assertIsNone(awareness.get_media_facts(self.service))
        self.service.media_lock.acquire.assert_called_once_with(timeout=0.25)
        self.service.media.status.assert_not_called()
        self.service.media_lock.release.assert_not_called()

    def test_no_extra_fields_or_arbitrary_commands(self):
        for body in ({}, {"intent":"media","path":"secret"}, {"intent":"shell"}, {"intent":1}, {"intent":"apps","command":"run"}):
            with self.assertRaises(KeyError):
                self.service.handle("POST","/pc/awareness",body)
        self.assertTrue(allowed("POST","/pc/awareness"))
        self.assertFalse(allowed("GET","/pc/awareness"))
    def test_metadata_is_bounded_and_controls_removed(self):
        self.assertEqual(awareness.safe_text("ABC\n\x00def"),"ABC def")
        self.assertEqual(len(awareness.safe_text("a"*1000)),120)
    def test_window_display_metadata_and_background(self):
        rows=[dict(self.rows[0],display=1),dict(self.rows[1],display=2,minimized=True),dict(self.rows[2],display=2)]
        self.assertIn("Display 2: Minecraft Java, Spotify",awareness.windows_answer(rows,"apps"))
        self.assertNotIn("BOER Buddy",awareness.windows_answer(rows,"background"))
        self.assertIn("All detected game windows are minimized",awareness.windows_answer(rows,"game"))
        self.assertIn("Display 1.",awareness.windows_answer(rows,"foreground"))

    def test_display_facts_no_capture(self):
        rows=[{"number":1,"width":1920,"height":1080,"primary":True},{"number":2,"width":2560,"height":1440,"primary":False}]
        with patch.object(awareness,"connected_displays",return_value=rows), patch.object(self.service.screen,"handle",side_effect=AssertionError("screen route forbidden")):
            answer=self.service.handle("POST","/pc/awareness",{"intent":"displays"})["answer"]
        self.assertIn("Connected displays: 2",answer)
        self.assertIn("2560 x 1440",answer)

    def test_empty_windows_session_does_not_hide_vlc(self):
        async def no_sessions():return []
        self.service.media.port=8778
        self.service.media.status=Mock(return_value={"track":"VLC tune","playing":True})
        with patch.object(awareness.sys,"platform","win32"),patch.object(awareness,"windows_media_facts",no_sessions):
            self.assertEqual(awareness.media_answer(awareness.get_media_facts(self.service)),"Currently playing: VLC tune.")

    def test_playing_without_track_is_not_mistaken_for_pause(self):
        self.assertIn("active media",awareness.media_answer([{"track":"","playing":True}]))

    def test_multiple_paused_sessions_are_not_guessed(self):
        answer=awareness.media_answer([{"track":"One","playing":False},{"track":"Two","playing":False}])
        self.assertIn("One; Two",answer)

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
