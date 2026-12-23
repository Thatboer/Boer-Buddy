"""Verify provider request contracts with simulated playback and OBS; no real stream or account."""
import base64
import hashlib
import json
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from urllib.parse import parse_qs, urlsplit, urlencode
from urllib.request import urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "companion"))
from spotify_player import SpotifyVolume, SpotifyError, PLAYER, TOKEN, SCOPES, token_document
from obs_control import OBSControl, OBSError, authentication
from integration_store import ProtectedStore


class Store:
    def __init__(self, root, doc):
        self.path = Path(root) / "fixture"
        self.save(doc)
    def save(self, doc):
        self.path.write_text(json.dumps(doc))
    def load(self):
        return json.loads(self.path.read_text()) if self.path.exists() else {}
    def clear(self):
        self.path.unlink()


class FakeOBS:
    def __init__(self, authenticated=True, accept=True, wrong_id=False):
        self.sent = []
        self.authenticated = authenticated
        self.accept = accept
        self.wrong_id = wrong_id
        self.closed = False
    def recv(self, timeout=None):
        if not self.sent:
            return json.dumps({"op": 0, "d": {"authentication": {"salt": "abc", "challenge": "xyz"}}} if self.authenticated else {"op": 0, "d": {}})
        if len(self.sent) == 1:
            return json.dumps({"op": 2, "d": {}})
        request = self.sent[-1]["d"]
        return json.dumps({"op": 7, "d": {"requestType": request["requestType"],
            "requestId": "wrong" if self.wrong_id else request["requestId"],
            "requestStatus": {"result": self.accept}}})
    def send(self, packet):
        self.sent.append(json.loads(packet))
    def close(self):
        self.closed = True


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.spotify_store = Store(self.tmp.name, {"client_id":"1"*32, "access_token":"private-auth",
            "refresh_token":"private-refresh", "expires_at":time.time() + 1000})
        self.spotify = SpotifyVolume(self.spotify_store)

    @staticmethod
    def device(volume=47, supported=True):
        return {"device":{"id":"dev-1", "volume_percent":volume, "supports_volume":supported, "is_restricted":False}}

    def test_volume_api_target_and_precision(self):
        self.assertTrue(self.spotify.configured())
        with patch("spotify_player.request", side_effect=[self.device(), {}]) as request:
            self.assertEqual(self.spotify.volume(+5), (52,""))
            first, second = request.call_args_list
            self.assertEqual(first.args, (PLAYER,))
            self.assertEqual(second.kwargs["method"], "PUT")
            self.assertEqual(second.kwargs["access_token"], "private-auth")
            uri = urlsplit(second.args[0])
            self.assertEqual(uri.path, "/v1/me/player/volume")
            self.assertEqual(parse_qs(uri.query), {"volume_percent":["52"],"device_id":["dev-1"]})
            self.assertEqual(self.spotify.volume(), (52,"")) # cache after command, no API spam
            self.assertEqual(request.call_count, 2)

    def test_unsupported_device_and_unconfirmed_mutation_not_retried(self):
        self.spotify.configured()
        with patch("spotify_player.request", return_value=self.device(supported=False)) as request:
            volume,error = self.spotify.volume(5)
            self.assertIsNone(volume); self.assertIn("does not support",error)
            request.assert_called_once()
        with patch("spotify_player.request", side_effect=[self.device(), SpotifyError("unconfirmed")]) as request:
            self.assertEqual(self.spotify.volume(5),(None,"unconfirmed"))
            self.assertEqual(request.call_count,2)

    def test_refresh_uses_PKCE_client_id_and_keeps_rotating_token(self):
        self.spotify_store.save({"client_id":"1"*32,"access_token":"expired","refresh_token":"old","expires_at":1})
        self.spotify.configured()
        with patch("spotify_player.request", side_effect=[{"access_token":"new","refresh_token":"rotating","expires_in":3600,"scope":SCOPES},self.device()]) as request:
            self.assertEqual(self.spotify.volume(), (47,""))
            self.assertEqual(request.call_args_list[0].args,(TOKEN,))
            self.assertEqual(request.call_args_list[0].kwargs["form"],
                             {"grant_type":"refresh_token","refresh_token":"old","client_id":"1"*32})
            self.assertEqual(self.spotify_store.load()["refresh_token"], "rotating")
            self.assertEqual(request.call_args_list[1].kwargs["access_token"],"new")

    def test_revoke_detected_and_rate_limit_backoff(self):
        self.spotify.configured()
        with patch("spotify_player.request", side_effect=SpotifyError("rate limited",429,30)) as request:
            self.assertEqual(self.spotify.volume(5),(None,"rate limited"))
            self.assertEqual(self.spotify.volume(-5),(None,"rate limited"))
            request.assert_called_once()
        self.spotify_store.clear()
        self.assertFalse(self.spotify.configured())

    def test_PKCE_loopback_rejects_wrong_state_and_exchanges_verifier(self):
        import spotify_player
        with socket.socket() as reserved:
            reserved.bind(("127.0.0.1",0))
            port=reserved.getsockname()[1]
        uri=f"http://127.0.0.1:{port}/spotify/callback"
        callbacks=[]
        errors=[]
        threads=[]
        def launch(auth_url):
            params=parse_qs(urlsplit(auth_url).query)
            callbacks.append(params)
            def browser():
                try:
                    try:
                        urlopen(uri+"?code=forged&state=wrong",timeout=4).close()
                    except HTTPError as error:
                        if error.code!=400:
                            raise
                    else:
                        raise AssertionError("Forged OAuth state was accepted")
                    valid=uri+"?"+urlencode({"code":"approved-code","state":params["state"][0]})
                    with urlopen(valid,timeout=4) as reply:
                        if reply.status!=200:
                            raise AssertionError("Approved OAuth callback failed")
                except Exception as error:
                    errors.append(error)
            th=threading.Thread(target=browser,daemon=True)
            threads.append(th)
            th.start()
        with patch.object(spotify_player,"PORT",port), patch.object(spotify_player,"REDIRECT",uri), patch.object(spotify_player,"request",return_value={"access_token":"fixture-token","refresh_token":"fixture-refresh","expires_in":3600,"scope":SCOPES}) as request:
            spotify_player.connect("1"*32,self.spotify_store,on_url=launch)
            for th in threads: th.join(5)
            self.assertEqual(errors,[])
            form=request.call_args.kwargs["form"]
            self.assertEqual(form["code"],"approved-code")
            self.assertEqual(form["grant_type"],"authorization_code")
            self.assertEqual(form["redirect_uri"],uri)
            self.assertEqual(callbacks[0]["code_challenge_method"],["S256"])
            challenge=base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).decode().rstrip("=")
            self.assertEqual(callbacks[0]["code_challenge"],[challenge])
            self.assertEqual(self.spotify_store.load()["access_token"],"fixture-token")

    def test_missing_token_permissions_rejected(self):
        with self.assertRaises(SpotifyError):
            token_document({"access_token":"a","refresh_token":"b","expires_in":3600,"scope":"user-read-playback-state"},"x")

    def test_DPAPI_store_never_writes_plaintext(self):
        store=ProtectedStore("obs", self.tmp.name)
        # Use a marker as a deterministic stand-in for machine-provided DPAPI.
        with patch("integration_store.dpapi", side_effect=lambda data,decrypt=False: data[::-1]) as protect:
            store.save({"password":"fixture-secret","port":4455})
            self.assertNotIn(b"fixture-secret",store.path.read_bytes())
            self.assertEqual(store.load(), {"password":"fixture-secret","port":4455})
            self.assertEqual(protect.call_count,2)
            store.clear()
            self.assertEqual(store.load(),{})

    def test_OBS_authenticated_whitelist_and_confirmation(self):
        config = Mock()
        config.load.return_value={"port":4455,"password":"password"}
        for action, expected in (("obs_start_stream","StartStream"),("obs_stop_stream","StopStream"),
                                 ("obs_start_record","StartRecord"),("obs_stop_record","StopRecord"),
                                 ("obs_test","GetVersion")):
            with self.subTest(action=action):
                ws = FakeOBS(); connect = Mock(return_value=ws)
                response=OBSControl(config,connect=connect).request(action)
                self.assertTrue(response.startswith("OBS"))
                self.assertEqual(connect.call_args.args,("ws://127.0.0.1:4455",))
                self.assertEqual(ws.sent[0]["d"]["authentication"],authentication("password","abc","xyz"))
                self.assertNotIn("password",json.dumps(ws.sent))
                self.assertEqual(ws.sent[1]["d"]["requestType"],expected)
                self.assertTrue(ws.closed)
        connect = Mock()
        with self.assertRaises(OBSError):
            OBSControl(config,connect=connect).request("ExecuteAnything")
        connect.assert_not_called()

    def test_OBS_real_loopback_websocket_protocol(self):
        from websockets.sync.server import serve
        seen = []
        def handler(ws):
            ws.send(json.dumps({"op":0,"d":{"authentication":{"salt":"salt","challenge":"challenge"}}}))
            identify = json.loads(ws.recv(timeout=2))
            seen.append(identify)
            ws.send(json.dumps({"op":2,"d":{}}))
            request = json.loads(ws.recv(timeout=2))["d"]
            seen.append(request)
            ws.send(json.dumps({"op":7,"d":{"requestId":request["requestId"],
                "requestType":request["requestType"],"requestStatus":{"result":True}}}))
        with serve(handler, "127.0.0.1", 0, subprotocols=["obswebsocket.json"]) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True)
            t.start()
            config = Mock()
            config.load.return_value={"port":server.socket.getsockname()[1],"password":"fixture"}
            try:
                # Read-only status request against an isolated test server, not OBS.
                self.assertEqual(OBSControl(config).request("obs_test"),"OBS WebSocket connected")
            finally:
                server.shutdown()
                t.join(3)
        self.assertEqual(seen[0]["d"]["authentication"],authentication("fixture","salt","challenge"))
        self.assertEqual(seen[1]["requestType"],"GetVersion")

    def test_OBS_rejects_unauthenticated_or_unconfirmed(self):
        config = Mock()
        config.load.return_value={"port":4455,"password":"password"}
        for ws in (FakeOBS(authenticated=False), FakeOBS(accept=False), FakeOBS(wrong_id=True)):
            with self.assertRaises(OBSError):
                OBSControl(config,connect=lambda *a, **k:ws).request("obs_start_stream")
            self.assertTrue(ws.closed)
        # No password means no socket connection.
        config.load.return_value={"port":4455,"password":""}
        connect=Mock()
        with self.assertRaises(OBSError):
            OBSControl(config,connect=connect).request("obs_start_stream")
        connect.assert_not_called()

    def test_route_spotify_never_touches_mixer_even_without_connection(self):
        from boer_pc import Media, Service
        media=Media()
        media.spotify=Mock()
        media.spotify.configured.return_value=True
        media.spotify.volume.return_value=(60,"")
        src="SpotifyAB.SpotifyMusic_abcd!Spotify"
        state = {"source":src,"media_ready":True}
        with patch("boer_pc.sys.platform","win32"), patch.object(media,"windows_media",side_effect=lambda cmd:dict(state)), patch("app_volume.windows_app_volume") as mixer:
            result=Service(media).handle("POST","/media/louder",{"source":src})
            self.assertEqual(result["volume_kind"],"spotify")
            self.assertEqual(result["app_volume"],60)
            media.spotify.volume.assert_called_once_with(5)
            mixer.assert_not_called()
            media.spotify.volume.reset_mock()
            result=media.status("quieter","unrelated.exe")
            self.assertEqual(result["result"],"Player changed; try again")
            media.spotify.volume.assert_called_once_with(0)
            media.spotify.volume.return_value=(None,"No active Spotify playback device")
            result=media.status("louder",src)
            self.assertEqual(result["volume_kind"],"spotify_unavailable")
            self.assertIn("No active",result["result"])
            mixer.assert_not_called()
            media.spotify.configured.return_value=False
            mixer.return_value=55
            result=media.status("louder",src)
            self.assertEqual(result["volume_kind"],"spotify_unavailable")
            self.assertIsNone(result["app_volume"])
            self.assertIn("connect Spotify", result["volume_error"])
            mixer.assert_not_called()

            result=media.status("")
            self.assertEqual(result["volume_kind"],"spotify_unavailable")
            self.assertIsNone(result["app_volume"])
            mixer.assert_not_called()

    def test_absolute_spotify_slider_and_bidirectional_refresh(self):
        self.spotify.configured()
        with patch("spotify_player.request", side_effect=[self.device(),{},self.device(18)]) as request, patch("spotify_player.time.monotonic", return_value=100) as clock:
            self.assertEqual(self.spotify.volume(absolute=0), (0,""))
            uri=urlsplit(request.call_args.args[0])
            self.assertEqual(parse_qs(uri.query),{"volume_percent":["0"],"device_id":["dev-1"]})
            self.assertEqual(self.spotify.volume(), (0,""))
            clock.return_value=103
            self.assertEqual(self.spotify.volume(),(18,""))  # external change read from Spotify
            self.assertEqual(request.call_count,3)

    def test_absolute_route_requires_current_spotify_source_and_valid_value(self):
        from boer_pc import Media, Service
        media=Media()
        media.spotify=Mock()
        media.spotify.configured.return_value=True
        media.spotify.volume.return_value=(36,"")
        src="Spotify.exe"
        state={"source":src,"media_ready":True}
        service=Service(media)
        with patch("boer_pc.sys.platform","win32"), patch.object(media,"windows_media",side_effect=lambda cmd:dict(state)), patch("app_volume.windows_app_volume") as mixer:
            result=service.handle("POST","/media/volume",{"source":src,"volume":36})
            self.assertEqual(result["app_volume"],36)
            media.spotify.volume.assert_called_once_with(absolute=36)
            for bad in (True,"10",-1,101,None):
                with self.assertRaises(KeyError):
                    service.handle("POST","/media/volume",{"source":src,"volume":bad})
            with self.assertRaises(KeyError):
                service.handle("POST","/media/volume",{"volume":10})
            media.spotify.volume.reset_mock()
            service.handle("POST","/media/volume",{"source":"other.exe","volume":80})
            media.spotify.volume.assert_called_once_with(0)
            media.spotify.volume.reset_mock()
            state["source"]="other.exe"
            result=service.handle("POST","/media/volume",{"source":src,"volume":80})
            self.assertEqual(result["result"],"Player changed; try again")
            media.spotify.volume.assert_not_called()
            mixer.assert_not_called()

    def test_route_OBS_requires_opt_in(self):
        from boer_pc import Media
        media=Media()
        media.obs=Mock()
        media.obs.request.return_value="OBS streaming started"
        with patch("boer_pc.sys.platform","win32"),patch.object(media,"windows_media",return_value={"source":"","media_ready":False}):
            self.assertEqual(media.status("obs_start_stream")["result"],"OBS deck actions are not enabled")
            media.obs.request.assert_not_called()
            media.deck_apps=True
            self.assertEqual(media.status("obs_start_stream")["result"],"OBS streaming started")
            media.obs.request.assert_called_once_with("obs_start_stream")


if __name__ == "__main__":
    unittest.main()
