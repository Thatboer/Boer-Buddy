"""Offline PC manager tests; no browser sign-in, media mutation, streaming or app execution."""
import io
import json
import sys
from pathlib import Path
import threading
import unittest
from urllib.error import HTTPError
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
from boer_pc import Media, Service
from deck_layout import DeckLayout, DeckError, normalize, default_tiles
from integrations_setup import HelperManager, save_obs
from spotify_player import SpotifyError, SpotifyVolume, request, TOKEN, PLAYER, connect


class Store:
    def __init__(self, doc=None):
        self.doc = doc or {}
        self.writes = 0
    def load(self):
        return self.doc
    def save(self, doc):
        self.doc = doc
        self.writes += 1


class ManagerTests(unittest.TestCase):
    def test_deck_path_and_action_validation(self):
        tiles=default_tiles()
        for path in (r"\\host\shared\bogus.exe",r"C:\bad\script.bat",r"relative.exe",
                     r"C:\folder\..\bad.exe",r"C:\app.exe\n"):
            if path.endswith(r"\n"):
                path=path[:-2]+"\n"
            tiles[3]={"action":12,"label":"App","color":0,"app":path}
            with self.assertRaises(DeckError):
                normalize(tiles)
        for action in (-1,18,True,"6"):
            tiles[3]={"action":action}
            with self.assertRaises(DeckError):
                normalize(tiles)
        tiles[3]={"action":12,"label":"Editor","color":6,"app":r"C:\Program Files\App\editor.exe"}
        result=normalize(tiles)
        deck=DeckLayout(Store({"tiles":result}))
        public=deck.public()
        self.assertTrue(public["configured"])
        self.assertEqual(public["tiles"][3],{"action":12,"label":"Editor","color":6,"managed_app":True})
        self.assertNotIn("Program Files",json.dumps(public))
        self.assertEqual(len(public["revision"]),64)
        self.assertEqual(deck.public()["revision"],public["revision"])
        self.assertFalse(DeckLayout(Store()).public()["configured"])

    def test_deck_launch_only_enrolled_slot_and_full_status(self):
        media=Media(deck_apps=True)
        service=Service(media)
        service.deck=Mock()
        service.deck.public.return_value={"configured":True}
        service.deck.launch.return_value="Application opened"
        service.status=Mock(return_value={"track":"Music", "playing":True})
        result=service.handle("POST","/deck/launch",{"slot":2})
        self.assertTrue(result["opened"])
        self.assertEqual(result["track"],"Music")
        service.deck.launch.assert_called_once_with(2)
        service.deck.launch.reset_mock()
        for body in ({"slot":2,"path":r"C:\evil.exe"},{"path":r"C:\evil.exe"},{}, {"slot":2,"args":[] }):
            with self.assertRaises(KeyError):service.handle("POST","/deck/launch",body)
        service.deck.launch.assert_not_called()
        media.deck_apps=False
        self.assertFalse(service.handle("POST","/deck/launch",{"slot":2})["opened"])
        service.deck.launch.assert_not_called()
        self.assertEqual(service.handle("GET","/deck/layout",{}),{"configured":True})

    def test_deck_rejects_remote_or_invalid_slot_before_spawn(self):
        tiles=default_tiles()
        tiles[1]={"action":12,"label":"App","app":r"C:\app.exe"}
        deck=DeckLayout(Store({"tiles":tiles}))
        with patch("deck_layout.sys.platform","win32"),patch("deck_layout.subprocess.Popen") as launch:
            for slot in (True,-1,8,2,"1"):
                with self.assertRaises(DeckError):deck.launch(slot)
            launch.assert_not_called()

    def test_obs_setup_is_authenticated_read_only(self):
        store=Store()
        with patch("integrations_setup.OBSControl") as obs:
            obs.return_value.request.return_value="OBS WebSocket connected"
            self.assertEqual(save_obs(4455,"fixture",store),"OBS WebSocket connected")
            obs.return_value.request.assert_called_once_with("obs_test")
            self.assertEqual(store.doc,{"port":4455,"password":"fixture"})
            obs.return_value.request.side_effect=ValueError("failed")
            with self.assertRaises(ValueError):save_obs(4455,"wrong",store)
            self.assertEqual(store.writes,1)

    def test_existing_helper_reused_never_launch_duplicate(self):
        helper=HelperManager()
        with patch("integrations_setup.probe_helper",return_value={"protocol":4,"voice_protocol":3,"usb_connected":True,"usb_status":"USB COM4 linked"}),patch("integrations_setup.subprocess.Popen") as launch:
            self.assertIn("USB COM4 linked",helper.status())
            launch.assert_not_called()
        with patch("integrations_setup.probe_helper",return_value=None),patch("integrations_setup.socket.socket") as sock,patch("integrations_setup.subprocess.Popen") as launch:
            sock.return_value.__enter__.return_value.connect_ex.return_value=0
            self.assertIn("port busy",helper.status())
            launch.assert_not_called()

    def test_spotify_specific_diagnostics_no_raw_response_leakage(self):
        for url, code, payload, expected in (
            (TOKEN,400,{"error":"invalid_client","error_description":"secret"},"Client ID"),
            (TOKEN,400,{"error":"invalid_grant","error_description":"secret"},"redirect"),
            (PLAYER,403,{"error":{"message":"secret"}},"User Management"),
            (PLAYER,403,{"error":{"reason":"PREMIUM_REQUIRED","message":"secret"}},"Premium"),
        ):
            http=HTTPError(url,code,"raw",{},io.BytesIO(json.dumps(payload).encode()))
            with patch("spotify_player.build_opener") as op:
                op.return_value.open.side_effect=http
                with self.assertRaises(SpotifyError) as failure:
                    request(url,form={"client_id":"a"} if url==TOKEN else None,access_token=None if url==TOKEN else "test-token")
                self.assertIn(expected,str(failure.exception))
                self.assertNotIn("secret",str(failure.exception))
                self.assertNotIn("test-token",str(failure.exception))

    def test_spotify_read_only_diagnostic_and_cancel(self):
        spotify=SpotifyVolume()
        with patch.object(spotify,"configured",return_value=False),patch.object(spotify,"volume") as volume:
            self.assertIn("Free media",spotify.diagnostic()["status"])
            volume.assert_not_called()
        spotify.device_name="Fixture Spotify desktop"
        with patch.object(spotify,"configured",return_value=True),patch.object(spotify,"volume",return_value=(43,"")) as volume:
            doc=spotify.diagnostic()
            self.assertTrue(doc["usable"]);self.assertEqual(doc["volume"],43)
            self.assertEqual(doc["device"],"Fixture Spotify desktop")
            volume.assert_called_once_with()
        cancel=threading.Event();cancel.set()
        launch=Mock()
        with self.assertRaisesRegex(SpotifyError,"cancelled"):
            connect("1"*32, on_url=launch,cancel=cancel)
        launch.assert_not_called()

    def test_pc_status_does_not_poll_media_or_capture(self):
        service=Service(Media())
        service.media.status=Mock()
        result=service.handle("GET","/pc/status",{})
        self.assertEqual(result,{"protocol":4,"voice_protocol":3,"usb_connected":False,"usb_status":"USB disabled"})
        service.media.status.assert_not_called()
        service.usb=Mock(connected=True,status="USB COM4 linked")
        self.assertTrue(service.handle("GET","/pc/status",{})["usb_connected"])


if __name__=="__main__":
    unittest.main()
